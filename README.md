# AI Cartoon Production Studio — Starter v1.7

A local-first, browser-accessible production workspace for flat vector 2.5D educational cartoons.

## Approved product decisions
- Visual style: flat vector 2.5D (calm palette, simple expressive faces, layered parallax backgrounds)
- Content: educational videos about social relationships, English narration, 5+ minutes
- Automation: hybrid, with explicit human approval gates
- Outputs: YouTube 16:9 (1920×1080) and Shorts/Reels 9:16 (1080×1920)
- UI: Dark + Light themes
- Control: Chat-first assistant with visible production status
- Runtime: Local backend + browser UI (can later be deployed as a web app)

## What this starter includes
- React/Vite frontend with theme switch, audio upload, project overview, production stages, and chat panel.
- FastAPI backend with health check, audio upload, project listing, and an assistant endpoint.
- Claude API adapter (optional; requires `ANTHROPIC_API_KEY`).
- Claude Skills (12, including `style-guide` and `topic-and-narration-writer`) that the backend loads into the assistant by production stage, plus reusable JSON templates (character, scene, animation, manifest, QA report, style tokens).
- `GET /api/skills` to verify which skills are loaded.
- Local file storage under `backend/storage/`, with a `manifest.json` created for every project.

## Important boundaries
This is a working foundation, not a completed animation engine. Audio upload, project creation, **transcription**, **script direction**, **character design** (with turnaround views) and the **storyboard** work. Claude chat works when an API key is configured. Image generation, lip-sync, animation, and rendering are intentionally represented as adapters / next integrations; they are not falsely presented as already connected.

## Topic and narration text (topic-and-narration-writer)
Optional stage **before** the audio exists: suggests sourced video titles, then writes a chaptered, voice-ready narration script of the target length (about 130 words per minute) for you to record, for example in ElevenLabs. It needs web search to research titles; the studio's Claude adapter has none, so run this stage in a chat with web search and bring `narration.txt` back here, or use it unsourced from general knowledge. Loaded automatically while a project is in `draft` (no audio yet).

## Transcription (audio-analyzer)
Default provider: local **faster-whisper** (offline, no API key). Optional: OpenAI (`TRANSCRIPTION_PROVIDER=openai`, files up to 25 MB).

```bash
cd backend
pip install -r requirements-transcription.txt   # faster-whisper; first run downloads the model
```
Settings in `backend/.env` (see `.env.example`): `TRANSCRIPTION_PROVIDER`, `TRANSCRIPTION_LANGUAGE` (`en` or `auto`), `WHISPER_MODEL` (`small` default; `large-v3` for best accuracy on a GPU), `WHISPER_DEVICE`, `CONFIDENCE_REVIEW_THRESHOLD`.

Flow: `audio_uploaded` → `transcribing` → `transcript_ready` (needs your review) → `transcript_approved`. If something fails the status is `transcription_blocked` with a `blocked_reason` (`transcription_provider_missing`, `audio_unreadable`, `provider_error`, ...); nothing is reported as complete unless a transcript was really produced.

| Endpoint | Purpose |
|---|---|
| `GET /api/transcription/status` | Is the provider installed/configured? |
| `POST /api/projects/{id}/transcribe?language=en` | Start (runs in the background) |
| `GET /api/projects/{id}/transcript` | Read `transcript.json` |
| `POST /api/projects/{id}/transcript/approve` | Approve; unlocks script-director |

`transcript.json` follows `templates/transcript.schema.json` and adds word timings (when available), pauses, low-confidence segments and `review_required`. Speaker IDs and emotions stay `null` until a diarization / emotion provider is connected. Re-running keeps the previous version as `transcript.v<N>.json`; transcripts, approvals and tool calls are recorded in `manifest.json`.

### Transcript editor
In the Transcript panel you can listen to any segment (▶), then **edit** its text or **mark it correct**. Low-confidence segments and doubtful words are highlighted; *Show only segments needing review* filters the list. Changes are collected and saved together (**Save changes**).

- Segment IDs and timing never change; only text does. Word timings are kept when you replace words one-for-one; if the word count changes, that segment falls back to segment-level timing (`timing_precision: "mixed"`). Word timing is never invented.
- Each save creates a new transcript version (`transcript.v<N>.json` keeps the previous one), logs every change in `edit_log`, records it in `manifest.json`, and **resets the approval**: approve the corrected transcript again.
- Editing is allowed until a script is generated. After that, redo the script stage first, because the script was built from the old text.
- Endpoints: `PATCH /api/projects/{id}/transcript` with `{"edits": [{"id": "SEG_002", "text": "..."}]}` (an unchanged text marks the segment as reviewed), and `GET /api/projects/{id}/audio` (supports Range requests for seeking).

## Script direction (script-director)
After the transcript is approved, Claude plans the episode: chapters, scenes, a small reusable cast, beat types (character, closeup, infographic, title card, takeaway card), visual actions, metaphors, transitions, and short on-screen text. It needs `ANTHROPIC_API_KEY` in `backend/.env`.

- **Timing and narration are never invented.** Claude only picks scene boundaries as transcript segment IDs; the backend copies exact times and wording from the approved transcript. Scenes must cover every segment once, in order — otherwise the answer is rejected, Claude gets one repair attempt, and then the stage is blocked with the reason.
- **Pacing advice** from the style guide (scene length, chapter length, infographic beats) is reported as non-blocking warnings.
- **Revisions:** write notes in the panel and press *Revise with notes*; previous versions are kept as `scene-outline.v<N>.json` / `script.v<N>.json`.
- **No API key?** The stage is `script_blocked` (`claude_api_missing`) and `script/handoff.json` is written: a provider-neutral prompt package you can run with any capable model.

Flow: `transcript_approved` → `script_generating` → `script_ready` (needs your review) → `script_approved`.

| Endpoint | Purpose |
|---|---|
| `GET /api/script/status` | Is Claude configured? |
| `POST /api/projects/{id}/script/generate` | Generate or revise (`{"feedback": "..."}`), background job |
| `GET /api/projects/{id}/script` | Read `scene-outline.json` and `script.json` |
| `POST /api/projects/{id}/script/approve` | Approve; unlocks character-bible and storyboard-builder |

Limits: single pass up to 15,000 words (`SCRIPT_MAX_WORDS`); very long episodes need chapter-by-chapter generation (not built yet).

## Character design (character-bible)
After the script is approved, Claude designs the cast named in the approved scene outline, and the backend draws a **flat-vector model sheet** for each character: front view, 12 expressions, the 8 lip-sync mouths, and color chips. The artwork is generated deterministically from the design parameters, so it always follows the style guide (no outlines, fixed palette, six skin tones) and the face lock is exact. Part groups use the rig ids (`head`, `hair`, `eyes`, `brows`, `mouth_set`, `torso`, arms, hands, `legs`) so the same artwork can seed an animation rig later.

- **Vocabulary, not free colors:** Claude picks a skin tone id, palette tokens for clothing, and parametric hair / face / outfit options. The backend rejects a cast with one skin tone for everyone, two characters sharing hair style and top color (silhouette must be unique), invalid options, or too few poses; Claude gets one repair attempt, then the stage is blocked with the reason.
- **Honest scope:** the front view, expression sheet, mouth set and (since v1.7) the **turnaround views** exist. A pose sheet and separated rig layers are listed as `required` in each character's `asset_checklist` and are not reported as done. Each record also contains a provider-neutral `generation_prompt` for an image provider.

### Turnaround views (v1.7)
Next to the model sheet, every character gets `characters/<id>.turnaround.svg`: **front, three-quarter, side and back** on one sheet, same scale and baseline, with guide lines (head top, chin, shoulder, waist, floor). The views are drawn from the same stored `render_spec` as the front sheet, so skin, hair, outfit colors, glasses, beard and the face lock cannot drift between views, and the front view is the approved front artwork unchanged.

- **What they are:** procedural *reference views* made of simple flat shapes in the style guide's look (no outlines, one soft shade per surface), standing, neutral arms, neutral face, all facing screen-right. They are good enough to plan staging and to brief an artist or an image provider; they are not hand-drawn art. The **three-quarter view is an approximation** (the front-view features are moved and narrowed), the side view shows one eye and a profile nose whose size follows the `nose_mark`, and the back view has no face.
- **Checklist:** `side reference`, `three-quarter reference` and `back reference` become `generated` with `kind: procedural_svg` and a path into the sheet; `references.side / three_quarter / back` point at `…turnaround.svg#view_side` etc. Manifest assets use the type `character_turnaround` (draft until the cast is approved).
- **Older casts:** a cast designed before v1.7 gets its views with one click (*Draw side / three-quarter / back views*) or `POST /api/projects/{id}/characters/turnaround`. It only reads the stored `render_spec`: designs, colors and approvals do not change, and the new views are logged as drafts. It is all-or-nothing: if any record cannot be drawn, nothing is written.
- **Not done yet:** the storyboard stage is still front-view-only. Using these views in shots needs its own vocabulary, layout rules and an approval of the views.

| Endpoint | Purpose |
|---|---|
| `GET /api/projects/{id}/characters/{CHAR_001}/turnaround.svg` | The turnaround sheet |
| `POST /api/projects/{id}/characters/turnaround` | Draw (or redraw) the views for an existing cast; no design or approval change |
- **Revisions and locking:** write notes and press *Revise with notes*; old versions move to `characters/_history/v<N>/`. *Approve & lock cast* marks every record `identity_lock` and approved; the storyboard stage starts only after that.
- **No API key?** `characters_blocked` (`claude_api_missing`) and `characters/handoff.json` with a prompt package for any capable model.

Flow: `script_approved` → `characters_generating` → `characters_ready` (needs your review) → `characters_approved`.

| Endpoint | Purpose |
|---|---|
| `POST /api/projects/{id}/characters/generate` | Design or revise (`{"feedback": "..."}`), background job |
| `GET /api/projects/{id}/characters` | Bible + character records |
| `GET /api/projects/{id}/characters/{CHAR_001}/sheet.svg` | The model sheet |
| `POST /api/projects/{id}/characters/approve` | Approve and lock; unlocks storyboard-builder |

## Storyboard (storyboard-builder)
After the cast is approved and locked, Claude turns every scene of the approved script into a few **shots**, chapter by chapter. Only the **front view** of each character exists, so the stage is built around that limit instead of hoping for it: every shot must be drawable from front-facing, standing characters whose expression changes.

- **Closed vocabulary:** shot type (`wide_single_front`, `medium_single_front`, `close_single_front`, `medium_two_front`, `wide_group_front`, plus `card_full` for infographic / title / takeaway scenes), a layout word valid for that type, one of the 12 expressions, a background from the style guide's location library, camera move, lighting. Anything else is rejected.
- **Front-only enforcement:** side, profile, three-quarter, back, over-the-shoulder, top-down, orbit, rotation, walking, running and sitting are rejected in `action` and `props`. Claude must replace them with a front-facing equivalent and explain it in `adaptation_note` (shown in the UI).
- **Timing is never invented:** Claude only picks which transcript segments each shot covers; shots must cover every segment of the chapter once, in order. Times, narration and on-screen text are copied from the approved script.
- **Two formats, composed separately:** the backend turns the layout word into numbers for 16:9 and for 9:16 (`storyboard_layout.py`), respecting the portrait safe areas (top 10% and bottom 20% clear). The panel shows both frames for every shot.
- **Honest scope:** props and backgrounds are listed in `asset_requests` as artwork still to be generated; nothing is reported as drawn. Arm gestures and sitting / walking poses do not exist yet. Pose is always `standing_front`.
- **Revisions:** write notes and press *Revise with notes*; previous versions are kept as `storyboard/storyboard.v<N>.json`. *Approve storyboard* marks every shot approved and unlocks image generation.
- **No API key?** `storyboard_blocked` (`claude_api_missing`) and `storyboard/handoff.json` with one prompt per chapter for any capable model.

Flow: `characters_approved` -> `storyboard_generating` -> `storyboard_ready` (needs your review) -> `storyboard_approved`.

| Endpoint | Purpose |
|---|---|
| `POST /api/projects/{id}/storyboard/generate` | Build or revise (`{"feedback": "..."}`), background job |
| `GET /api/projects/{id}/storyboard` | Read `storyboard.json` |
| `POST /api/projects/{id}/storyboard/approve` | Approve; unlocks image generation |

Approval is one gate for the whole storyboard; per-chapter approval is not built yet.

## Tests
```bash
cd backend
pip install -r requirements-dev.txt
python -m pytest tests -q
```
The storyboard tests cover the frame plans, every rejection rule, the repair attempt, blocking, revisions, approval and the API guards. The turnaround tests cover every hair / outfit / body combination in all four views, all 12 expressions in the side and three-quarter heads, identity colors across views, a hash check that the approved front artwork is unchanged, the pipeline (files, checklist, manifest, history, approval) and the backfill endpoint. Claude itself is replaced by canned answers in the tests.

## Requirements
- Python 3.10+
- Node.js 20+
- An Anthropic API key for live Claude responses (optional for local UI testing)

## Run locally

### 1. Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Add ANTHROPIC_API_KEY to .env if you want live Claude chat
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend
In another terminal:
```bash
cd frontend
npm install
npm run dev
```
Open the URL printed by Vite (normally http://localhost:5173).

The frontend proxies `/api` to `http://localhost:8000`.

## Local-web access
To use the interface from another device on the same trusted Wi-Fi network, start Vite with:
```bash
npm run dev -- --host 0.0.0.0
```
Start the backend bound to `0.0.0.0` only on a trusted private network. Do not expose this starter directly to the public internet. Before public deployment, add authentication, HTTPS, rate limiting, private object storage, and job-queue isolation.

## Project storage
Uploaded audio is stored in `backend/storage/projects/<project_id>/audio/`.
Project metadata is stored in `backend/storage/projects/<project_id>/project.json`.

## Next implementation milestones
1. ~~Add Whisper transcription and word/segment timestamps.~~ Done in v1.2.
1. ~~Script direction from the approved transcript.~~ Done in v1.3.
1. ~~Transcript editor for fixing low-confidence words.~~ Done in v1.4.
1. ~~Character bible with model sheets.~~ Done in v1.5.
2. ~~Storyboard generator with validated, front-view-only shots.~~ Done in v1.6.
2. ~~Turnaround views (three-quarter, side, back) for every character.~~ Done in v1.7 (procedural reference views).
3. Pose sheet (arm gestures, sitting, walking), separated rig layers, then unlock the storyboard vocabulary for the new views, with an approval of the views (next).
3. Connect an image provider for backgrounds, props and hand-drawn-quality side / three-quarter / back art.
4. Add a motion provider / Cartoon Animator export pipeline.
5. Add lip-sync, FFmpeg assembly, review previews, and dual-format rendering.
