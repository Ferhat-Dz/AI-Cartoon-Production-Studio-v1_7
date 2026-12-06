"""Human corrections to the transcript (audio-analyzer review step).

- Only the text of existing segments can change; segment IDs and timing stay exactly as transcribed.
- Word timings are kept only when the number of words is unchanged (a 1:1 replacement);
  otherwise the segment falls back to segment-level timing. Word timing is never invented.
- A segment the user edits or confirms counts as reviewed and is no longer flagged as uncertain.
- Every save creates a new transcript version; the previous file is kept as transcript.v<N>.json.
- Saving resets the transcript approval: the user must approve the corrected transcript again.
"""
import json
import re
import shutil
from datetime import datetime, timezone

from . import config
from .storage import get_project, update_manifest, update_project
from .transcription import TranscriptionBlocked, _validate

EDITABLE = {"transcript_ready", "transcript_approved"}
MAX_TEXT = 1000
LOW_CONF_REASON = "below the confidence threshold"


class EditError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f]", " ", text)).strip()


def _status_error(status: str) -> EditError:
    if status == "transcribing":
        return EditError(409, "Transcription is still running; wait until it finishes.")
    if status.startswith(("script", "storyboard")) or status in ("characters_approved", "assets_approved",
                                                  "animation_approved", "composed", "exported"):
        return EditError(409, "A script was already generated from this transcript, so editing it now would make "
                              "the script out of date. Redo the script stage first.")
    return EditError(409, f"The transcript cannot be edited while the status is '{status}'.")


def apply_edits(project_id: str, edits: list, note: str | None = None) -> tuple[dict, dict]:
    project = get_project(project_id)
    if not project:
        raise EditError(404, "Project not found")
    if project["status"] not in EDITABLE:
        raise _status_error(project["status"])
    path = config.PROJECTS_DIR / project_id / "transcript" / "transcript.json"
    if not path.exists():
        raise EditError(404, "Transcript is not available yet")
    doc = json.loads(path.read_text(encoding="utf-8"))
    by_id = {s["id"]: s for s in doc["segments"]}

    seen, modified, changed_ids = set(), False, []
    new_version = project.get("transcript_version", 1) + 1
    at = datetime.now(timezone.utc).isoformat()
    for e in edits:
        if e.id in seen:
            raise EditError(422, f"Segment {e.id} appears more than once.")
        seen.add(e.id)
        seg = by_id.get(e.id)
        if seg is None:
            raise EditError(422, f"Unknown segment id {e.id}.")
        text = _clean(e.text)
        if not text:
            raise EditError(422, f"Segment {e.id}: the text cannot be empty.")
        if len(text) > MAX_TEXT:
            raise EditError(422, f"Segment {e.id}: the text is longer than {MAX_TEXT} characters.")

        old = seg["text"]
        was_reviewed = bool(seg.get("reviewed"))
        if text != old:
            seg.setdefault("original_text", old)
            seg["text"] = text
            seg["edited"] = True
            words = seg.get("words")
            if words:
                tokens = text.split()
                if len(tokens) == len(words):  # 1:1 replacement keeps the real timings
                    for w, tok in zip(words, tokens):
                        if w["word"] != tok:
                            w["word"], w["probability"], w["edited"] = tok, None, True
                else:
                    del seg["words"]
                    seg["words_removed_after_edit"] = True
            changed_ids.append(e.id)
            doc.setdefault("edit_log", []).append(
                {"at": at, "version": new_version, "segment_id": e.id, "before": old, "after": text})
            modified = True
        if not was_reviewed:
            modified = True
        seg["reviewed"] = True
        seg.pop("uncertain_words", None)

    if not modified:
        raise EditError(422, "Nothing to save: the text is unchanged and the segments were already reviewed.")

    threshold = config.CONFIDENCE_REVIEW_THRESHOLD
    doc["uncertain_segments"] = [s["id"] for s in doc["segments"]
                                 if s.get("confidence") is not None and s["confidence"] < threshold and not s.get("reviewed")]
    reasons = [r for r in doc.get("review_reasons", []) if LOW_CONF_REASON not in r]
    if doc["uncertain_segments"]:
        reasons.insert(0, f"{len(doc['uncertain_segments'])} segment(s) {LOW_CONF_REASON} ({threshold}).")
    doc["review_reasons"], doc["review_required"] = reasons, bool(reasons)
    with_words = sum(1 for s in doc["segments"] if s.get("words"))
    doc["timing_precision"] = "word" if with_words == len(doc["segments"]) else ("segment" if with_words == 0 else "mixed")
    doc["last_edited_at"], doc["edited_by"] = at, "user"

    try:
        _validate(doc)
    except TranscriptionBlocked as exc:
        raise EditError(500, exc.detail or exc.reason)

    folder = path.parent
    backup = folder / f"transcript.v{new_version - 1}.json"
    shutil.copy2(path, backup)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)

    updated = update_project(project_id, status="transcript_ready", approvals={"transcript": "pending"},
                             transcript_version=new_version)

    def mutate(m):
        for a in m.setdefault("generated_assets", []):
            if a.get("type") == "transcript" and a.get("status") in ("draft", "approved"):
                a["status"] = "superseded"
        m["generated_assets"].append({
            "asset_id": f"TRANSCRIPT_{new_version:03d}", "type": "transcript", "path": "transcript/transcript.json",
            "version": new_version, "status": "draft", "created_by_skill": "transcript-editor", "provider": "user",
            "edited_segments": changed_ids, "reviewed_segments": sorted(seen), "review_required": doc["review_required"],
            "previous_version_path": f"transcript/{backup.name}", "created_at": at})
        m.setdefault("events", []).append({"at": at, "event": "transcript_edited", "version": new_version,
                                           "edited_segments": changed_ids, "reviewed_segments": sorted(seen),
                                           "note": (note or "").strip() or None})
    update_manifest(project_id, mutate)
    return updated, doc
