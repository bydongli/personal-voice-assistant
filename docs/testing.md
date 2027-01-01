# Verification report · 1 January 2027

Test host — Apple M3 Pro, macOS 26.5.1 arm64, Python 3.12.5, Node 21.7.1, npm 10.5.0, OpenSSL 3.3.1. GitHub Actions uses Python 3.12 and Node 22 on Linux. Android CI uses JDK 17, Gradle 8.11.1 and SDK 35.

| Check | Result |
| --- | --- |
| `.venv/bin/python -m pytest -q` | 24 passed, 0 failed, 0 skipped |
| `cd frontend && npm run build && npm test` | TypeScript and Vite succeeded. 6 Chrome scenarios and 2 React rendering tests passed, 0 failed, 0 skipped |
| `.venv/bin/ruff check backend scripts tests`, Ruff formatting, `npm run lint`, `python3 scripts/scan.py` | Passed |
| Mac service life cycle | Two start, health, stop cycles passed on loopback. Ready with live providers off |
| Local certificate | Test CA and server certificate generated in isolation. OpenSSL verified the example IP against that CA |
| [Android CI](https://github.com/bydongli/personal-voice-assistant/actions/runs/53080588253) | Kotlin debug APK and one JVM word-boundary test passed. No emulator or physical device used |
| APK integrity | Verified GitHub artifact digest, extracted APK and tested ZIP integrity. APK SHA-256 `85992bf172da97a5c914023ef18a3fb3ace75d8c695893e8ba5a89e745cf3633` for that run only |
| Local Vosk smoke test | Two synthetic examples passed using model assets from the APK on the Mac. “Hey Jarvis, today's news” activated and “Here is the daily briefing” did not |
| Source metadata | All five configured RSS responses parsed. No live edition generated. See [scope](sources.md) |
| Paid APIs | Zero requests. The installed OpenAI SDK was exercised with an in-memory HTTP transport only |

## What the checks cover

Backend tests exercise Tokyo midnight and the 05:00 threshold, sleep-gap simulation, duplicate generation and exclusion, canonical links, RSS and Atom timestamps, invalid sources, grouping across languages with a simulated model, unsupported numbers, source provenance, empty days, provider failure, malformed commands, authentication, budgets, audio paths, playback restart and rollover. SDK tests exercise Responses parsing, citation extraction, search limits and ephemeral session serialization.

Browser tests replace speech synthesis and WebRTC events with controllable doubles. They cover navigation, multilingual follow-up, reload, permission denial, network loss, mobile width, native wake events, sentence resume, expired credential retry, malformed messages, mic cleanup and a stop arriving before a delayed wake request. A failure during development revealed duplicate track teardown after reconnect. The corrected implementation clears stale handles. These tests establish state transitions, not audio quality.

To repeat the optional Mac-only recognition check, place the extracted CI APK at data/Daywave-debug.apk and run

```sh
unzip -qo data/Daywave-debug.apk 'assets/model-en-us/*' -d data/wake-test
python3 -m venv data/wake
data/wake/bin/pip install vosk==0.3.44
say -v Samantha -o data/wake-test/positive.wav --file-format=WAVE --data-format=LEI16@16000 "Hey Jarvis, today's news."
say -v Samantha -o data/wake-test/negative.wav --file-format=WAVE --data-format=LEI16@16000 "Here is the daily briefing."
data/wake/bin/python scripts/test_wake.py
```

## Local audio checks

On this M3 Pro the pinned MLX model loaded in 1.2 seconds after SHA-256 verification. Three short, synthetic fictional introductions were rendered offline at 48 kHz and listened to individually. Transformers printed a model-type warning during tokenizer setup. Generation completed. These single-run measurements do not predict long-form performance.

| Intro | Generated audio | Generation time |
| --- | ---: | ---: |
| English | 5.76 s | 5.04 s |
| Mandarin | 4.80 s | 2.38 s |
| Japanese | 4.96 s | 2.33 s |

With no local voices reported by headless Chrome, a separate check used real cached audio in a muted profile. The first English segment completed, the second loaded and switching to Mandarin then Japanese fetched the expected WAVs. All four requests returned 200. The macOS fallback separately generated nonempty 22.05 kHz WAVs in all three languages. The managed test shell terminated a detached process when it exited, so a foreground launch option was added and verified across commands.

## Limits and remaining acceptance

No live model quality, token cost, multilingual ASR, actual user audio, TLS trust on Android, hardware power management or long-duration tests have been performed. The starter feeds can leave quiet days empty. Exact numerical validation can reject reasonable translated formats. A cached tab can keep reading during an outage, but unsynced progress may be lost on reload. Optional MLX clips may change voice at segment boundaries. WebView suspension can prevent delivery of a wake event. The app is a private debug build and has no public store release.

Record date, device and OS version, attempts, successes, latency and observations in a private copy of this table.

| Check | Result |
| --- | --- |
| Mac reboot, login, service restart and actual sleep across 05:00 JST | Pending |
| Pad CA trust, pairing, permissions refused then granted, foreground indicator and stop | Pending |
| Wake with screen on and locked, 5 attempts each at 1 m, 3 m and 5 m | Pending |
| False triggers during playback and while unrelated speech is audible | Pending |
| English, Mandarin and Japanese commands, switch language mid-story, pause and resume | Pending |
| Interrupt local and Realtime speech, ask about a previous company, verify links and position | Pending |
| API errors, router outage, reconnect, timer expiry and budget cut-off with approved credits | Pending |
| HyperOS battery restrictions, force-stop, reboot and manual rearming | Pending |
| Optional JBL vs internal speakers for echo, delay, standby and reconnect | Pending |
