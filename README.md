# yt-auto-agent

Automated YouTube uploader & folder-watching AI agent built on YouTube Data API v3 + OpenAI-compatible LLM metadata generation.

## Features

- **Single-video CLI (`upload.py`)**: Resumable 8 MiB chunked upload, exponential backoff retry (up to 10x), OAuth2 token caching/refresh, custom thumbnail, playlist insertion, scheduled `publishAt`, `--json`, and `--dry-run`.
- **Folder watcher (`agent.py`)**: Polls `WATCH_DIR` (`--once` or `--interval`), verifies file stability before upload, auto-detects sidecar thumbnails (`<stem>.jpg/.png/.webp`), generates metadata via LLM (or falls back to cleaned filename), moves processed files to `done/` or `failed/`, and logs events to `upload_log.jsonl`.
- **Built-in `.env` loader**: Automatically reads `.env` on startup without extra dependencies.

## Setup (Clean Machine)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Place your Google Cloud Desktop OAuth JSON as `client_secret.json` (enable **YouTube Data API v3** in Google Cloud Console).

## Usage

### Single upload
```powershell
python upload.py video.mp4 --title "My Video" --description "Summary" --tags "gaming,clips" --privacy private
```

### Dry-run test (no Google credentials needed)
```powershell
python upload.py video.mp4 --title "Test" --dry-run --json
python agent.py --watch-dir ./videos --once --dry-run --stability-wait 0
```

### Run unit tests
```powershell
python -m unittest discover -s tests -v
```
