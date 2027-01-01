# Architecture

Daywave is a single-user application. One Python process serves the compiled React client and JSON API. Only the backend has database access and long-lived provider credentials. A local Android foreground service can request playback from a paired WebView. No account, calendar, smart-home or email adapters are present.

## Daily edition

1. The scheduler wakes every 30 seconds when idle. It computes the last due date in Asia/Tokyo and checks the SQLite cache. Failures back off for 15 minutes. A process-level advisory file lock prevents duplicate manual and scheduled generation.
2. The mock path localizes the bundled fictional records. Live mode reads the configured HTTPS allowlist with four workers, pins a public IPv4 destination while validating TLS against the original hostname and refuses redirects. XML is bounded and checked before RSS or Atom parsing. Only permitted text excerpts are retained.
3. Articles are matched by Tokyo publication date. Update and retrieval dates remain separate. The pipeline removes canonical URL and normalized headline duplicates. Topic regexes, weights and a saved favorite determine the candidates sent to the provider.
4. The structured Responses call groups matching events across languages, generates three localized summaries and labels analysis and caveats. The server maps article indices back to evidence. It rejects foreign or reused indices and drops groups with unsupported or inconsistent numerical values. Only the server supplies links. Numeric validation cannot establish the truth of every claim. Publisher count is a corroboration signal, never a proof.
5. A transaction replaces the edition and ordered stories, then records many-to-many evidence links. Each article is a content-addressed snapshot with publisher metadata. The edition JSON duplicates the selected story data to serve a consistent snapshot. IDs for stories use the date and lead URL or fictional name. A changed lead on refresh may reset progress. Job status, preferences, position and usage are persisted separately.

Schema version 1 is installed once via backend/schema.sql. SQLite foreign keys are on for each connection. The runtime uses WAL. No network call is made while holding a write transaction. Additional migrations should be sequential, gated by user_version and tested against a backup.

## API v1

The browser uses same-origin requests. No wildcard CORS policy exists. Requests to LAN APIs need HTTPS and a bearer pairing token. Session credentials are never placed in URLs. The server disables access logs, limits request size and rate, sets a CSP and returns request IDs. The process is intended for a trusted home network with one paired user. A bearer token grants access to that user's entire assistant.

| Method and path under /api/v1 | Purpose |
| --- | --- |
| GET /health | Readiness, voice and search availability, latest revision, recent jobs, monthly model estimates |
| GET /briefing/latest or /briefing/YYYY-MM-DD | Ordered localized edition, sources, settings, sentence checkpoint |
| GET /story/{id} | Current edition story with evidence |
| GET /audio/{id}/{language}/{index} | Optional generated WAV, derived from stored script |
| POST /refresh | Rebuild yesterday explicitly, returns 409 for overlap |
| POST /preferences | Validate language, reading rate, volume and topic |
| POST /tool | Strict command allowlist, with zero-based story indices and edition context |
| POST /session | Exchange a budget reservation for a 30-second Realtime credential |
| DELETE /history | Forget local preferences and playback history, preserve billing reservations |

## Playback and voice

- A story is a list of script segments. The player advances on completion and queues checkpoint writes. Cancellation invalidates stale callbacks. Pausing during a segment resumes from its beginning. A loaded page can keep navigating in memory if the backend disappears. It cannot cold-start offline.
- Playback checks for cached MLX audio, then optional on-demand Mac system speech, then the Android speech bridge or an installed browser voice. The Mac helper uses fixed voices, a ten-second timeout and up to two concurrent jobs. Text enters via stdin with speech modifiers stripped. The MLX worker runs in an isolated environment without API credentials. It only receives server-generated scripts and destinations. No microphone input is stored.
- Realtime uses [WebRTC with ephemeral credentials](https://developers.openai.com/api/docs/guides/realtime-webrtc). A server VAD speech event interrupts narration. Client controls cancel remote responses and clear pending audio. The data channel sends validated tool results as [function call outputs](https://developers.openai.com/api/docs/guides/realtime-conversations). Client timeouts, mute, stop and two bounded reconnects govern the connection. Session expiry is enforced by the cooperating client. Issued credentials and existing calls cannot be remotely revoked by the local STOP file.
- Android uses Vosk on device and exposes a persistent notification. The recognizer is one-shot. A match releases the local microphone before requesting playback. Audio focus loss pauses native TTS. The debug build accepts user CAs and is restricted to a private HTTPS IPv4 origin entered by the owner. Close the app to disarm. Do not depend on HyperOS keeping a WebView alive with the display off.

New skills require explicit backend commands, validation, tests and separate authorization. Provider responses never select arbitrary URLs for backend fetching, load code or execute shell commands.
