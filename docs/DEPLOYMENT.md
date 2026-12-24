# TELUGUVOICE Deployment

TELUGUVOICE is deployed entirely by GitHub Actions. After files land on
`main`, three workflows handle testing, releasing, and hosting - no manual
steps and no secrets are required.

## How the automated pipeline works

| Workflow | File | Trigger | What it does |
| --- | --- | --- | --- |
| CI | `.github/workflows/ci.yml` | Push to `main`, any pull request, manual dispatch | Runs the pytest suite on Python 3.10 and 3.12, plus the frontend node:test suite on Node 20 |
| Release | `.github/workflows/release.yml` | Push to `main` that changes `VERSION`, manual dispatch | Runs tests, builds demo WAV assets and a source archive, publishes a tagged GitHub Release |
| Deploy to GitHub Pages | `.github/workflows/deploy-pages.yml` | Push to `main` that changes `frontend/**` (or the workflow file), manual dispatch | Builds the static site from `frontend/` and deploys it to GitHub Pages |

In short:

- **Every push / PR** -> CI keeps both test suites green.
- **Bump the `VERSION` file** -> a release is cut automatically.
- **Touch anything under `frontend/`** -> the live dashboard is redeployed.

### CI (`.github/workflows/ci.yml`)

1. Check out the repository.
2. `python-tests` job (matrix: Python 3.10 and 3.12):
   `pip install -e ".[test]"`, then `python -m pytest -q`.
3. `node-tests` job (Node 20): `node --test frontend/test/smoke.test.mjs`.

### Release (`.github/workflows/release.yml`)

1. Check out the repository with full history (`fetch-depth: 0`).
2. Set up Python 3.12, install `.[test]`, run `python -m pytest -q`.
3. Read the version from the `VERSION` file (whitespace stripped) into the
   `VERSION` environment variable.
4. Render demo WAV assets into `assets/` via the CLI:
   `hello.wav`, `namaskaram.wav`, `dhanyavadalu.wav`,
   `telugu-bhasha.wav`.
5. Build the source archive:
   `git archive --format=zip --output teluguvoice-v${VERSION}-source.zip HEAD`.
6. Publish the release with `softprops/action-gh-release@v2`: tag
   `v${VERSION}`, auto-generated release notes, and the assets from
   steps 4-5 attached.

### Pages deploy (`.github/workflows/deploy-pages.yml`)

1. Check out the repository.
2. Prepare the site: `mkdir -p site && cp -r frontend/* site/ && rm -rf site/test`
   (tests never ship to the hosted site).
3. Ensure the Pages site exists (idempotent, see below).
4. `actions/configure-pages@v5`.
5. `actions/upload-pages-artifact@v3` with `path: site`.
6. `actions/deploy-pages@v4` publishes the artifact.

## GitHub Pages enablement

The deploy workflow creates the Pages site automatically on its first
run, using the GitHub CLI against the REST API:

```bash
gh api --method POST /repos/{repository}/pages -f build_type=workflow
```

On every later run this call returns `409 Conflict` (the site already
exists), which the workflow explicitly ignores - the step is idempotent.

Manual fallback (only needed if the automatic step ever fails): in the
repository, open **Settings -> Pages -> Build and deployment -> Source**
and select **GitHub Actions**. After that one-time setting, pushes to
`main` that change `frontend/` deploy automatically.

## No secrets required

Everything runs on the default `GITHUB_TOKEN` that GitHub Actions
provides to every workflow run:

- CI needs no extra permissions (read-only access suffices).
- Release declares `permissions: contents: write` to create the tag and
  release.
- Pages deploy declares `permissions: pages: write, id-token: write,
  contents: read` to publish the site.

No personal access tokens, deploy keys, or third-party secrets are
involved at any point.

## Local deployment

### API + dashboard (recommended)

```bash
pip install -e ".[test]"
uvicorn backend.main:app --reload
```

Open http://127.0.0.1:8000 - the REST API is under `/api/*` and the same
server serves the dashboard at `/`.

### Static dashboard only

```bash
cd frontend
python -m http.server 8000
```

Open http://localhost:8000. The dashboard uses ES modules, so it must be
served over HTTP; opening `index.html` directly via `file://` will not
work.

## URLs

- Repository: https://github.com/annagirimokshith7/TELUGUVOICE
- Live dashboard: https://annagirimokshith7.github.io/TELUGUVOICE/
- Releases: https://github.com/annagirimokshith7/TELUGUVOICE/releases
- Actions: https://github.com/annagirimokshith7/TELUGUVOICE/actions
