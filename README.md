# GapFinder AI

**Find What the Student Doesn't Know**

An AI-powered diagnostic study assistant that acts like a "doctor for studying." Instead of waiting for the student to ask questions, it **tests them, diagnoses knowledge gaps, and prescribes a personalized revision plan** — all grounded in the student's own uploaded material.

---

## Problem

Students usually revise everything equally — re-reading chapters they already know while missing the parts they don't. Most study apps only answer questions the student asks, but **a student can't ask about a gap they don't know they have**.

GapFinder AI is **proactive**: it finds the gaps *for* them.

---

## Core Loop

```text
Upload Materials -> Build Topic Map -> Diagnostic Quiz -> Gap Report -> Revision Plan -> Re-test -> Plan Updates
```

Each cycle sharpens the diagnosis. The plan adapts automatically as the student improves.

---

## Features

| # | Feature | Description |
|---|---------|-------------|
| 1 | **Material Upload** | Upload syllabus, textbook chapters, notes, and past exam papers (`.pdf`, `.txt`, `.md`). |
| 2 | **Topic Map** | Automatically extracts topics/subtopics from the syllabus and links past-paper questions to each topic with exam frequency. |
| 3 | **Diagnostic Quiz** | Generates MCQ + short-answer questions **grounded in uploaded material** with source citations (e.g., `Chapter 3, Page 5`). |
| 4 | **Answer Evaluation** | Explains why each answer is right or wrong, with references to the source material. |
| 5 | **Gap Report** | Classifies every topic as **Weak**, **Medium**, or **Strong** with data-backed reasons and accuracy percentages. |
| 6 | **Revision Plan** | Prioritized, time-bound study schedule that adapts to available time and updates after each re-test. |
| 7 | **Explain This Topic** | Chat assistant that explains topics using **only** the uploaded material — not outside knowledge. |
| 8 | **Progress Dashboard** | Tracks improvement across quiz attempts per topic over time. |
| 9 | **User Authentication** | Register and log in. All data, quizzes, and progress persist per student. |

---

## AI Architecture — RAG (Retrieval-Augmented Generation)

The app keeps **retrieval** and **generation** as two clearly separated stages:

1. **Stage A — Retrieval (ChromaDB):**
   - Takes a topic name or student question.
   - Runs vector similarity search over the student's uploaded material chunks using offline 384-dim semantic-hash embeddings (`LocalSemanticHashEmbeddingFunction`).
   - Returns only the top-k matching chunks with exact citation metadata (`filename`, `page`, `section_heading`).
2. **Stage B — Generation (LangChain + Gemini API / Offline Extractive Fallback):**
   - Receives **only** the retrieved Stage A chunks via LangChain LCEL chains (`ChatPromptTemplate` + `ChatGoogleGenerativeAI`).
   - Generates grounded quiz questions, evaluates answers, or answers *"Explain This Topic"* questions with inline source citations.
   - Refuses to answer from outside knowledge if the uploaded material does not cover the question.

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| **Backend** | Python, FastAPI |
| **Frontend** | React 19, Tailwind CSS v4, Vite, Lucide Icons |
| **Database** | SQLite (local) / PostgreSQL (cloud via `DATABASE_URL`) — stores users, documents, chunks, topics, quiz attempts, and revision plans |
| **Vector Store** | ChromaDB with custom offline `LocalSemanticHashEmbeddingFunction` (auto-rehydrated from SQL on startup) |
| **AI & Orchestration** | LangChain (`langchain-core`, `langchain-text-splitters`, `langchain-google-genai`) + Google Gemini API (configured via `.env`) with offline extractive fallback |
| **Auth** | HMAC-SHA256 token-based authentication with bcrypt password hashing |

---

## Project Structure

```text
GapFinderAi/
├── backend/
│   ├── main.py              # FastAPI app — all API endpoints
│   ├── database.py          # SQLAlchemy models & SQLite/PostgreSQL setup
│   ├── models.py            # Pydantic request/response schemas
│   ├── ingestion.py         # PDF/text extraction, LangChain chunking with citations
│   ├── rag_engine.py        # ChromaDB indexing, retrieval, LangChain + Gemini calls
│   └── diagnostic.py        # Topic mapping, quiz gen, evaluation, gap analysis, revision plan
├── frontend/
│   ├── src/
│   │   ├── App.jsx          # Main app shell with navigation
│   │   ├── api.js           # API fetch helper with Bearer token
│   │   ├── pages/
│   │   │   ├── Login.jsx    # Authentication (sign in / register)
│   │   │   ├── Upload.jsx   # Material upload & topic map display
│   │   │   ├── Quiz.jsx     # Diagnostic quiz with citations
│   │   │   ├── GapReport.jsx # Gap diagnosis
│   │   │   ├── RevisionPlan.jsx # Adaptive revision schedule
│   │   │   └── Dashboard.jsx # Progress tracking across attempts
│   │   └── components/
│   │       └── TopicChat.jsx # Grounded "Explain This Topic" chat
│   ├── index.html
│   ├── vite.config.js
│   └── package.json
├── tests/
│   └── test_app.py          # Integration smoke tests
├── .env.example             # Environment variable template
├── .gitignore               # Git ignore rules
├── build.sh                 # Render build script
├── nixpacks.toml            # Railway build config
├── Procfile                 # Production web process command
├── requirements.txt         # Python dependencies
└── README.md
```

---

## Getting Started (Local)

### Prerequisites

- **Python 3.10+**
- **Node.js 18+** and **npm**
- **Google Gemini API Key** *(optional — falls back to offline extractive mode without it)*

### 1. Install dependencies

```bash
pip install -r requirements.txt
npm install --prefix frontend
```

### 2. Configure environment variables

```bash
cp .env.example .env
```

Edit `.env` and add your Gemini API key:

```env
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash
DATABASE_URL=sqlite:///./storage/study_app.db
```

### 3. Build frontend and start the server

```bash
npm --prefix frontend run build
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

Open **http://127.0.0.1:8000** in your browser.

---

## Deploying to Render

1. Create a **PostgreSQL** database on Render and copy its **Internal Database URL**.
2. Create a **Web Service** connected to your GitHub repo:
   - **Build Command:** `pip install -r requirements.txt && npm install --prefix frontend && npm --prefix frontend run build`
   - **Start Command:** `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
   - **Environment Variables:** `DATABASE_URL`, `GEMINI_API_KEY`, `APP_SECRET`
3. On startup, the backend initializes SQL tables and automatically rehydrates ChromaDB from the `document_chunks` SQL table if the container restarted.

---

## Gap Classification & Priority Scoring

Each topic is classified based on quiz accuracy:

| Accuracy | Status |
|----------|--------|
| < 50% | Weak |
| 50% – 79% | Medium |
| >= 80% | Strong |

Revision plan priority score:

```text
priority_score = (1 - accuracy) * (1 + exam_frequency * 0.25)
```

Higher score = higher urgency, combining knowledge deficit with exam importance.

---

## Running Tests

```bash
python -u tests/test_app.py
```

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/health` | Health check & AI mode status |
| `POST` | `/api/auth/register` | Register a new student |
| `POST` | `/api/auth/login` | Log in |
| `GET` | `/api/auth/me` | Get current user info |
| `GET` | `/api/materials` | List uploaded documents |
| `POST` | `/api/materials/upload` | Upload a document (`.pdf`, `.txt`, `.md`) |
| `DELETE` | `/api/materials/{id}` | Delete a document |
| `GET` | `/api/topics` | Get extracted topics |
| `POST` | `/api/topics/build` | Rebuild topic map |
| `POST` | `/api/quiz/generate` | Generate a diagnostic quiz |
| `POST` | `/api/quiz/{id}/submit` | Submit quiz answers |
| `GET` | `/api/quiz/attempts` | List completed quiz attempts |
| `GET` | `/api/gap-report` | Get the gap diagnosis report |
| `GET` | `/api/revision-plan` | Get the current revision plan |
| `POST` | `/api/revision-plan` | Generate a new revision plan with time budget |
| `POST` | `/api/chat/explain` | Grounded "Explain This Topic" chat |
| `GET` | `/api/rag/inspect?query=...` | RAG Stage A retrieval inspector |
