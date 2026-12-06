---
name: visual-consistency-guard
description: Check generated cartoon frames against approved character and style references.
---
# Visual Consistency Guard

Compare each output against approved references for:
- Face shape, eyes, hair, skin/fur tone where applicable, silhouette and proportions.
- Clothing, accessories, color palette, line weight, shading, and rendering style.
- Character count, anatomy, hands, props, background continuity, and unwanted text.
Return pass / revise / reject with specific differences and frame/asset identifiers.
Do not automatically alter an approved reference. Route corrections to the responsible generation step.

## Project links
- Templates: style-tokens.json, character-template.json, all under `templates/`.
- Read `skills/style-guide/SKILL.md` before producing or judging any visual.
- Record every created, changed, or approved asset and every tool call in `manifest.json` (`templates/manifest-template.json`).
