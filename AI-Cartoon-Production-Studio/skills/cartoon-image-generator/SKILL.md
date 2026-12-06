---
name: cartoon-image-generator
description: Generate 2D cartoon character, background, prop, and scene image assets through a connected image provider.
---
# Cartoon Image Generator

1. Check available image-generation tools/providers before choosing one.
2. Use approved character references and style references when supported.
3. Generate assets as separate reusable layers when the provider supports it: characters, background, props.
4. Generate scene compositions for 16:9 and 9:16 where framing differs.
5. Save outputs with stable IDs and metadata; never overwrite approved masters.
6. Return actual asset paths/IDs, dimensions, provider, prompt version, and generation status.
7. If no image provider is connected, return a ready-to-run provider-neutral prompt package and mark generation blocked.

No text, logos, or watermarks in artwork unless explicitly requested.

## Project links
- Templates: style-tokens.json, character-template.json, all under `templates/`.
- Read `skills/style-guide/SKILL.md` before producing or judging any visual.
- Record every created, changed, or approved asset and every tool call in `manifest.json` (`templates/manifest-template.json`).
