---
name: scene-compositor
description: Assemble approved scene renders, narration, sound effects, subtitles and transitions.
---
# Scene Compositor

1. Verify every referenced asset exists and has an approved status.
2. Align scenes to transcript timestamps and preserve intentional pauses.
3. Mix narration clearly above effects; do not add music unless requested or licensed.
4. Use consistent frame rate, dimensions, color handling, and audio sample rate.
5. Produce review proxies before final renders.
6. Keep project files and an edit decision list for reproducibility.
7. Never claim final export succeeded until FFmpeg or the chosen editor returns success and the output is verified.

## Project links
- Templates: scene-template.json, animation-template.json, all under `templates/`.
- Record every created, changed, or approved asset and every tool call in `manifest.json` (`templates/manifest-template.json`).
