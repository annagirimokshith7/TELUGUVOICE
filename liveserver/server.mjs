/**
 * TELUGUVOICE live server — static dashboard + keyless neural TTS proxy.
 *
 * Serves the built dashboard from ./public and exposes the same
 * POST /api/tts (engine=neural) contract as the FastAPI backend,
 * backed by msedge-tts: Microsoft Edge Read-Aloud voices
 * te-IN-ShrutiNeural / te-IN-MohanNeural. No API key, no secrets.
 * The browser dashboard synthesizes offline audio entirely client-side,
 * so this server only needs to proxy the neural path.
 */
import { createReadStream } from 'node:fs';
import { stat } from 'node:fs/promises';
import { createServer } from 'node:http';
import { extname, join, normalize, resolve, sep } from 'node:path';
import { MsEdgeTTS, OUTPUT_FORMAT } from 'msedge-tts';

const VERSION = '2.0.0';
const PUBLIC_DIR = resolve('public');
const port = Number(process.env.PORT ?? 3000);
const MAX_TEXT_CHARS = 2000;

const VOICES = {
  shruti: 'te-IN-ShrutiNeural',
  mohan: 'te-IN-MohanNeural',
};

const RATE_MIN = 0.5;
const RATE_MAX = 1.5;

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.ico': 'image/x-icon',
  '.woff2': 'font/woff2',
  '.mp3': 'audio/mpeg',
  '.wav': 'audio/wav',
};

/* ---------------- helpers ---------------- */

function clampRate(value) {
  const rate = Number(value);
  if (!Number.isFinite(rate)) return 1.0;
  return Math.min(RATE_MAX, Math.max(RATE_MIN, rate));
}

function ratePercent(rate) {
  const pct = Math.round((clampRate(rate) - 1) * 100);
  return (pct >= 0 ? '+' : '') + pct + '%';
}

/** SSML-escape user text before it is embedded in the speak template. */
function escapeXml(text) {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&apos;');
}

function sendJson(res, status, payload) {
  const body = JSON.stringify(payload);
  res.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    'Content-Length': Buffer.byteLength(body),
    'Cache-Control': 'no-cache',
  });
  res.end(body);
}

async function readBodyJson(req) {
  const chunks = [];
  for await (const chunk of req) chunks.push(chunk);
  const raw = Buffer.concat(chunks).toString('utf8');
  if (raw.length > 100_000) throw new Error('request body too large');
  return JSON.parse(raw || '{}');
}

/* ---------------- neural synthesis ---------------- */

async function synthesizeNeural(text, voice, rate) {
  const tts = new MsEdgeTTS();
  try {
    await tts.setMetadata(
      VOICES[voice] ?? VOICES.shruti,
      OUTPUT_FORMAT.AUDIO_24KHZ_48KBITRATE_MONO_MP3
    );
    const { audioStream } = tts.toStream(escapeXml(text), {
      rate: ratePercent(rate),
    });
    const chunks = [];
    for await (const chunk of audioStream) chunks.push(chunk);
    const mp3 = Buffer.concat(chunks);
    if (!mp3.length) throw new Error('no audio received');
    return mp3;
  } finally {
    tts.close();
  }
}

async function handleTts(req, res) {
  let body;
  try {
    body = await readBodyJson(req);
  } catch {
    sendJson(res, 400, { detail: 'invalid JSON body' });
    return;
  }

  const text = typeof body.text === 'string' ? body.text.trim() : '';
  if (!text) {
    sendJson(res, 400, { detail: 'text must contain pronounceable content' });
    return;
  }
  if (text.length > MAX_TEXT_CHARS) {
    sendJson(res, 400, { detail: `text is limited to ${MAX_TEXT_CHARS} characters` });
    return;
  }
  const engine = body.engine ?? 'neural';
  if (engine !== 'neural') {
    sendJson(res, 400, {
      detail:
        'this live server only proxies the neural engine; the dashboard synthesizes offline audio locally in the browser',
    });
    return;
  }

  const voice = VOICES[body.voice] ? body.voice : 'shruti';
  const rate = clampRate(body.rate);
  try {
    const mp3 = await synthesizeNeural(text, voice, rate);
    res.writeHead(200, {
      'Content-Type': 'audio/mpeg',
      'Content-Length': mp3.length,
      'Content-Disposition': 'attachment; filename="teluguvoice.mp3"',
      'Cache-Control': 'no-cache',
    });
    res.end(req.method === 'HEAD' ? undefined : mp3);
  } catch (error) {
    console.error('neural tts failed:', error?.message ?? error);
    sendJson(res, 503, {
      detail: `neural service unavailable: ${error?.message ?? error}`,
    });
  }
}

/* ---------------- static files (dashboard) ---------------- */

async function fileAt(path) {
  try {
    const info = await stat(path);
    return info.isFile() ? { path, size: info.size } : undefined;
  } catch {
    return undefined;
  }
}

async function resolveFile(urlPath) {
  const rel = normalize(decodeURIComponent(urlPath)).replace(/^([/\\])+/, '');
  const base = join(PUBLIC_DIR, rel);
  if (base !== PUBLIC_DIR && !base.startsWith(PUBLIC_DIR + sep)) return undefined;
  return (
    (await fileAt(base)) ??
    (await fileAt(`${base}.html`)) ??
    (await fileAt(join(base, 'index.html')))
  );
}

function sendFile(req, res, status, file) {
  const type = MIME[extname(file.path).toLowerCase()] ?? 'application/octet-stream';
  const rel = file.path.slice(PUBLIC_DIR.length).split(sep).join('/');
  const immutable =
    !type.startsWith('text/html') &&
    /^\/(assets|_astro|_next\/static|static\/(js|css|media))\//.test(rel);
  res.writeHead(status, {
    'Content-Type': type,
    'Content-Length': file.size,
    'Cache-Control': immutable ? 'public, max-age=31536000, immutable' : 'no-cache',
  });
  if (req.method === 'HEAD') {
    res.end();
    return;
  }
  createReadStream(file.path).pipe(res);
}

/* ---------------- server ---------------- */

const server = createServer(async (req, res) => {
  try {
    const url = new URL(req.url ?? '/', 'http://localhost');
    const path = url.pathname;

    if (path === '/api/tts' && req.method === 'POST') {
      await handleTts(req, res);
      return;
    }
    if (path === '/api/health' && (req.method === 'GET' || req.method === 'HEAD')) {
      sendJson(res, 200, { status: 'ok', service: 'teluguvoice', version: VERSION });
      return;
    }
    if (path === '/api/engines' && (req.method === 'GET' || req.method === 'HEAD')) {
      sendJson(res, 200, {
        engines: [
          {
            id: 'neural',
            label: 'Microsoft neural voices (msedge-tts)',
            available: true,
            needs_network: true,
          },
          {
            id: 'offline',
            label: 'Offline formant synthesizer (browser)',
            available: true,
            needs_network: false,
          },
        ],
        voices: Object.entries(VOICES).map(([id, catalog]) => ({
          id,
          catalog,
          lang: 'te-IN',
        })),
      });
      return;
    }

    if (req.method === 'GET' || req.method === 'HEAD') {
      const file = await resolveFile(path);
      if (file) {
        sendFile(req, res, 200, file);
        return;
      }
      res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
      res.end('404 Not Found');
      return;
    }

    res.writeHead(405, { Allow: 'GET, HEAD, POST' }).end();
  } catch (error) {
    console.error('request failed:', error?.stack ?? error);
    if (!res.headersSent) {
      sendJson(res, 500, { detail: 'internal server error' });
    } else {
      res.end();
    }
  }
});

server.listen(port, '0.0.0.0', () => {
  console.log(`TELUGUVOICE ${VERSION} live server on 0.0.0.0:${port}`);
});
