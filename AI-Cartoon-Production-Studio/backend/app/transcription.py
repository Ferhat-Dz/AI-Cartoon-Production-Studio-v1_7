"""Speech-to-text layer for the audio-analyzer skill.

Rules taken from skills/audio-analyzer/SKILL.md:
- verify the audio is readable and measure duration / sample rate / channels first;
- preserve exact wording, mark uncertain text instead of guessing;
- never invent word-level timing, speakers, or emotions;
- never report success unless the provider really returned a transcript;
- if no provider is available, report `transcription_provider_missing` and stop.
"""
import importlib.util
import json
import math
import shutil
import subprocess
import threading
import wave
from datetime import datetime, timezone
from pathlib import Path

from . import config
from .storage import get_project, update_manifest, update_project

OPENAI_MAX_BYTES = 25 * 1024 * 1024
_model = None
_model_lock = threading.Lock()


class TranscriptionBlocked(Exception):
    """Raised when a stage cannot continue; `reason` is a short machine-readable code."""

    def __init__(self, reason: str, detail: str = ""):
        super().__init__(detail or reason)
        self.reason = reason
        self.detail = detail


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------- provider status
def provider_status() -> dict:
    provider = config.TRANSCRIPTION_PROVIDER
    if provider == "faster-whisper":
        ready = importlib.util.find_spec("faster_whisper") is not None
        return {
            "provider": provider, "ready": ready, "model": config.WHISPER_MODEL,
            "reason": None if ready else "transcription_provider_missing",
            "hint": None if ready else "Run: pip install -r requirements-transcription.txt",
        }
    if provider == "openai":
        has_pkg = importlib.util.find_spec("openai") is not None
        has_key = bool(config.OPENAI_API_KEY)
        ready = has_pkg and has_key
        hint = None
        if not has_pkg:
            hint = "Install the `openai` package (see requirements-transcription.txt)."
        elif not has_key:
            hint = "Set OPENAI_API_KEY in backend/.env."
        return {
            "provider": provider, "ready": ready, "model": config.OPENAI_TRANSCRIBE_MODEL,
            "reason": None if ready else "transcription_provider_missing", "hint": hint,
        }
    return {
        "provider": provider, "ready": False, "model": None,
        "reason": "transcription_provider_missing",
        "hint": "TRANSCRIPTION_PROVIDER must be 'faster-whisper' or 'openai'.",
    }


# ---------------------------------------------------------------- audio probe
def probe_audio(path: Path) -> dict:
    """Duration, sample rate and channels using ffprobe, or the wave module for WAV files."""
    info = {"duration_seconds": None, "sample_rate": None, "channels": None, "tool": None}
    if shutil.which("ffprobe"):
        try:
            result = subprocess.run(
                ["ffprobe", "-v", "error", "-select_streams", "a:0",
                 "-show_entries", "stream=sample_rate,channels:format=duration",
                 "-of", "json", str(path)],
                capture_output=True, text=True, timeout=60,
            )
        except (OSError, subprocess.TimeoutExpired):
            result = None
        if result is not None:
            if result.returncode != 0:
                raise TranscriptionBlocked("audio_unreadable", (result.stderr or "ffprobe could not read the file").strip()[:300])
            data = json.loads(result.stdout or "{}")
            streams = data.get("streams") or []
            if not streams:
                raise TranscriptionBlocked("audio_unreadable", "No audio stream found in the file.")
            stream, fmt = streams[0], data.get("format", {})
            info.update(
                duration_seconds=round(float(fmt["duration"]), 3) if fmt.get("duration") else None,
                sample_rate=int(stream["sample_rate"]) if stream.get("sample_rate") else None,
                channels=int(stream["channels"]) if stream.get("channels") else None,
                tool="ffprobe",
            )
            return info
    if path.suffix.lower() == ".wav":
        try:
            with wave.open(str(path), "rb") as w:
                info.update(duration_seconds=round(w.getnframes() / w.getframerate(), 3),
                            sample_rate=w.getframerate(), channels=w.getnchannels(), tool="wave")
        except (wave.Error, EOFError) as exc:
            raise TranscriptionBlocked("audio_unreadable", str(exc)[:300])
    return info


# ---------------------------------------------------------------- providers
def _load_faster_whisper():
    global _model
    with _model_lock:
        if _model is None:
            from faster_whisper import WhisperModel
            _model = WhisperModel(config.WHISPER_MODEL, device=config.WHISPER_DEVICE,
                                  compute_type=config.WHISPER_COMPUTE_TYPE)
        return _model


def _transcribe_faster_whisper(path: Path, language: str | None) -> dict:
    model = _load_faster_whisper()
    segments, info = model.transcribe(
        str(path), language=language, word_timestamps=config.WHISPER_WORD_TIMESTAMPS,
        vad_filter=True, condition_on_previous_text=False,  # avoids repetition loops on long audio
    )
    out = []
    for s in segments:  # generator: decoding happens here
        words = [{"word": w.word.strip(), "start": round(w.start, 3), "end": round(w.end, 3),
                  "probability": round(w.probability, 3)} for w in (s.words or [])]
        out.append({
            "start": s.start, "end": s.end, "text": s.text.strip(),
            "confidence": math.exp(s.avg_logprob) if s.avg_logprob is not None else None,
            "words": words,
        })
    return {"language": info.language, "language_probability": info.language_probability,
            "duration": info.duration, "model": config.WHISPER_MODEL, "segments": out}


def _get(obj, key, default=None):
    return obj.get(key, default) if isinstance(obj, dict) else getattr(obj, key, default)


def _transcribe_openai(path: Path, language: str | None) -> dict:
    if path.stat().st_size > OPENAI_MAX_BYTES:
        raise TranscriptionBlocked(
            "audio_too_large_for_provider",
            "The OpenAI transcription API accepts files up to 25 MB. Use faster-whisper or compress the audio.")
    from openai import OpenAI
    client = OpenAI(api_key=config.OPENAI_API_KEY)
    kwargs = {"model": config.OPENAI_TRANSCRIBE_MODEL, "response_format": "verbose_json",
              "timestamp_granularities": ["segment", "word"]}
    if language:
        kwargs["language"] = language
    with path.open("rb") as handle:
        resp = client.audio.transcriptions.create(file=handle, **kwargs)
    all_words = [{"word": str(_get(w, "word", "")).strip(), "start": float(_get(w, "start")),
                  "end": float(_get(w, "end")), "probability": None} for w in (_get(resp, "words") or [])]
    out = []
    for s in (_get(resp, "segments") or []):
        start, end = float(_get(s, "start")), float(_get(s, "end"))
        logprob = _get(s, "avg_logprob")
        out.append({
            "start": start, "end": end, "text": str(_get(s, "text", "")).strip(),
            "confidence": math.exp(logprob) if logprob is not None else None,
            "words": [w for w in all_words if start - 0.01 <= w["start"] < end + 0.01],
        })
    return {"language": language or _get(resp, "language"), "language_probability": None,
            "duration": _get(resp, "duration"), "model": config.OPENAI_TRANSCRIBE_MODEL, "segments": out}


def _transcribe(path: Path, language: str | None) -> dict:
    if config.TRANSCRIPTION_PROVIDER == "openai":
        return _transcribe_openai(path, language)
    return _transcribe_faster_whisper(path, language)


# ---------------------------------------------------------------- transcript document
def build_transcript(raw: dict, probe: dict) -> dict:
    segments, uncertain, pauses, reasons = [], [], [], []
    previous = None
    for s in raw["segments"]:
        text = (s.get("text") or "").strip()
        if not text:
            continue
        sid = f"SEG_{len(segments) + 1:03d}"
        conf = s.get("confidence")
        conf = None if conf is None else round(max(0.0, min(1.0, conf)), 3)
        seg = {"id": sid, "start": round(s["start"], 3), "end": round(s["end"], 3), "text": text,
               "speaker_id": None, "emotion": None, "confidence": conf}  # no diarization / emotion model: left null
        words = s.get("words") or []
        if words:
            seg["words"] = words
            weak = [w["word"] for w in words
                    if w.get("probability") is not None and w["probability"] < config.WORD_CONFIDENCE_THRESHOLD]
            if weak:
                seg["uncertain_words"] = weak
        if conf is not None and conf < config.CONFIDENCE_REVIEW_THRESHOLD:
            uncertain.append(sid)
        if previous is not None and seg["start"] - previous["end"] >= config.PAUSE_MIN_SECONDS:
            pauses.append({"after_segment": previous["id"], "start": previous["end"], "end": seg["start"],
                           "seconds": round(seg["start"] - previous["end"], 3)})
        segments.append(seg)
        previous = seg

    if not segments:
        reasons.append("No speech was detected in the audio.")
    if uncertain:
        reasons.append(f"{len(uncertain)} segment(s) below the confidence threshold ({config.CONFIDENCE_REVIEW_THRESHOLD}).")
    lang_prob = raw.get("language_probability")
    if lang_prob is not None and lang_prob < 0.85:
        reasons.append(f"Language detection is uncertain ({lang_prob:.2f}).")

    doc = {
        "language": raw.get("language") or "unknown",
        "language_probability": None if lang_prob is None else round(lang_prob, 3),
        "provider": config.TRANSCRIPTION_PROVIDER,
        "model": raw.get("model"),
        "audio": {"sample_rate": probe.get("sample_rate"), "channels": probe.get("channels"),
                  "probe_tool": probe.get("tool")},
        "timing_precision": "word" if any(s.get("words") for s in segments) else "segment",
        "segments": segments,
        "pauses": pauses,
        "uncertain_segments": uncertain,
        "review_required": bool(reasons),
        "review_reasons": reasons,
        "generated_at": _now(),
    }
    duration = probe.get("duration_seconds") or raw.get("duration")
    if duration is not None:
        doc["duration_seconds"] = round(float(duration), 3)
    return doc


def _validate(doc: dict) -> None:
    try:
        from jsonschema import ValidationError, validate
    except ImportError:
        raise TranscriptionBlocked("dependency_missing", "The `jsonschema` package is required. Run: pip install -r requirements.txt")
    schema = json.loads((config.TEMPLATES_DIR / "transcript.schema.json").read_text(encoding="utf-8"))
    try:
        validate(doc, schema)
    except ValidationError as exc:
        raise TranscriptionBlocked("invalid_transcript", f"Transcript does not match the schema: {exc.message}")


# ---------------------------------------------------------------- pipeline
def find_audio(project_id: str) -> Path | None:
    matches = sorted((config.PROJECTS_DIR / project_id / "audio").glob("narration.*"))
    return matches[0] if matches else None


def _record_success(project_id: str, version: int, doc: dict, backup: str | None) -> None:
    def mutate(m):
        for asset in m.setdefault("generated_assets", []):
            if asset.get("type") == "transcript" and asset.get("status") in ("draft", "approved"):
                asset["status"] = "superseded"
        m["generated_assets"].append({
            "asset_id": f"TRANSCRIPT_{version:03d}", "type": "transcript", "path": "transcript/transcript.json",
            "version": version, "status": "draft", "created_by_skill": "audio-analyzer",
            "provider": doc["provider"], "model": doc.get("model"), "review_required": doc["review_required"],
            "previous_version_path": backup, "created_at": doc["generated_at"],
        })
        m.setdefault("tool_provenance", []).append({
            "tool": doc["provider"], "version": doc.get("model"), "invoked_by_skill": "audio-analyzer",
            "at": doc["generated_at"], "result": "success"})
        m.setdefault("events", []).append({"at": doc["generated_at"], "event": "transcript_created", "version": version})
    update_manifest(project_id, mutate)


def _record_blocked(project_id: str, reason: str, detail: str) -> None:
    def mutate(m):
        m.setdefault("tool_provenance", []).append({
            "tool": config.TRANSCRIPTION_PROVIDER, "version": None, "invoked_by_skill": "audio-analyzer",
            "at": _now(), "result": "blocked", "reason": reason})
        m.setdefault("events", []).append({"at": _now(), "event": "transcription_blocked", "reason": reason})
    update_manifest(project_id, mutate)


def run_transcription(project_id: str, language: str | None) -> None:
    """Runs in a background thread. Always ends in `transcript_ready` or `transcription_blocked`."""
    try:
        update_project(project_id, status="transcribing", blocked_reason=None, blocked_detail=None,
                       transcription_started_at=_now())
        audio = find_audio(project_id)
        if audio is None:
            raise TranscriptionBlocked("audio_missing", "No narration file was found for this project.")
        probe = probe_audio(audio)  # readability check comes first
        status = provider_status()
        if not status["ready"]:
            raise TranscriptionBlocked("transcription_provider_missing", status.get("hint") or "")
        raw = _transcribe(audio, language)
        doc = build_transcript(raw, probe)
        _validate(doc)

        folder = config.PROJECTS_DIR / project_id / "transcript"
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / "transcript.json"
        version, backup = 1, None
        if target.exists():  # keep the previous transcript instead of overwriting it
            existing = sorted(folder.glob("transcript.v*.json"))
            version = len(existing) + 2
            backup_path = folder / f"transcript.v{version - 1}.json"
            shutil.copy2(target, backup_path)
            backup = f"transcript/{backup_path.name}"
        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(target)

        update_project(project_id, status="transcript_ready", approvals={"transcript": "pending"},
                       transcript_version=version, transcription_finished_at=_now())
        _record_success(project_id, version, doc, backup)
    except TranscriptionBlocked as exc:
        update_project(project_id, status="transcription_blocked", blocked_reason=exc.reason,
                       blocked_detail=exc.detail or None)
        _record_blocked(project_id, exc.reason, exc.detail)
    except Exception as exc:  # provider crashed: report it, never pretend success
        detail = f"{type(exc).__name__}: {str(exc)[:300]}"
        update_project(project_id, status="transcription_blocked", blocked_reason="provider_error",
                       blocked_detail=detail)
        _record_blocked(project_id, "provider_error", detail)
