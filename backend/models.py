from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str
    password: str


class RegisterRequest(BaseModel):
    name: str
    email: str
    password: str


class UserOut(BaseModel):
    id: int
    email: str
    name: str


class AuthResponse(BaseModel):
    token: str
    user: UserOut


class DocumentOut(BaseModel):
    id: int
    filename: str
    doc_type: str
    page_count: int
    chunk_count: int
    uploaded_at: str


class TopicOut(BaseModel):
    id: int
    name: str
    description: str
    subtopics: List[str]
    past_paper_frequency: int
    matched_questions: List[Dict[str, Any]] = []


class QuizGenerateRequest(BaseModel):
    topic_ids: Optional[List[int]] = None
    questions_per_topic: int = Field(default=2, ge=1, le=5)
    include_short_answer: bool = True


class QuizAnswerItem(BaseModel):
    question_id: str
    answer: str


class QuizSubmitRequest(BaseModel):
    answers: List[QuizAnswerItem]


class RevisionPlanRequest(BaseModel):
    days_available: int = Field(default=5, ge=1, le=30)
    hours_per_day: float = Field(default=2.0, ge=0.5, le=12.0)


class TopicChatRequest(BaseModel):
    question: str
    topic_name: Optional[str] = None


class ApiKeyRequest(BaseModel):
    gemini_api_key: str = ""
