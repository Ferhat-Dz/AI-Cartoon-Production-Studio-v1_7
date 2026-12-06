---
name: character-bible
description: Create reusable character identities and reference specifications for consistent 2D cartoon production.
---
# Character Bible

For each character define:
- Stable `character_id` and canonical name.
- Age design (not inferred from voice alone), silhouette, proportions, face geometry, hair, palette, outfit, accessories.
- Front, side, three-quarter, and back reference requirements.
- Expression sheet: neutral, happy, sad, surprised, angry, thinking, listening, speaking.
- Pose sheet: standing, sitting, walking, pointing, gesturing, listening.
- Negative constraints: features that must not drift.

Use approved reference images as the source of truth. Never replace an approved face or outfit without explicit user approval.
Output `characters/<character_id>.json` and an asset checklist.

## Project links
- Template: `templates/character-template.json` (extended with `render_spec`, `asset_checklist`, `negative_constraints`).
- Read `skills/style-guide/SKILL.md` before producing or judging any visual.
- Record every created, changed, or approved asset and every tool call in `manifest.json` (`templates/manifest-template.json`).

## Backend integration
- The backend runs this stage (`POST /api/projects/{id}/characters/generate`). Report it as complete only when the project status is `characters_ready` or `characters_approved`.
- Choose designs only from the style guide's vocabulary: `skin_tone_id` (six fixed tones), palette tokens for clothing, parametric hair / face / outfit options. Do not invent colors for skin or clothing.
- Cast rules enforced by the backend: exactly the characters from the approved script, a range of skin tones, and no two characters sharing both hair style and top color.
- The backend renders a deterministic front-view model sheet (SVG) with 12 expressions and the 8 lip-sync mouths, and a **turnaround sheet** (`characters/<id>.turnaround.svg`) with the front, three-quarter, side and back views of the same locked design. The three views are procedural reference views built from simple shapes in the same style (the three-quarter turn is an approximation); they are marked `generated` with `kind: procedural_svg` in the asset checklist and are not hand-drawn art. A pose sheet and separated rig layers are still `required`; never call them done until the backend, a provider or an artist supplies them.
- An existing cast (designed before the turnaround existed) gets its views from `POST /api/projects/{id}/characters/turnaround`; designs, colors and approvals do not change.
- The user must approve the cast (`POST /api/projects/{id}/characters/approve`) before storyboard-builder starts. Approved designs are identity-locked: changing a face or outfit needs explicit user approval.
