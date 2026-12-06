import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()
BASE_DIR = Path(__file__).resolve().parents[1]
STORAGE_DIR = Path(os.getenv("STUDIO_STORAGE", str(BASE_DIR / "storage"))).resolve()
PROJECTS_DIR = STORAGE_DIR / "projects"
SKILLS_DIR = Path(os.getenv("STUDIO_SKILLS", str(BASE_DIR.parent / "skills"))).resolve()
TEMPLATES_DIR = Path(os.getenv("STUDIO_TEMPLATES", str(BASE_DIR.parent / "templates"))).resolve()
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "500"))
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")
PROJECTS_DIR.mkdir(parents=True, exist_ok=True)

# --- Transcription (audio-analyzer skill) ---
TRANSCRIPTION_PROVIDER = os.getenv("TRANSCRIPTION_PROVIDER", "faster-whisper")  # faster-whisper | openai
TRANSCRIPTION_LANGUAGE = os.getenv("TRANSCRIPTION_LANGUAGE", "en")  # "auto" = detect
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "small")  # tiny | base | small | medium | large-v3
WHISPER_DEVICE = os.getenv("WHISPER_DEVICE", "auto")  # auto | cpu | cuda
WHISPER_COMPUTE_TYPE = os.getenv("WHISPER_COMPUTE_TYPE", "auto")  # auto | int8 | float16 ...
WHISPER_WORD_TIMESTAMPS = os.getenv("WHISPER_WORD_TIMESTAMPS", "true").lower() == "true"
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_TRANSCRIBE_MODEL = os.getenv("OPENAI_TRANSCRIBE_MODEL", "whisper-1")
CONFIDENCE_REVIEW_THRESHOLD = float(os.getenv("CONFIDENCE_REVIEW_THRESHOLD", "0.6"))  # segment level
WORD_CONFIDENCE_THRESHOLD = float(os.getenv("WORD_CONFIDENCE_THRESHOLD", "0.5"))
PAUSE_MIN_SECONDS = float(os.getenv("PAUSE_MIN_SECONDS", "0.7"))

# --- Script direction (script-director skill) ---
SCRIPT_MAX_WORDS = int(os.getenv("SCRIPT_MAX_WORDS", "15000"))  # single-pass limit
SCRIPT_MAX_OUTPUT_TOKENS = int(os.getenv("SCRIPT_MAX_OUTPUT_TOKENS", "16000"))
SCENE_MAX_SECONDS = float(os.getenv("SCENE_MAX_SECONDS", "30"))
CHARACTER_MAX_OUTPUT_TOKENS = int(os.getenv("CHARACTER_MAX_OUTPUT_TOKENS", "8000"))

STORYBOARD_MAX_OUTPUT_TOKENS = int(os.getenv("STORYBOARD_MAX_OUTPUT_TOKENS", "16000"))  # per chapter
