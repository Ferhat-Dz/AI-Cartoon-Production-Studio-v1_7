import json, os, threading, uuid
from datetime import datetime, timezone
from pathlib import Path
from .config import PROJECTS_DIR, TEMPLATES_DIR

_lock = threading.RLock()

def _write_json(path: Path, data) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)

def update_project(project_id: str, **fields):
    """Merge fields into project.json (the `approvals` dict is merged, not replaced)."""
    with _lock:
        data = get_project(project_id)
        if data is None:
            return None
        approvals = fields.pop("approvals", None)
        data.update(fields)
        if approvals:
            data.setdefault("approvals", {}).update(approvals)
        _write_json(PROJECTS_DIR / project_id / "project.json", data)
        return data

def update_manifest(project_id: str, mutate) -> None:
    """Load manifest.json (creating it if missing), apply mutate(manifest), save atomically."""
    with _lock:
        path = PROJECTS_DIR / project_id / "manifest.json"
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            manifest = _new_manifest(project_id, datetime.now(timezone.utc).isoformat())
        mutate(manifest)
        _write_json(path, manifest)

def _new_manifest(project_id: str, created_at: str) -> dict:
    template = TEMPLATES_DIR / "manifest-template.json"
    try:
        manifest = json.loads(template.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        manifest = {"manifest_version": "1.0", "source_assets": [], "generated_assets": [],
                    "approvals": [], "tool_provenance": [], "events": []}
    manifest.pop("entry_shapes", None)
    manifest["project_id"] = project_id
    manifest["created_at"] = created_at
    return manifest

def create_project(title: str, filename: str | None = None):
    project_id = "ep-" + uuid.uuid4().hex[:10]
    folder = PROJECTS_DIR / project_id
    (folder / "audio").mkdir(parents=True, exist_ok=True)
    (folder / "transcript").mkdir()
    (folder / "storyboard").mkdir()
    (folder / "characters").mkdir()
    (folder / "scenes").mkdir()
    data = {
        "project_id": project_id,
        "title": title,
        "status": "audio_uploaded" if filename else "draft",
        "audio_filename": filename,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "approvals": {
            "transcript": "pending",
            "script": "pending",
            "characters": "pending",
            "storyboard": "pending",
            "animation": "pending",
            "final": "pending"
        },
        "formats": ["16:9", "9:16"]
    }
    (folder / "project.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    (folder / "manifest.json").write_text(json.dumps(_new_manifest(project_id, data["created_at"]), indent=2), encoding="utf-8")
    return data

def list_projects():
    items = []
    for p in PROJECTS_DIR.glob("*/project.json"):
        try:
            items.append(json.loads(p.read_text(encoding="utf-8")))
        except Exception:
            continue
    return sorted(items, key=lambda x: x.get("created_at", ""), reverse=True)

def get_project(project_id: str):
    path = PROJECTS_DIR / project_id / "project.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))
