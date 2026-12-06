---
name: topic-and-narration-writer
description: Before narration is recorded, research and suggest popular, well-sourced video topics and titles, then write a chaptered, voice-ready narration script of a target length for the educational cartoon studio.
---
# Topic and Narration Writer

Runs BEFORE `audio-analyzer`. The studio starts from narration audio, so this skill produces the text that the user records (for example in ElevenLabs) and feeds into the pipeline.

## Inputs
- Channel niche or theme (default: educational videos about social relationships).
- Target length (default 5 minutes; 10 minutes allowed) and narration language (default English).
- Audience, tone, and anything the user wants to avoid.
- Optional: a topic the user already chose, or a script they wrote (then skip to step 4 and only polish).

Read `style-guide/SKILL.md` section 5 (pacing) and section 6 (topic sensitivity) before choosing topics or writing.

## Procedure
1. **Research (web search required).** Run several separate searches: trending questions people ask in the niche, existing popular videos and articles on candidate topics, and what is missing or poorly explained. Use the current year in queries. Note each source.
2. **Shortlist 8 titles.** For each: title (under 60 characters), hook angle, target viewer, why it is likely to attract views (cite the source or say plainly it is a judgment), difficulty to visualize with front-facing cartoon characters, and a sensitivity note. Mix formats: question, how-to, myth-busting, list.
   - Never claim view counts, rankings, or analytics you did not read in a source. You cannot see the user's channel analytics; say so.
   - Do not copy another channel's title, script, characters, or distinctive structure. Titles may share a topic, not wording.
   - Skip or reframe topics the style guide restricts (abuse, crisis, safety): symbolic treatment only, with a closing support card.
3. **Gate 1: user picks a title** (or asks for new ones). Do not write the script before this.
4. **Outline.** Chapters of about 60-90 seconds each, with one idea per chapter. Budget words from the target length at about 130 words per minute (measured on a real ElevenLabs narration: 62 words in 29 seconds), so 5 minutes is about 650-750 words and 10 minutes about 1,300-1,500. Include a hook (first 10 seconds), a chapter title card per chapter, a concept or infographic beat about every 20-30 seconds, a takeaway, and a short closing line.
5. **Write the narration.** Rules for voice-ready text:
   - Short sentences; one idea per sentence; end each sentence with a clear full stop so natural pauses fall where scenes can change.
   - Spell out numbers and symbols; avoid abbreviations, emojis, parentheses, stage directions, and speaker labels inside the narration.
   - A blank line between chapters; chapter markers only in the annotated file, never in the clean file.
   - Plain, warm, respectful language; model healthy, consent-based behavior; no shaming of any group; age-appropriate.
   - State facts only if a source supports them; keep advice general, not clinical or legal.
6. **Check.** Count words, estimate duration at 130 words per minute, and report the gap to the target. Adjust until within about 10 percent.
7. **Gate 2: user approves the script** before recording. Revisions change only what was asked.
8. **Handoff.** Tell the user to record the clean narration, then upload the audio so `audio-analyzer` can transcribe it. The recorded audio, not this text, is the timing authority.

## Output
Write to `topic/`:
- `ideas.md` - the shortlist with sources and the chosen title.
- `outline.md` - chapters, word budget per chapter, planned infographic and takeaway beats.
- `narration.txt` - clean text to paste into the voice tool.
- `narration-annotated.md` - same text with chapter markers, estimated timings (marked as estimated), and suggested visuals using only front-facing standing characters.

## Blockers
If web search is unavailable (the studio's own Claude adapter has no search tool), say so, offer titles from general knowledge clearly labelled as unsourced, and ask the user to confirm the topic or to run this stage in a chat that has web search.

## Project links
- Record the chosen title, sources, and approvals in `manifest.json` (`templates/manifest-template.json`).
- Next stage: `audio-analyzer`.
