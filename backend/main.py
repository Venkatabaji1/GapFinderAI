import hmac
import hashlib
import json
import os
import time
from pathlib import Path
from typing import Optional

import bcrypt
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from backend.database import (
    BASE_DIR,
    UPLOADS_DIR,
    User,
    Document,
    DocumentChunk,
    Topic,
    QuizAttempt,
    RevisionPlan,
    SessionLocal,
    get_db,
    init_db,
)
from backend.models import (
    LoginRequest,
    RegisterRequest,
    AuthResponse,
    UserOut,
    QuizGenerateRequest,
    QuizSubmitRequest,
    RevisionPlanRequest,
    TopicChatRequest,
)
from backend.ingestion import extract_chunks_with_metadata
from backend.rag_engine import (
    index_chunks,
    chroma_count,
    delete_document_chunks,
    retrieve_context,
    get_active_gemini_key,
)
from backend.diagnostic import (
    build_topic_map,
    generate_diagnostic_quiz,
    evaluate_quiz_submission,
    compute_gap_report,
    build_revision_plan,
    explain_topic_grounded,
)
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


APP_SECRET = os.getenv("APP_SECRET", "gapfinder-local-dev-secret-2026").encode("utf-8")

app = FastAPI(title="GapFinder AI", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup():
    init_db()
    # Rehydrate ChromaDB from SQL backup if container restarted on ephemeral storage
    if chroma_count() == 0:
        db = SessionLocal()
        try:
            rows = db.query(DocumentChunk).all()
            if rows:
                index_chunks(
                    [
                        {
                            "id": r.chunk_id,
                            "text": r.text,
                            "metadata": {
                                "user_id": r.user_id,
                                "document_id": r.document_id,
                                "doc_type": r.doc_type,
                                "filename": r.filename,
                                "page": r.page,
                                "section_heading": r.section_heading,
                            },
                        }
                        for r in rows
                    ]
                )
        finally:
            db.close()


def _create_token(user_id: int, email: str) -> str:
    payload = f"{user_id}:{email}:{int(time.time())}"
    sig = hmac.new(APP_SECRET, payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}:{sig}"


def _verify_token(token: str) -> Optional[int]:
    try:
        parts = token.split(":")
        if len(parts) != 4:
            return None
        uid_str, email, ts_str, sig = parts
        payload = f"{uid_str}:{email}:{ts_str}"
        expected = hmac.new(APP_SECRET, payload.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        return int(uid_str)
    except Exception:
        return None


def get_current_user(
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Authentication required")
    token = authorization.split(" ", 1)[1].strip()
    user_id = _verify_token(token)
    if not user_id:
        raise HTTPException(status_code=401, detail="Invalid or expired session token")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user


# ------------------------------------------------------------------------------
# AUTH & SYSTEM STATUS
# ------------------------------------------------------------------------------
@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "ai_mode": "gemini" if get_active_gemini_key() else "offline_grounded",
    }


@app.post("/api/auth/login", response_model=AuthResponse)
def login(req: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == req.email.strip().lower()).first()
    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    token = _create_token(user.id, user.email)
    return AuthResponse(
        token=token,
        user=UserOut(id=user.id, email=user.email, name=user.name),
    )


@app.post("/api/auth/register", response_model=AuthResponse)
def register(req: RegisterRequest, db: Session = Depends(get_db)):
    email = req.email.strip().lower()
    if not email or "@" not in email:
        raise HTTPException(status_code=400, detail="Valid email is required")
    if len(req.password) < 4:
        raise HTTPException(status_code=400, detail="Password must be at least 4 characters")
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Account with this email already exists")

    user = User(
        email=email,
        name=req.name.strip() or email.split("@")[0],
        password_hash=hash_password(req.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = _create_token(user.id, user.email)
    return AuthResponse(
        token=token,
        user=UserOut(id=user.id, email=user.email, name=user.name),
    )


@app.get("/api/auth/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return UserOut(id=user.id, email=user.email, name=user.name)


# ------------------------------------------------------------------------------
# DOCUMENT UPLOAD, TOPIC MAP & PAST-PAPER LINKING
# ------------------------------------------------------------------------------
@app.get("/api/materials")
def list_materials(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    docs = (
        db.query(Document)
        .filter(Document.user_id == user.id)
        .order_by(Document.uploaded_at.desc())
        .all()
    )
    return {
        "documents": [
            {
                "id": d.id,
                "filename": d.filename,
                "doc_type": d.doc_type,
                "page_count": d.page_count,
                "chunk_count": d.chunk_count,
                "uploaded_at": d.uploaded_at.isoformat() if d.uploaded_at else "",
            }
            for d in docs
        ]
    }


@app.post("/api/materials/upload")
async def upload_material(
    doc_type: str = Form(...),
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if doc_type not in {"syllabus", "notes", "past_paper"}:
        raise HTTPException(status_code=400, detail="doc_type must be syllabus, notes, or past_paper")

    filename = Path(file.filename or "document.txt").name
    ext = Path(filename).suffix.lower()
    if ext not in {".pdf", ".txt", ".md"}:
        raise HTTPException(status_code=400, detail="Only .pdf, .txt, and .md files are supported")

    user_dir = UPLOADS_DIR / f"user_{user.id}"
    user_dir.mkdir(parents=True, exist_ok=True)
    dest_path = user_dir / filename
    raw_bytes = await file.read()
    dest_path.write_bytes(raw_bytes)

    doc = Document(
        user_id=user.id,
        filename=filename,
        doc_type=doc_type,
        file_path=str(dest_path),
        page_count=1,
        chunk_count=0,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    page_count, chunks = extract_chunks_with_metadata(
        file_path=dest_path,
        filename=filename,
        doc_type=doc_type,
        user_id=user.id,
        document_id=doc.id,
    )
    if not chunks:
        db.delete(doc)
        db.commit()
        raise HTTPException(status_code=400, detail="No readable text could be extracted from this file")

    index_chunks(chunks)
    for c in chunks:
        meta = c["metadata"]
        db.add(
            DocumentChunk(
                chunk_id=c["id"],
                user_id=user.id,
                document_id=doc.id,
                doc_type=meta["doc_type"],
                filename=meta["filename"],
                page=meta["page"],
                section_heading=meta["section_heading"],
                text=c["text"],
            )
        )
    doc.page_count = page_count
    doc.chunk_count = len(chunks)
    db.commit()
    db.refresh(doc)

    # Dynamically refresh topic map & past-paper weightages whenever materials change
    build_topic_map(db, user.id)

    return {
        "document": {
            "id": doc.id,
            "filename": doc.filename,
            "doc_type": doc.doc_type,
            "page_count": doc.page_count,
            "chunk_count": doc.chunk_count,
            "uploaded_at": doc.uploaded_at.isoformat() if doc.uploaded_at else "",
        }
    }


@app.delete("/api/materials/{doc_id}")
def delete_material(doc_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == doc_id, Document.user_id == user.id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    delete_document_chunks(user.id, doc.id)
    try:
        Path(doc.file_path).unlink(missing_ok=True)
    except Exception:
        pass
    db.delete(doc)
    db.commit()
    build_topic_map(db, user.id)
    return {"deleted": doc_id}


@app.post("/api/topics/build")
def rebuild_topic_map(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    topics, mode = build_topic_map(db, user.id)
    if mode == "no_materials":
        raise HTTPException(status_code=400, detail="Upload at least a syllabus or study notes file first")
    return {
        "generation_mode": mode,
        "topics": [
            {
                "id": t.id,
                "name": t.name,
                "description": t.description,
                "subtopics": json.loads(t.subtopics_json or "[]"),
                "past_paper_frequency": t.past_paper_frequency,
                "matched_questions": json.loads(t.matched_questions_json or "[]"),
            }
            for t in topics
        ],
    }


@app.get("/api/topics")
def get_topics(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    topics = (
        db.query(Topic)
        .filter(Topic.user_id == user.id)
        .order_by(Topic.past_paper_frequency.desc(), Topic.id.asc())
        .all()
    )
    return {
        "topics": [
            {
                "id": t.id,
                "name": t.name,
                "description": t.description,
                "subtopics": json.loads(t.subtopics_json or "[]"),
                "past_paper_frequency": t.past_paper_frequency,
                "matched_questions": json.loads(t.matched_questions_json or "[]"),
            }
            for t in topics
        ]
    }


# ------------------------------------------------------------------------------
# DIAGNOSTIC QUIZ & EVALUATION
# ------------------------------------------------------------------------------
@app.post("/api/quiz/generate")
def create_quiz(
    req: QuizGenerateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        attempt, mode = generate_diagnostic_quiz(
            db,
            user_id=user.id,
            topic_ids=req.topic_ids,
            questions_per_topic=req.questions_per_topic,
            include_short_answer=req.include_short_answer,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    questions = json.loads(attempt.questions_json or "[]")
    # Strip answers before sending active quiz to client (keep citations!)
    public_questions = [
        {
            "id": q["id"],
            "topic_id": q["topic_id"],
            "topic_name": q["topic_name"],
            "question_type": q["question_type"],
            "question": q["question"],
            "options": q.get("options", []),
            "citation": q["citation"],
        }
        for q in questions
    ]
    return {
        "attempt_id": attempt.id,
        "title": attempt.title,
        "generation_mode": mode,
        "questions": public_questions,
    }


@app.post("/api/quiz/{attempt_id}/submit")
def submit_quiz(
    attempt_id: int,
    req: QuizSubmitRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    attempt = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.id == attempt_id, QuizAttempt.user_id == user.id)
        .first()
    )
    if not attempt:
        raise HTTPException(status_code=404, detail="Quiz attempt not found")

    updated = evaluate_quiz_submission(
        db,
        user_id=user.id,
        attempt=attempt,
        submitted_answers=[a.model_dump() for a in req.answers],
    )
    return {
        "attempt_id": updated.id,
        "title": updated.title,
        "score_pct": updated.score_pct,
        "correct_count": updated.correct_count,
        "total_count": updated.total_count,
        "topic_breakdown": json.loads(updated.topic_breakdown_json or "{}"),
        "results": json.loads(updated.answers_json or "[]"),
    }


@app.get("/api/quiz/attempts")
def list_quiz_attempts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    attempts = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.user_id == user.id, QuizAttempt.status == "completed")
        .order_by(QuizAttempt.completed_at.asc(), QuizAttempt.id.asc())
        .all()
    )
    return {
        "attempts": [
            {
                "id": a.id,
                "title": a.title,
                "score_pct": a.score_pct,
                "correct_count": a.correct_count,
                "total_count": a.total_count,
                "topic_breakdown": json.loads(a.topic_breakdown_json or "{}"),
                "results": json.loads(a.answers_json or "[]"),
                "completed_at": a.completed_at.isoformat() if a.completed_at else "",
            }
            for a in attempts
        ]
    }


# ------------------------------------------------------------------------------
# GAP REPORT (CORE OUTPUT) & ADAPTIVE REVISION PLAN
# ------------------------------------------------------------------------------
@app.get("/api/gap-report")
def get_gap_report(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return compute_gap_report(db, user.id)


@app.get("/api/revision-plan")
def get_revision_plan(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    existing = (
        db.query(RevisionPlan)
        .filter(RevisionPlan.user_id == user.id)
        .order_by(RevisionPlan.updated_at.desc())
        .first()
    )
    days = existing.days_available if existing else 5
    hours = existing.hours_per_day if existing else 2.0
    return build_revision_plan(db, user.id, days_available=days, hours_per_day=hours)


@app.post("/api/revision-plan")
def generate_revision_plan(
    req: RevisionPlanRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return build_revision_plan(
        db,
        user_id=user.id,
        days_available=req.days_available,
        hours_per_day=req.hours_per_day,
    )


# ------------------------------------------------------------------------------
# GROUNDED "EXPLAIN THIS TOPIC" CHAT & RAG INSPECTOR
# ------------------------------------------------------------------------------
@app.post("/api/chat/explain")
def explain_topic(req: TopicChatRequest, user: User = Depends(get_current_user)):
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty")
    return explain_topic_grounded(user.id, req.question.strip(), req.topic_name)


@app.get("/api/rag/inspect")
def inspect_rag(query: str, user: User = Depends(get_current_user)):
    """Demonstrates Stage A Retrieval separately from Stage B Generation."""
    blocks = retrieve_context(user.id, query=query, doc_type=None, top_k=5)
    return {"stage": "Stage A: Retrieval Only (No LLM)", "query": query, "retrieved_blocks": blocks}


# Serve built frontend if present
FRONTEND_DIST = BASE_DIR / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        target = FRONTEND_DIST / full_path
        if target.is_file():
            return FileResponse(str(target))
        return FileResponse(str(FRONTEND_DIST / "index.html"))
