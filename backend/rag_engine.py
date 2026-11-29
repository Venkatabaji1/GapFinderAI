import hashlib
import json
import math
import os
import re
from typing import List, Dict, Any, Optional

import chromadb
from chromadb.config import Settings
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings, Space
from chromadb.utils.embedding_functions import register_embedding_function
from dotenv import load_dotenv

from backend.database import BASE_DIR, CHROMA_DIR

load_dotenv(BASE_DIR / ".env")

_RUNTIME_API_KEY: Optional[str] = None


def set_runtime_gemini_key(api_key: str) -> None:
    global _RUNTIME_API_KEY
    _RUNTIME_API_KEY = api_key.strip() or None


def get_active_gemini_key() -> Optional[str]:
    if _RUNTIME_API_KEY:
        return _RUNTIME_API_KEY
    env_key = os.getenv("GEMINI_API_KEY", "").strip()
    return env_key or None


def get_gemini_model() -> str:
    return os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"


STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "in", "to", "for", "with", "on", "at",
    "by", "from", "is", "are", "was", "were", "be", "been", "being", "that",
    "this", "these", "those", "it", "its", "as", "into", "about", "what",
    "which", "who", "whom", "how", "why", "when", "where", "can", "could",
    "should", "would", "do", "does", "did", "have", "has", "had", "not",
}


def tokenize(text: str) -> List[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [w for w in words if len(w) > 1 and w not in STOPWORDS]


@register_embedding_function
class LocalSemanticHashEmbeddingFunction(EmbeddingFunction[Documents]):
    """
    Lightweight deterministic embedding function (unigrams + bigrams + char 3-grams)
    so ChromaDB vector indexing & similarity search work cleanly both offline and online
    without external model downloads.
    """

    def __init__(self, dim: int = 384):
        self.dim = dim

    def __call__(self, input: Documents) -> Embeddings:
        vectors: Embeddings = []
        for doc in input:
            vec = [0.0] * self.dim
            tokens = tokenize(doc)
            features: List[tuple[str, float]] = []
            for tok in tokens:
                features.append((f"w:{tok}", 2.0))
                if len(tok) >= 4:
                    features.append((f"s:{tok[:4]}", 1.0))
                for i in range(len(tok) - 2):
                    features.append((f"c:{tok[i:i+3]}", 0.5))
            for i in range(len(tokens) - 1):
                features.append((f"b:{tokens[i]}_{tokens[i+1]}", 1.8))

            if not features:
                features = [("empty", 1.0)]

            for feat, weight in features:
                digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
                idx = int.from_bytes(digest[:4], "little") % self.dim
                sign = 1.0 if (digest[4] & 1) == 0 else -1.0
                vec[idx] += sign * weight

            norm = math.sqrt(sum(x * x for x in vec)) or 1.0
            vectors.append([x / norm for x in vec])
        return vectors

    @staticmethod
    def name() -> str:
        return "local_semantic_hash_v1"

    def default_space(self) -> Space:
        return "cosine"

    def get_config(self) -> Dict[str, Any]:
        return {"dim": self.dim}

    @staticmethod
    def build_from_config(config: Dict[str, Any]) -> "LocalSemanticHashEmbeddingFunction":
        return LocalSemanticHashEmbeddingFunction(dim=int(config.get("dim", 384)))


_chroma_client = chromadb.PersistentClient(
    path=str(CHROMA_DIR),
    settings=Settings(anonymized_telemetry=False),
)
_embedding_fn = LocalSemanticHashEmbeddingFunction(dim=384)
_collection = _chroma_client.get_or_create_collection(
    name="gapfinder_materials",
    embedding_function=_embedding_fn,
    metadata={"hnsw:space": "cosine"},
)


def index_chunks(chunks: List[Dict[str, Any]]) -> int:
    if not chunks:
        return 0
    _collection.upsert(
        ids=[c["id"] for c in chunks],
        documents=[c["text"] for c in chunks],
        metadatas=[c["metadata"] for c in chunks],
    )
    return len(chunks)


def chroma_count() -> int:
    try:
        return int(_collection.count())
    except Exception:
        return 0


def delete_document_chunks(user_id: int, document_id: int) -> None:
    try:
        _collection.delete(
            where={
                "$and": [
                    {"user_id": int(user_id)},
                    {"document_id": int(document_id)},
                ]
            }
        )
    except Exception:
        pass


def get_chunks_by_type(user_id: int, doc_type: str, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    """Retrieve stored chunks of a specific doc_type for a given user, ordered by document and page."""
    kwargs: Dict[str, Any] = {
        "where": {
            "$and": [
                {"user_id": int(user_id)},
                {"doc_type": doc_type},
            ]
        },
        "include": ["documents", "metadatas"],
    }
    if limit is not None:
        kwargs["limit"] = limit

    res = _collection.get(**kwargs)
    docs = res.get("documents") or []
    metas = res.get("metadatas") or []
    ids = res.get("ids") or []
    blocks: List[Dict[str, Any]] = []
    for cid, doc, meta in zip(ids, docs, metas):
        blocks.append(_format_block(cid, doc, meta, score=1.0))

    # Sort deterministically by document_id, page, and chunk index so multi-page context stays in reading order
    def _sort_key(b: Dict[str, Any]) -> tuple:
        cid = b["chunk_id"]
        cnum = int(cid.rsplit("_c", 1)[-1]) if "_c" in cid else 0
        return (b.get("filename", ""), int(b.get("page", 1)), cnum)

    blocks.sort(key=_sort_key)
    return blocks


def compute_vector_similarities(query_text: str, candidate_texts: List[str]) -> List[float]:
    """Compute cosine similarities using the exact same embedding space as ChromaDB."""
    if not candidate_texts:
        return []
    vecs = _embedding_fn([query_text] + candidate_texts)
    q_vec = vecs[0]
    sims: List[float] = []
    for c_vec in vecs[1:]:
        dot = sum(a * b for a, b in zip(q_vec, c_vec))
        sims.append(max(0.0, float(dot)))
    return sims


def _format_block(chunk_id: str, content: str, meta: Dict[str, Any], score: float) -> Dict[str, Any]:
    filename = meta.get("filename", "Unknown")
    page = meta.get("page", 1)
    section = meta.get("section_heading", "General")
    citation = f"{filename}, Page {page}"
    if section and section != "General":
        citation += f" ({section})"
    return {
        "chunk_id": chunk_id,
        "content": content,
        "filename": filename,
        "doc_type": meta.get("doc_type", "notes"),
        "page": page,
        "section_heading": section,
        "citation": citation,
        "score": round(float(score), 4),
    }


# ==============================================================================
# STAGE A: DETERMINISTIC RETRIEVAL ONLY (No LLM generation happens here)
# ==============================================================================
def retrieve_context(
    user_id: int,
    query: str,
    doc_type: Optional[str] = "notes",
    top_k: int = 4,
) -> List[Dict[str, Any]]:
    """
    Stage A of the RAG pipeline.
    Strictly searches ChromaDB filtered by user_id (and optional doc_type),
    returns only verified excerpts and exact citation metadata.
    """
    where_clause: Dict[str, Any]
    if doc_type:
        where_clause = {
            "$and": [
                {"user_id": int(user_id)},
                {"doc_type": doc_type},
            ]
        }
    else:
        where_clause = {"user_id": int(user_id)}

    # Check how many records exist for this filter to avoid ChromaDB n_results > count issues
    existing = _collection.get(where=where_clause, include=[])
    total_matching = len(existing.get("ids") or [])
    if total_matching == 0:
        return []

    candidate_k = min(max(top_k * 3, 8), total_matching)
    res = _collection.query(
        query_texts=[query],
        n_results=candidate_k,
        where=where_clause,
        include=["documents", "metadatas", "distances"],
    )

    ids = (res.get("ids") or [[]])[0]
    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    dists = (res.get("distances") or [[]])[0]

    query_tokens = set(tokenize(query))
    scored_blocks: List[Dict[str, Any]] = []
    for cid, doc, meta, dist in zip(ids, docs, metas, dists):
        cosine_sim = max(0.0, 1.0 - float(dist))
        doc_tokens = set(tokenize(doc))
        section_tokens = set(tokenize(meta.get("section_heading", "")))
        overlap = 0.0
        if query_tokens:
            overlap = len(query_tokens & (doc_tokens | section_tokens)) / len(query_tokens)
        combined_score = 0.65 * cosine_sim + 0.35 * overlap
        scored_blocks.append(_format_block(cid, doc, meta, combined_score))

    scored_blocks.sort(key=lambda b: b["score"], reverse=True)
    return scored_blocks[:top_k]


# ==============================================================================
# STAGE B: CONSTRAINED GENERATION (Receives ONLY Stage A retrieved blocks)
# ==============================================================================
def call_gemini_json(prompt: str) -> Optional[Any]:
    """Call Gemini API expecting JSON output. Returns None if no key or on error."""
    api_key = get_active_gemini_key()
    if not api_key:
        return None
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=get_gemini_model(),
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.2,
            ),
        )
        raw = (response.text or "").strip()
        if not raw:
            return None
        return json.loads(raw)
    except Exception:
        return None


def call_gemini_text(prompt: str) -> Optional[str]:
    """Call Gemini API expecting grounded text output. Returns None if no key or on error."""
    api_key = get_active_gemini_key()
    if not api_key:
        return None
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=get_gemini_model(),
            contents=prompt,
            config=types.GenerateContentConfig(temperature=0.2),
        )
        return (response.text or "").strip() or None
    except Exception:
        return None


def build_context_prompt_block(retrieved_blocks: List[Dict[str, Any]]) -> str:
    return "\n\n".join(
        [f"[Citation: {b['citation']}]\n{b['content']}" for b in retrieved_blocks]
    )
