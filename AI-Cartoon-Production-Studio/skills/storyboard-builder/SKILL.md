---
name: storyboard-builder
description: Convert the approved script into timed 2D cartoon storyboard shots for landscape and portrait delivery, using only front-facing character artwork.
---
# Storyboard Builder

Each shot must specify:
- `scene_id`, `shot_id`, start/end time, source transcript segment IDs.
- Visible characters and their screen positions.
- Shot size, camera angle, camera movement.
- Character pose, expression, action, and who is speaking/listening.
- Background, props, environmental motion, lighting, palette.
- Dialogue/subtitle region and safe areas.
- Landscape composition and portrait re-composition notes.

Do not assume a single 16:9 frame can be cropped into 9:16. Create composition instructions for both.
Submit storyboard for human approval before image generation.

## Front-view-only constraint (v1)
Only the **front** view of each character exists (side, three-quarter and back references are still `required` in the
character records). Every shot must be drawable with front-facing, standing characters whose expression changes.
Never use or describe: side view, profile, three-quarter view, back view or turning away, over-the-shoulder, top-down or
dramatic angles, camera orbit, rotation, walking, running or sitting. Replace them with a front-facing equivalent and record the
change in `adaptation_note`. Examples: "looks behind him" -> front-facing surprised reaction; "walks in from the right" -> the
character is already placed on the right; "turns his back and leaves" -> front-facing sad or withdrawn expression;
over-the-shoulder dialogue -> `medium_two_front`.

## Vocabulary (closed lists; anything else is rejected)
| Shot type | Characters | Layout words |
|---|---|---|
| `wide_single_front`, `medium_single_front`, `close_single_front` | 1 | `left`, `center`, `right` |
| `medium_two_front` | 2 | `balanced`, `offset_left`, `offset_right` |
| `wide_group_front` | 3-4 | `centered_cluster`, `lineup`, `triangle` (triangle: exactly 3) |
| `card_full` | 0 | `none` (only for infographic / title_card / takeaway_card scenes and scenes without characters) |

- `purpose`: setup, reaction, dialogue, emphasis, reveal, transition.
- `expression`: the 12 expressions of the character template. `pose` is always `standing_front`; camera angle is always `eye_level_front`.
- `background_id`: home, cafe, office, school, park, phone_screen, plain_canvas (the style guide's location library). Map the outline's location to the nearest one and mention a poor match in `adaptation_note`.
- `camera_movement`: static or a slow parallax push / pull / pan. `lighting`: warm_soft (encouragement, connection), cool_soft (conflict, boundaries, reflection), neutral_soft.
- Props: at most 2 per shot, up to 4 words each; they are listed as assets to generate later, never as existing artwork.
- Characters are listed left to right in screen order. Use as few shots as clarity needs; split a scene only at a segment boundary, and keep a visual change at least every 5-8 seconds (style guide).

## Project links
- Template: `templates/scene-template.json`.
- Read `skills/style-guide/SKILL.md` before producing or judging any visual.
- Record every created, changed, or approved asset and every tool call in `manifest.json` (`templates/manifest-template.json`).

## Backend integration
- The backend runs this stage chapter by chapter (`POST /api/projects/{id}/storyboard/generate`). Report it as complete only when the project status is `storyboard_ready` or `storyboard_approved`.
- Claude chooses only the vocabulary above and the transcript segments each shot covers. The backend copies timing, narration and on-screen text from the approved script, fills pose and camera angle, and computes the 16:9 and 9:16 frame plans (`storyboard_layout.py`) so the two formats are composed separately and respect the safe areas.
- Rejected: unknown ids or words, a card on a character scene (or the reverse), wrong character counts for the shot type, invalid layouts, a speaker who is not visible, segment gaps or overlaps, and any `action` or prop that asks for an unsupported view or pose. Claude gets one repair attempt per chapter, then the stage is blocked with the reason.
- Output: `storyboard/storyboard.json` (shots, chapters, `asset_requests` for backgrounds, props and cards). Previous versions are kept as `storyboard.v<N>.json`.
- The user must approve the storyboard (`POST /api/projects/{id}/storyboard/approve`) before image generation starts.
