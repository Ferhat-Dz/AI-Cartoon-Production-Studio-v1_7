---
name: style-guide
description: Defines the single visual style for every episode of the educational social-relationships cartoon channel — flat vector 2.5D characters, calm layered backgrounds, a fixed color palette, face and lip-sync rules, pacing for long videos, and topic-sensitivity rules. Use this skill whenever any other skill creates, reviews, or animates a visual (characters, backgrounds, props, infographics, captions, thumbnails), whenever the user mentions style, look, colors, mood, or "make it look like...", and before any image or animation prompt is written, even if the user does not ask for a style guide.
---
# Style Guide — Flat Vector 2.5D (Educational, Social Relationships)

This file is the visual source of truth. Other skills must read it before producing visuals.
`visual-consistency-guard` checks outputs against the tokens below.

## 1. Look in one sentence
Calm, warm, clean flat-vector illustration with soft depth: no outlines, simple expressive faces, layered backgrounds with gentle parallax, and clear infographic breaks.

## 2. Color palette (max 6 palette colors per episode + skin tones)
| Role | Hex | Use |
|---|---|---|
| Canvas / cream | `#F6EFE6` | Light backgrounds, text panels |
| Calm blue | `#7FA8D8` | Clothing, trust/neutral scenes |
| Deep indigo | `#4B4E8C` | Windows, skyline, depth layers |
| Warm coral (channel accent) | `#E8735F` | Key props, highlights, titles |
| Soft gold | `#F2B84B` | Tips, "remember this" moments |
| Ink | `#2B2438` | Hair, text, eyes |

- Skin tones: choose from the fixed set of six natural tones in `style-tokens.json` (`tone_1` porcelain `#F7DCC8`, `tone_2` peach `#F0BE98`, `tone_3` golden `#D9A06C`, `tone_4` caramel `#B97A4A`, `tone_5` umber `#8A5634`, `tone_6` deep `#5E3A24`); never reuse one tone for the whole cast.
- Tone shifts by topic: warmer (coral/gold) for encouragement and connection; cooler (blue/indigo) for conflict, boundaries, reflection. Never use saturated red for a person's face or as a "bad person" signal.
- Keep episode palettes fixed; a new color needs an entry in the manifest.

## 3. Character rules
- **Rendering:** flat fills, no outline strokes, at most one soft shade shape per surface (10–15% darker tone), no gradients on skin.
- **Shape language:** rounded, friendly silhouettes; each character recognizable by silhouette alone (hair shape + clothing block color).
- **Proportions:** about 5–6 heads tall, slightly large head, simplified hands (4 fingers allowed, consistent across the cast).
- **Face:** dot or oval eyes, expressive brows (the main emotion carrier), small nose mark, simple mouth. Eye spacing, brow thickness, and nose mark are locked per character.
- **Emotions:** neutral, happy, sad, surprised, angry, thinking, listening, speaking, plus `awkward`, `relieved`, `anxious`, `confident` for relationship topics.
- **Cast:** diverse in age, skin tone, body type, and ability; no stereotypes by gender, culture, or role.
- **Build as parts for rigging:** head, torso, upper/lower arms, hands, legs, mouth set, eyes/brows — separate layers, so identity never changes between scenes.
- **Lip-sync mouth set (8):** closed, A/I, E, O, U, M/B/P, F/V, L/TH (rest = closed). Keep mouth shapes identical across scenes.

## 4. Backgrounds and depth (2.5D)
- Three layers: foreground (blurred or dark framing elements), midground (characters, props), background (low-contrast architecture/landscape).
- Background contrast stays lower than character contrast; characters must separate from the background by value, not only hue.
- Soft shadows under characters and props, light direction fixed per scene, optional 3–5% grain over the whole frame.
- Parallax camera moves: background 0.3×, midground 1×, foreground 1.4×. Slow pushes and pans only; no shake unless the story needs it.
- A reusable location library (home, café, office, school, park, phone/chat screen) is built once and reused.

## 5. Pacing for long videos (5+ minutes)
- Visual change at least every 5–8 seconds: new angle, new composition, character action, prop close-up, or infographic.
- Infographic/concept beat every 20–30 seconds: icons, diagrams, step lists, comparison cards using the same palette.
- Recurring "Do / Don't" and "Key takeaway" cards with fixed design.
- Chapter structure every 60–90 seconds, with a clear title card and an approval point per chapter.
- On-screen text: short phrases (max ~7 words), large, high contrast, never the only carrier of essential information.

## 6. Topic sensitivity (social relationships)
- Model respectful, consent-based, healthy behavior; show boundaries and communication, not manipulation as a goal.
- Keep all scenes age-appropriate and non-sexualized, including romance topics: no suggestive posing, no physical contact beyond everyday gestures (handshake, hug between friends/family, hand on shoulder with consent shown).
- Conflict and difficult emotions are shown with calm color, restrained poses, and no humiliation of any character.
- For abuse, crisis, or safety topics: no graphic depiction, use symbolic visuals, and add a closing card encouraging trusted-person or professional support.
- Avoid stereotypes, mockery, or shaming of any group.

## 7. Format rules (landscape and portrait)
- 16:9 (1920×1080) and 9:16 (1080×1920) are composed separately.
- Captions: keep inside safe areas; in 9:16 leave the bottom ~20% and top ~10% clear for platform UI.
- Faces and the speaking character stay inside the safe area in both formats.

## 8. Originality
Use this style as a visual language only. Do not reproduce any existing channel's characters, logos, watermarks, thumbnails, or distinctive layouts. Every character, logo, and background must be original to this project.

## 9. Output
Write `style/style-tokens.json` containing: palette hex values, skin-tone set, line/shade rules, mouth set, parallax values, safe-area values, and the approved style version. Increase the version when any token changes, and record it in the manifest.

## 10. Hooks for other skills
- `character-bible`: apply sections 2–3 when defining a character.
- `cartoon-image-generator` / `storyboard-builder`: apply sections 2, 4, 5, 7 in every prompt and shot.
- `animation-director`: apply the mouth set and parallax values.
- `visual-consistency-guard`: check palette, outline absence, face lock, mouth set, and style version.
