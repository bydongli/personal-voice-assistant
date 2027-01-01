# Daywave · Personal Voice Assistant

A single-user morning briefing hosted on your Mac. Daywave prepares yesterday’s industry news in Tokyo time. You choose when playback starts. The default edition contains four **fictional** stories for testing with no keys, paid traffic or scheduled playback.

**[小米平板安装指南](docs/pad.zh.md)** · [Architecture](ARCHITECTURE.md) · [Test report](docs/testing.md) · [Android builds](https://github.com/bydongli/personal-voice-assistant/actions/workflows/android.yml)

## Try it on a Mac

Use Python 3.12, Node 22 and npm. Open Terminal. For a new checkout run

```sh
git clone --branch feat/initial-implementation https://github.com/bydongli/personal-voice-assistant.git
cd personal-voice-assistant
cp .env.example .env
scripts/install.sh
.venv/bin/python -m backend.run news
scripts/start.sh
curl -fsS http://127.0.0.1:8000/api/v1/health
```

Open [Daywave](http://127.0.0.1:8000). Click Play. Choose English, 中文, 日本語, Original or Mixed. Try “次のニュースは日本語で”, “用英语详细讲一下” or “Summarize the rest in Chinese” in the question box. Resume repeats the interrupted sentence. Stop resets that story. The player never starts on page load. Demo questions return stored information and canned explanations. The sample is deliberately short.

Daywave prefers cached VoxCPM2 recordings. On macOS it can generate missing segments on demand with installed Samantha, Tingting and Kyoko system voices. Set MAC_SPEECH=0 to disable this. The final fallback uses a local voice installed on the client. Start voice explains permission before opening the microphone. In demo mode, **Speak once** requires browser support for on-device recognition and an installed language pack. The recognition language follows the current story. **Test microphone** immediately closes the mic. Use text if either is unavailable. A browser tab does not provide reliable background wake detection.

Run `scripts/stop.sh` to stop the service. For an existing checkout, inspect changes first, then update from the branch and rebuild.

```sh
git status --short --branch
scripts/stop.sh
git switch feat/initial-implementation
git pull --ff-only
scripts/install.sh
scripts/start.sh
```

The installer preserves an existing .env. Restart after configuration changes. If a managed shell closes the background process, run `scripts/start.sh --foreground` and leave that terminal open. Foreground logs go to the terminal. Background logs are in `data/service.log`. The Mac must be on and awake. Nothing installs a daemon or changes sleep settings. Restart the service after login. If cold start takes time, reload once the health response reports ready.

## Tablet and local HTTPS

See [the Chinese walkthrough](docs/pad.zh.md). Keep both devices on a trusted home network. Use OpenSSL 3 and substitute your own private Wi-Fi IPv4 address.

```sh
scripts/stop.sh
scripts/lan.sh 192.168.1.25
scripts/start.sh
```

This explicitly binds only to the provided interface on port 8443, issues a 180-day certificate and rotates the pairing token. Transfer only `data/daywave.crt` to the Pad by USB. Check its SHA-256 fingerprint against the script output. Install it as a user CA in Android security settings. A trusted CA can sign other sites too. Protect `data/ca.key` and remove trust when finished. Never transfer the CA key, server key or .env file. Visit `https://192.168.1.25:8443` in Chrome or the debug APK. Pair using PAIR_TOKEN from .env. It is kept in the current tab's session storage. No public ports, tunnels or global TLS overrides are required. If the address changes, rerun the LAN script and pair again. Clear LAN_HOST and PAIR_TOKEN and restart to return to localhost.

## Daily operation

`RUN_AT=05:00` uses Asia/Tokyo. The due edition covers the previous calendar day, midnight inclusive through next midnight exclusive. On restart the scheduler checks up to seven missed dates after the last saved edition. Before the scheduled time it uses the last due edition. A fresh manual run targets yesterday even before 05:00. No retrieved date is substituted for a missing publication time.

```sh
.venv/bin/python -m backend.run news --refresh
.venv/bin/python -m backend.run news 2026-12-01 --through 2026-12-03
.venv/bin/python -m pytest -q
(cd frontend && npm run lint && npm run build && npm test)
```

Refresh replaces a successful edition for that date. Backfill depends on how far each feed goes back. In live mode every new or refreshed edition can use API credit. Normal runs reuse cached results. An advisory lock rejects overlapping jobs. Failed refreshes retain the last good briefing. The footer and Settings show generation status and feed counts. No stories can mean that no qualifying items were published.

## Enable paid providers only when ready

The [OpenAI API](https://developers.openai.com/api/docs/pricing) is billed separately from ChatGPT. No GCP account is needed. Use a project key with provider-side limits. Keep it only in the backend environment or a private .env with mode 600. Never enter it in the tablet UI. The file uses plain KEY=value lines. Existing shell variables take precedence.

1. Review [feed attribution and scope](docs/sources.md) and `config/news.json`. For private changes copy it to `data/news.json` and set NEWS_CONFIG=data/news.json. Configure LANGUAGE as original, mixed, en, zh or ja.
2. Set OPENAI_API_KEY locally. The defaults are [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna) for structured analysis and text, and [Realtime 2.1 Mini](https://developers.openai.com/api/docs/models/gpt-realtime-2.1-mini) for interactive voice. Verify your project's access. Override TEXT_MODEL and VOICE_MODEL as needed.
3. Set positive DAILY_USD and MONTHLY_USD limits and conservative per-operation USD reservations for NEWS_USD (one generation), TEXT_USD (one question), VOICE_USD (one connection including a reconnect) and optionally SEARCH_USD (one web search request). Zero blocks that operation. To permit fresh searches also set SEARCH=1 and a positive daily SEARCH_LIMIT. SESSION_SECONDS defaults to 300, capped at 900.
4. Only when you approve usage, set LIVE=1 and restart. This can immediately trigger scheduled collection and analysis. Check Settings before manually refreshing. Explicit voice activation streams to OpenAI with a short-lived WebRTC credential. The native wake-to-cloud option requires a separate choice in Settings per tab.

The server reserves the configured estimate **before** each operation, including failed attempts. Settings shows monthly call counts and reservations. These estimates cannot enforce an exact invoice cap. Actual charges depend on tokens, duration, retries and tools. Zero or missing estimates disable calls. To block new paid requests immediately run `touch data/STOP`, end active voice sessions and set LIVE=0 before restarting. Remove the STOP file only when ready to resume. An already issued credential may work until expiry.

## Optional local VoxCPM2 narration

Apple Silicon only. Allow about 6 GB of free space for the isolated environment, download and temporary assembly. This uses the Apache-licensed [VoxCPM2 model](https://github.com/OpenBMB/VoxCPM) through the [MLX community 4-bit conversion](https://huggingface.co/mlx-community/VoxCPM2-4bit). No reference voice or microphone recording is used.

```sh
scripts/install-vox.sh
.venv/bin/python -m backend.run narrate --languages en zh ja
```

The installer verifies the pinned weights and renders three short preview clips for the latest saved edition. The second command caches every sentence. Reload the dashboard to use them. For daily rendering set `VOX_LANGUAGES=en zh ja` in .env and restart. Empty disables automatic synthesis. Existing clips stay playable. Delete only the generated WAVs in data/audio if you want fresh takes. Voices may vary between sentences. See the [local timing results](docs/testing.md) for the three demo intros.

## Troubleshooting and rollback

- If the Pad cannot connect, check the selected Mac IP, same network, client isolation, certificate dates and trust. Never click through TLS warnings. Pair again after rotating credentials. Inspect `data/service.log`.
- If a story is silent, check local language voices, Android media volume and audio routing. Try device speakers first. Tap Play again after a browser blocks audio. Reload after restoring connectivity to resync the saved edition.
- Clear history and preferences in Settings to forget the player position, preferences and tab pairing. The app stores neither chat transcripts nor raw mic audio. News, generated clips and usage accounting remain. For a full reset stop the app and archive the private data folder and .env together. Reissue the LAN certificate if needed.
- On startup SQLite initializes from `backend/schema.sql` at user_version 1. Before updating stop the service and back up the entire private data directory, including SQLite sidecars. To roll back, use a clean checkout of the prior commit, restore its matching private backup and reinstall dependencies. Never commit the backup.
- Local Playwright uses Chrome with a temporary profile. CI installs Chromium. For Chromium locally, run `cd frontend && npx playwright install chromium && CI=1 npm test` after building.
