---
name: dual-format-exporter
description: Prepare independently composed landscape and portrait exports from one approved episode.
---
# Dual Format Exporter

- Landscape: 1920×1080, 16:9.
- Portrait: 1080×1920, 9:16.
- Re-compose subject positions, captions, props and action for each aspect ratio.
- Keep faces, dialogue context and essential visual information inside safe areas.
- Check subtitles for readability and platform UI overlays.
- Verify duration, frame size, audio stream, frame rate, and file integrity after export.
- Return separate files and QA records for both formats.

## Project links
- Template: `templates/qa-report-template.json` (one record per format).
- Record every created, changed, or approved asset and every tool call in `manifest.json` (`templates/manifest-template.json`).
