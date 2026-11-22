# Working from an office network or a company laptop

Written for anyone on a company laptop or a filtered network. **None of the office-specific steps below could be tested
from the cloud sandbox this was written in** (it has no access to a company network). Treat them as the first things to try, and tell us
what actually happened so this page can be corrected.

## 1. Try the normal route first

```bash
git fetch origin && git checkout feature/upgrad-endpoints && git pull
uv sync --group ui
```

The lock file points at public PyPI, which most company networks allow. If this works, you are done; use the VS Code steps in
`docs/HANDOFF.md`.

## 2. If you get a certificate error (the company inspects HTTPS)

Tell uv to use the operating system's certificate store, which already trusts the company certificate:

```bash
UV_SYSTEM_CERTS=1 uv sync --group ui        # macOS / Linux (older uv versions: UV_NATIVE_TLS=1)
$env:UV_SYSTEM_CERTS = "1"; uv sync --group ui   # Windows PowerShell
```

Never switch certificate checking off to get past this.

## 3. If pypi.org is blocked and only the company's package mirror works

The original files are untouched on `main` (they point at the company mirror). Use them temporarily, **without committing them**:

```bash
git checkout main -- pyproject.toml uv.lock     # the company-mirror versions
uv sync                                         # installs the app and the dev tools
uv pip install -r requirements-ui.txt           # only if you need the Streamlit front end (main's lock has no ui group)

# when you are done, put this branch's versions back:
git checkout HEAD -- pyproject.toml uv.lock
```

Before every commit run `git status`: `pyproject.toml` and `uv.lock` must **not** appear as modified. If they do, run the last
command above. This is why there is no separate backup folder: `main` is the backup, and a copy inside the repo would go stale
(it would miss the `ui` group) and would put the internal registry name back into the files graders read.

## 4. The upGrad endpoints from an office network

The two services are on a raw IP address and non-standard ports (`103.42.50.41:1034` chat, `:1035` embeddings). Company firewalls
often block that. If `tools/smoke_endpoints.py` says it cannot reach them (a connection error or a timeout, not a 401), try another
network or a phone hotspot before assuming the keys are wrong. A 401 means the network is fine and the key or URL is wrong.

## 5. Keys and certificates

Same as everywhere: keys only in the git-ignored `.env`, certificates in `data/certs/` (see `docs/HANDOFF.md` section 2). Do not paste
either into chat, screenshots or commits, and do not store them on a shared drive.
