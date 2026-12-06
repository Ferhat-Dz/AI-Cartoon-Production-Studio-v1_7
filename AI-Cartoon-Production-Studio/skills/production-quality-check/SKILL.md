---
name: production-quality-check
description: Perform final technical and creative quality checks before publishing.
---
# Production Quality Check

Check:
- Correct narration, no missing or duplicated dialogue, sync drift, clipping, silence errors.
- Character identity and costume continuity.
- Scene timing, transitions, camera motion, animation artifacts, anatomy, and background consistency.
- Subtitle spelling, readability, safe areas, and language.
- 16:9 and 9:16 framing separately.
- Output dimensions, codec, frame rate, audio codec, file size, and successful playback.

Return a report with severity, timestamp, asset ID, evidence, and recommended correction.
Never mark approved if a critical issue remains. Final approval belongs to the user.

## Project links
- Template: `templates/qa-report-template.json`.
- Read `skills/style-guide/SKILL.md` before producing or judging any visual.
- Record every created, changed, or approved asset and every tool call in `manifest.json` (`templates/manifest-template.json`).
