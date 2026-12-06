---
name: audio-analyzer
description: Analyze uploaded narration audio and prepare a timestamped transcript and speaker map for cartoon production.
---
# Audio Analyzer

## Inputs
- Audio asset path and metadata.
- Optional language hint and known speaker names.

## Procedure
1. Verify the audio file exists, is readable, and has a supported format.
2. Obtain duration, sample rate, and channel count using an available audio tool.
3. Transcribe using a connected speech-to-text provider (e.g. Whisper).
4. Preserve exact wording; mark uncertain words rather than guessing.
5. Return segment timestamps, speaker IDs, pauses, emphasis, emotion cues, and confidence where available.
6. Do not invent word-level timing if the provider only returns segment-level timing.

## Output
Write `transcript.json` using `templates/transcript.schema.json`.
Report provider, model, duration, language, and any uncertain segments.
Stop for user review when transcript confidence is low or language is uncertain.

## Blockers
If no transcription provider is connected, mark `blocked: transcription_provider_missing`; do not claim transcription is complete.

## Project links
- Template: `templates/transcript.schema.json`.
- Record the source audio and the transcript in `manifest.json` (`templates/manifest-template.json`).

## Backend integration
- Transcription runs in the backend (`POST /api/projects/{id}/transcribe`). Report it as complete only when the project status is `transcript_ready` or `transcript_approved`.
- `transcript.json` may also contain `words` (word timings, only if the provider returned them), `pauses`, `uncertain_segments`, `uncertain_words`, `review_required`, and `review_reasons`. `speaker_id` and `emotion` stay `null` unless a connected tool provides them; never fill them by guessing.
- Blocked reasons: `transcription_provider_missing`, `audio_unreadable`, `audio_missing`, `audio_too_large_for_provider`, `dependency_missing`, `provider_error`, `invalid_transcript`. Explain the reason and the fix to the user.
- When `review_required` is true, list the uncertain segments and ask the user to review before approval. The script-director skill starts only after the transcript is approved.
- Corrections: the user can edit segment text (`PATCH /api/projects/{id}/transcript`). Segment IDs and timing never change; edited segments carry `edited`, `original_text`, and `reviewed`, and an `edit_log` records every change. Word timing survives only a 1:1 word replacement; otherwise that segment falls back to segment-level timing (`timing_precision: "mixed"`). Saving resets the approval, so the user must approve the corrected transcript again.
