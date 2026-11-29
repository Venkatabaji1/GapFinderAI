#  GapFinder AI

**Find What the Student Doesn't Know**

An AI-powered diagnostic study assistant that acts like a "doctor for studying." Instead of waiting for the student to ask questions, it **tests them, diagnoses knowledge gaps, and prescribes a personalized revision plan** — all grounded in the student's own uploaded material.

---

## Problem

Students usually revise everything equally — re-reading chapters they already know while missing the parts they don't. Most study apps only answer questions the student asks, but **a student can't ask about a gap they don't know they have**.

GapFinder AI is **proactive**: it finds the gaps *for* them.

---

## Core Loop

```
Upload Materials → Build Topic Map → Diagnostic Quiz → Gap Report → Revision Plan → Re-test → Plan Updates
```

Each cycle sharpens the diagnosis. The plan adapts as the student improves.

---

## Features

| # | Feature | Description |
|---|---------|-------------|
| 1 | **Material Upload** | Upload syllabus, textbook chapters, notes, and past exam papers (PDF or text). |
| 2 | **Topic Map** | Automatically extracts topics/subtopics from the syllabus and links past-paper questions to each topic with exam frequency. |
| 3 | **Diagnostic Quiz** | Generates MCQ + short-answer questions **grounded in uploaded material** with source citations (e.g., "Chapter 3, Page 5"). |
| 4 | **Answer Evaluation** | Explains why each answer is right or wrong, with references to the source material. |
| 5 | **Gap Report** | Classifies every topic as 🔴 Weak / 🟡 Medium / 🟢 Strong with data-backed reasons and accuracy percentages. |
| 6 | **Revision Plan** | Prioritized, time-bound study schedule that adapts to available time and updates after each re-test. |
| 7 | **Explain This Topic** | Chat assistant that explains topics using **only** the uploaded material — not outside knowledge. |
| 8 | **Progress Dashboard** | Tracks improvement across quiz attempts per topic over time. |
| 9 | **User Authentication** | Register and log in. All data, quizzes, and progress persist per student. |

---

## 🧠 AI Architecture — RAG (Retrieval-Augmented Generation)

The app keeps **retrieval** and **generation** as two clearly separated stages:

```
┌─────────────────────────────────────────────────────┐
│  STAGE A: RETRIEVAL                                 │
│                                                     │
│  Input:  topic name or question                     │
│  Action: Vector similarity search over the          │
│          student's uploaded material chunks          │
│  Output: Top-k relevant chunks with citations       │
│  Engine: ChromaDB (offline semantic-hash embeddings)│
└──────────────────────┬──────────────────────────────┘
                       │ retrieved chunks + citations
                       ▼
┌─────────────────────────────────────────────────────┐
│  STAGE B: GENERATION                                │
│                                                     │
│  Input:  retrieved chunks + task prompt              │
│  Action: Generate grounded quiz / evaluate answers / │
│          explain topics using ONLY the retrieved      │
│          content                                     │
│  Output: Questions, evaluations, or explanations     │
│          with source citations                       │
│  Engine: Gemini API (or offline extractive fallback) │
└─────────────────────────────────────────────────────┘
```

**Why this matters:** Every generated question, evaluation, and explanation includes a **citation** proving it came from the student's material — not hallucinated from the model's training data.

### RAG Inspector

The app includes a live **RAG Inspector** (`/api/rag/inspect`) that lets you observe Stage A retrieval independently from Stage B generation, demonstrating the clear separation.

---

## 🏗️ Tech Stack

| Layer | Technology |
|-------|-----------|
| **Backend** | Python · FastAPI |
| **Frontend** | React 19 · Tailwind CSS v4 · Vite · Lucide Icons |
| **Database** | SQLite (local) / PostgreSQL (cloud via `DATABASE_URL`) — stores users, documents, chunks, topics, quiz attempts, and revision plans |
| **Vector Store** | ChromaDB with custom offline `LocalSemanticHashEmbeddingFunction` (auto-rehydrated from SQL on startup) |
| **AI Model** | Google Gemini API (configurable via `.env`) |
| **Auth** | HMAC-SHA256 token-based authentication with bcrypt password hashing |

---

## 📁 Project Structure

```
GapFinderAi/
├── backend/
│   ├── main.py              # FastAPI app — all API endpoints
│   ├── database.py           # SQLAlchemy models & SQLite/PostgreSQL setup
│   ├── models.py             # Pydantic request/response schemas
│   ├── ingestion.py          # PDF/text extraction, chunking with citations
│   ├── rag_engine.py         # ChromaDB indexing, retrieval, Gemini API calls
│   └── diagnostic.py         # Topic mapping, quiz gen, evaluation, gap analysis, revision plan
├── frontend/
│   ├── src/
│   │   ├── App.jsx           # Main app shell with navigation
│   │   ├── api.js            # API fetch helper with Bearer token
│   │   ├── pages/
│   │   │   ├── Login.jsx     # Authentication (sign in / register)
│   │   │   ├── Upload.jsx    # Material upload & topic map display
│   │   │   ├── Quiz.jsx      # Diagnostic quiz with citations
│   │   │   ├── GapReport.jsx # Gap diagnosis with RAG inspector
│   │   │   ├── RevisionPlan.jsx  # Adaptive revision schedule
│   │   │   └── Dashboard.jsx # Progress tracking across attempts
│   │   └── components/
│   │       └── TopicChat.jsx # Grounded "Explain This Topic" chat
│   ├── index.html
│   ├── vite.config.js
│   └── package.json
├── storage/                  # Auto-created at runtime
│   ├── study_app.db          # SQLite database
│   ├── chroma_db/            # ChromaDB vector store
│   └── uploads/              # Uploaded PDF/text files
├── tests/
│   └── test_app.py           # Integration smoke tests
├── .env.example              # Environment variable template
├── .gitignore                # Git ignore rules
├── build.sh                  # Render build script
├── nixpacks.toml             # Railway build config
├── Procfile                  # Production web process command
├── requirements.txt          # Python dependencies
└── README.md
```

---

## 🚀 Getting Started

### Prerequisites

- **Python 3.10+**
- **Node.js 18+** and **npm**
- **Google Gemini API Key** (optional — the app falls back to offline extractive mode without it)

### 1. Clone the repository

```bash
git clone <repo-url>
cd GapFinderAi
```

### 2. Set up the backend

```bash
pip install -r requirements.txt
```

### 3. Configure environment variables

```bash
cp .env.example .env
```

Edit `.env` and add your Gemini API key:

```env
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash
DATABASE_URL=sqlite:///./storage/study_app.db
```

> **Note:** Without a `GEMINI_API_KEY`, the app runs in **Offline Grounded Fallback** mode — it still works using extractive methods but without LLM-generated questions and evaluations.

### 4. Build the frontend

```bash
npm install --prefix frontend
npm --prefix frontend run build
```

### 5. Start the server

```bash
cd GapFinderAi
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

Open **http://127.0.0.1:8000** in your browser.

---

## ☁️ Deploying to Render

1. Create a **PostgreSQL** instance on Render and copy its **Internal Database URL**.
2. Create a **Web Service** connected to your GitHub repo:
   - **Build Command:** `bash build.sh`
   - **Start Command:** `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
   - **Environment Variables:** `DATABASE_URL`, `GEMINI_API_KEY`, `APP_SECRET`
3. On startup, the backend automatically initializes tables and rehydrates ChromaDB from the `document_chunks` SQL table if the container restarted.

---

## 📖 Usage Walkthrough

1. **Register** — Create an account on the login page.
2. **Upload Materials** — Upload your syllabus (PDF/text), textbook notes, and past exam papers.
3. **View Topic Map** — The app automatically extracts topics and links past-paper questions to them.
4. **Take Diagnostic Quiz** — Select topics, choose questions per topic (1–5), and answer MCQ + short-answer questions.
5. **Review Results** — See which answers were right/wrong with explanations and source citations.
6. **Check Gap Report** — View your topic-level diagnosis (Weak / Medium / Strong) with accuracy percentages and data-backed reasons.
7. **Generate Revision Plan** — Set your available days and hours per day to get a prioritized study schedule.
8. **Re-test & Improve** — Take another quiz — the gap report and revision plan update automatically.
9. **Track Progress** — Monitor improvement across attempts on the Progress Dashboard.

---

## 🔬 Gap Classification & Priority Scoring

Each topic is classified based on quiz accuracy:

| Accuracy | Status | Badge |
|----------|--------|-------|
| < 50% | Weak | 🔴 |
| 50% – 80% | Medium | 🟡 |
| ≥ 80% | Strong | 🟢 |

The revision plan is ordered by **priority score**:

$$\text{priority\_score} = (1 - \text{accuracy}) \times (1 + \text{exam\_frequency} \times 0.25)$$

Higher score = higher urgency. This combines the **knowledge deficit** (how much the student got wrong) with **exam importance** (how often the topic appears in past papers).

---

## 🧪 Running Tests

```bash
cd GapFinderAi
python -u tests/test_app.py
```

The test suite covers: health check, user registration/login, file upload, topic map building, quiz generation/submission, gap report, revision plan, grounded chat, and grounded refusal (refusing to answer from outside knowledge).

---

## 🛣️ Future Scope

- Class-level analytics for teachers
- Parent progress views
- Multi-subject support
- Spaced-repetition reminders
- LMS integration

---

## 📝 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/health` | Health check & AI mode status |
| `POST` | `/api/auth/register` | Register a new student |
| `POST` | `/api/auth/login` | Log in |
| `GET` | `/api/auth/me` | Get current user info |
| `GET` | `/api/materials` | List uploaded documents |
| `POST` | `/api/materials/upload` | Upload a document (PDF/text) |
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

---

#   G a p F i n d e r A I  
 