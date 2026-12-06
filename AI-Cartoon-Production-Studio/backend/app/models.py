from pydantic import BaseModel, Field
from typing import Literal, Optional

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=12000)
    project_id: Optional[str] = None

class ChatResponse(BaseModel):
    reply: str
    provider: Literal["claude", "local-fallback"]
    configured: bool

class ProjectSummary(BaseModel):
    project_id: str
    title: str
    status: str
    audio_filename: Optional[str] = None
    created_at: str

class ScriptRequest(BaseModel):
    feedback: Optional[str] = Field(default=None, max_length=4000)

class TranscriptEdit(BaseModel):
    id: str = Field(pattern=r"^SEG_\d{3,}$")
    text: str = Field(max_length=2000)

class TranscriptEditRequest(BaseModel):
    edits: list[TranscriptEdit] = Field(min_length=1, max_length=1000)
    note: Optional[str] = Field(default=None, max_length=500)
