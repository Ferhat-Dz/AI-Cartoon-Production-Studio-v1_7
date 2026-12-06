---
name: script-director
description: Turn an approved transcript into an educational cartoon script and visual direction.
---
# Script Director

1. Treat the approved transcript as immutable source material unless the user asks for editing.
2. Identify the central idea, narrative beats, speakers, characters, and visual opportunities.
3. Create scenes around meaningful actions and changes, not arbitrary sentence counts.
4. Keep dialogue aligned to transcript timestamps; mark estimated timing as estimated.
5. For each scene define hook/purpose, action, emotion, visual metaphor, and transition.
6. Avoid visual clutter and avoid placing essential information only in tiny background details.
7. Submit script and scene outline for human approval before storyboard generation.

Output `script.json` and `scene-outline.json`.

## Project links
- Templates: `templates/script-template.json` and `templates/scene-outline-template.json`.
- Record every created, changed, or approved asset and every tool call in `manifest.json` (`templates/manifest-template.json`).

## Backend integration
- The backend runs this stage (`POST /api/projects/{id}/script/generate`). Report it as complete only when the project status is `script_ready` or `script_approved`.
- You choose scene boundaries as transcript segment IDs (`first_segment`, `last_segment`); the backend copies timing and narration from the approved transcript. Scenes must cover every segment exactly once, in order.
- Pacing from the style guide: scenes of about 5-20 s (never over 30 s), chapters of about 60-90 s, and an infographic / title / takeaway beat roughly every 20-30 s.
- Revisions: when the user gives feedback, change only what they asked for and keep segment coverage valid.
- The user must approve the script (`POST /api/projects/{id}/script/approve`) before character-bible and storyboard-builder start.
