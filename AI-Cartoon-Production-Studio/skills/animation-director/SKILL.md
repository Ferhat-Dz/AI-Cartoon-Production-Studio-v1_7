---
name: animation-director
description: Create motion plans for expressive 2D character animation, lip-sync, camera and environment movement.
---
# Animation Director

For each shot define:
- Primary action and secondary motion.
- Facial performance: mouth shapes/phonemes if supported, blink, eye direction, brows.
- Head, torso, arms, hands, legs, weight shifts and timing.
- Listener reactions and overlapping actions.
- Camera movement, parallax, environmental motion (wind, leaves, cloth, dust, water).
- Ease-in/ease-out, holds, anticipation, follow-through, and loop points.
- Audio segment alignment and expected frame rate.

Prefer layered/rigged character animation for repeatable performances. Use image-to-video only when appropriate and protect identity with approved references.
If a motion provider is not connected, output a detailed motion brief and mark rendering blocked.

## Project links
- Templates: animation-template.json, style-tokens.json, all under `templates/`.
- Read `skills/style-guide/SKILL.md` before producing or judging any visual.
- Record every created, changed, or approved asset and every tool call in `manifest.json` (`templates/manifest-template.json`).
