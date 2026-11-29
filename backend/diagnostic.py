import json
import math
import random
import re
import uuid
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional, Tuple

from sqlalchemy.orm import Session

from backend.database import Topic, QuizAttempt, RevisionPlan, Document
from backend.rag_engine import (
    retrieve_context,
    get_chunks_by_type,
    compute_vector_similarities,
    call_gemini_json,
    call_gemini_text,
    build_context_prompt_block,
    tokenize,
    get_active_gemini_key,
)


def classify_topic_gap(correct: int, total: int, exam_frequency: int) -> Dict[str, Any]:
    """Classify a topic into Weak / Medium / Strong and calculate priority urgency."""
    if total == 0:
        # Unattempted topics are treated as Weak gaps until tested
        accuracy = 0.0
        status = "Weak"
        badge_color = "red"
    else:
        accuracy = correct / total
        if accuracy < 0.50:
            status = "Weak"
            badge_color = "red"
        elif accuracy < 0.80:
            status = "Medium"
            badge_color = "yellow"
        else:
            status = "Strong"
            badge_color = "green"

    weightage_factor = 1.0 + (exam_frequency * 0.25)
    priority_score = round((1.0 - accuracy) * weightage_factor, 2)

    return {
        "accuracy_pct": round(accuracy * 100, 1),
        "status": status,
        "badge_color": badge_color,
        "priority_score": priority_score,
    }


# ------------------------------------------------------------------------------
# 1. TOPIC MAP & PAST-PAPER WEIGHTAGE
# ------------------------------------------------------------------------------
def _extract_topics_offline(chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    combined = "\n".join(c["content"] for c in chunks)
    topics: List[Dict[str, Any]] = []
    current: Optional[Dict[str, Any]] = None

    topic_line_re = re.compile(
        r"^(?:#{1,3}\s+|(?:Unit|Module|Chapter|Topic|Section)\s*\d*[:.\-]?\s*|\d+[.)]\s+)(.+)$",
        re.IGNORECASE,
    )
    subtopic_line_re = re.compile(
        r"^(?:[-*•]\s+|\d+\.\d+[.)]?\s+|Subtopics?:\s*)(.+)$",
        re.IGNORECASE,
    )

    for raw_line in combined.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        # Check subtopic first if it starts with bullet or X.Y
        sub_m = subtopic_line_re.match(line)
        if sub_m and current is not None:
            sub_text = sub_m.group(1).strip()
            for part in re.split(r"[;,]", sub_text):
                clean = part.strip(" .:-")
                if clean and len(clean) > 2 and clean not in current["subtopics"]:
                    current["subtopics"].append(clean)
            continue

        top_m = topic_line_re.match(line)
        if top_m:
            title = top_m.group(1).strip(" :-")
            # Ignore generic doc headers
            if title.lower() in {"syllabus", "course syllabus", "table of contents", "overview"}:
                continue
            # Split inline colon description if present (e.g. "Thermodynamics: Laws of heat, entropy")
            desc = ""
            inline_subs: List[str] = []
            if ":" in title and len(title.split(":", 1)[0]) < 55:
                head, tail = title.split(":", 1)
                title = head.strip()
                desc = tail.strip()
                inline_subs = [s.strip() for s in re.split(r"[,;]", tail) if len(s.strip()) > 2]

            existing = next((t for t in topics if t["name"].lower() == title.lower()), None)
            if existing:
                current = existing
            else:
                current = {
                    "name": title[:100],
                    "description": desc or f"Syllabus topic covering {title[:80]}",
                    "subtopics": inline_subs[:6],
                }
                topics.append(current)
            continue

        # Fallback: treat "Subtopics:" or comma lists under current topic
        if current is not None and len(line) < 140 and ":" in line:
            k, v = line.split(":", 1)
            if any(word in k.lower() for word in ("subtopic", "covers", "includes", "topics", "concepts")):
                for s in re.split(r"[,;]", v):
                    clean = s.strip(" .")
                    if clean and clean not in current["subtopics"]:
                        current["subtopics"].append(clean)

    # Fallback if no clear headings were found
    if not topics:
        seen_headings = []
        for c in chunks:
            h = c.get("section_heading", "General")
            if h != "General" and h not in seen_headings:
                seen_headings.append(h)
                topics.append(
                    {
                        "name": h,
                        "description": c["content"][:140].replace("\n", " "),
                        "subtopics": [],
                    }
                )
    if not topics and chunks:
        topics.append(
            {
                "name": chunks[0]["filename"].rsplit(".", 1)[0],
                "description": chunks[0]["content"][:160].replace("\n", " "),
                "subtopics": [],
            }
        )
    return topics


def _extract_past_questions_offline(chunks: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    questions: List[Dict[str, str]] = []
    q_start_re = re.compile(r"^(?:Q\s*\d+|Question\s*\d+|\d+)[.):]\s+(.+)$", re.IGNORECASE)

    for chunk in chunks:
        citation = chunk["citation"]
        lines = chunk["content"].splitlines()
        buf = ""
        for raw in lines:
            line = raw.strip()
            if not line:
                if buf:
                    questions.append({"question": buf.strip(), "citation": citation})
                    buf = ""
                continue
            m = q_start_re.match(line)
            if m:
                if buf:
                    questions.append({"question": buf.strip(), "citation": citation})
                buf = m.group(1)
            elif buf:
                if line.lower().startswith(("a)", "b)", "c)", "d)", "(a)", "(b)", "marks:", "[")):
                    continue
                buf += " " + line
            elif line.endswith("?") and len(line) > 15:
                questions.append({"question": line, "citation": citation})
        if buf:
            questions.append({"question": buf.strip(), "citation": citation})

    # Deduplicate by normalized prefix
    deduped: List[Dict[str, str]] = []
    seen = set()
    for q in questions:
        key = q["question"][:60].lower()
        if key not in seen and len(q["question"]) > 12:
            seen.add(key)
            deduped.append(q)
    return deduped


def _match_question_to_topic(question_text: str, topics_data: List[Dict[str, Any]]) -> Optional[int]:
    if not topics_data or not question_text.strip():
        return None

    topic_texts = [
        f"{t['name']} {t.get('description', '')} {' '.join(t.get('subtopics', []))}"
        for t in topics_data
    ]
    vec_sims = compute_vector_similarities(question_text, topic_texts)
    q_tokens = set(tokenize(question_text))

    best_idx = None
    best_score = 0.0
    for idx, t in enumerate(topics_data):
        t_tokens = set(tokenize(topic_texts[idx]))
        lexical = (len(q_tokens & t_tokens) / math.sqrt(len(t_tokens))) if (q_tokens and t_tokens) else 0.0
        name_bonus = 1.5 if t["name"].lower() in question_text.lower() else 0.0
        sub_bonus = sum(0.8 for s in t.get("subtopics", []) if s.lower() in question_text.lower())
        vec_sim = vec_sims[idx] if idx < len(vec_sims) else 0.0
        score = 0.55 * vec_sim + 0.45 * min(lexical, 1.5) + name_bonus + sub_bonus
        if score > best_score:
            best_score = score
            best_idx = idx
    return best_idx if best_score > 0.18 else None


def build_topic_map(db: Session, user_id: int) -> Tuple[List[Topic], str]:
    """
    Extract hierarchical topics from uploaded Syllabus (or Notes fallback),
    link Past Paper questions to topics via vector + lexical similarity, and persist in SQLite.
    """
    syllabus_chunks = get_chunks_by_type(user_id, "syllabus")
    source_chunks = syllabus_chunks or get_chunks_by_type(user_id, "notes")
    if not source_chunks:
        db.query(Topic).filter(Topic.user_id == user_id).delete()
        db.commit()
        return [], "no_materials"

    generation_mode = "offline_grounded"
    topics_data: Optional[List[Dict[str, Any]]] = None

    if get_active_gemini_key():
        context_str = build_context_prompt_block(source_chunks)
        prompt = f"""
You are a curriculum analyzer. Extract ALL syllabus topics and subtopics STRICTLY from the uploaded text below.
Return a JSON object with key "topics" containing a list of objects, each having:
- "name": concise topic title (string)
- "description": 1-sentence summary from the text (string)
- "subtopics": list of subtopic strings found in the text

Uploaded Material:
{context_str}
"""
        parsed = call_gemini_json(prompt)
        if isinstance(parsed, dict) and isinstance(parsed.get("topics"), list) and parsed["topics"]:
            topics_data = [
                {
                    "name": str(t.get("name", "Topic")).strip()[:100],
                    "description": str(t.get("description", "")).strip(),
                    "subtopics": [str(s).strip() for s in (t.get("subtopics") or []) if str(s).strip()],
                }
                for t in parsed["topics"]
                if t.get("name")
            ]
            generation_mode = "gemini"

    if not topics_data:
        topics_data = _extract_topics_offline(source_chunks)

    # Link past-paper questions dynamically across all past-paper chunks
    past_chunks = get_chunks_by_type(user_id, "past_paper")
    past_questions: List[Dict[str, str]] = []
    if past_chunks:
        if get_active_gemini_key():
            pp_context = build_context_prompt_block(past_chunks)
            pp_prompt = f"""
Extract every individual exam question from the Past Paper excerpts below.
Return a JSON object with key "questions": list of objects with keys "question" (string) and "citation" (exact citation from brackets).

Past Paper Excerpts:
{pp_context}
"""
            pp_parsed = call_gemini_json(pp_prompt)
            if isinstance(pp_parsed, dict) and isinstance(pp_parsed.get("questions"), list):
                past_questions = [
                    {
                        "question": str(q.get("question", "")).strip(),
                        "citation": str(q.get("citation", "Past Paper")).strip(),
                    }
                    for q in pp_parsed["questions"]
                    if q.get("question")
                ]
        if not past_questions:
            past_questions = _extract_past_questions_offline(past_chunks)

    for t in topics_data:
        t["matched_questions"] = []

    for pq in past_questions:
        match_idx = _match_question_to_topic(pq["question"], topics_data)
        if match_idx is not None:
            topics_data[match_idx]["matched_questions"].append(pq)

    # Upsert topics by normalized name so existing Topic IDs and quiz history stay intact
    existing_rows = db.query(Topic).filter(Topic.user_id == user_id).all()
    existing_by_key = {row.name.strip().lower(): row for row in existing_rows}
    seen_keys = set()
    saved_topics: List[Topic] = []

    for t in topics_data:
        matched = t["matched_questions"]
        key = t["name"].strip().lower()
        seen_keys.add(key)
        row = existing_by_key.get(key)
        if row:
            row.name = t["name"]
            row.description = t.get("description", "")
            row.subtopics_json = json.dumps(t.get("subtopics", []))
            row.past_paper_frequency = len(matched)
            row.matched_questions_json = json.dumps(matched)
        else:
            row = Topic(
                user_id=user_id,
                name=t["name"],
                description=t.get("description", ""),
                subtopics_json=json.dumps(t.get("subtopics", [])),
                past_paper_frequency=len(matched),
                matched_questions_json=json.dumps(matched),
            )
            db.add(row)
        saved_topics.append(row)

    for key, old_row in existing_by_key.items():
        if key not in seen_keys:
            db.delete(old_row)

    db.commit()
    for row in saved_topics:
        db.refresh(row)

    return saved_topics, generation_mode


# ------------------------------------------------------------------------------
# 2. GROUNDED DIAGNOSTIC QUIZ GENERATION (Stage A Retrieval -> Stage B Gen)
# ------------------------------------------------------------------------------
def _extract_sentences(text: str) -> List[str]:
    raw = re.split(r"(?<=[.!?])\s+|\n+", text)
    sentences = []
    for s in raw:
        clean = " ".join(s.split()).strip()
        if 35 <= len(clean) <= 240 and not clean.endswith("?"):
            sentences.append(clean)
    return sentences


def _generate_topic_questions_offline(
    topic: Topic,
    retrieved_blocks: List[Dict[str, Any]],
    all_note_terms: List[str],
    count: int,
    include_short_answer: bool,
) -> List[Dict[str, Any]]:
    """
    Strictly grounded offline quiz builder.
    Constructs factual fill-in/concept MCQs and short-answer prompts directly from retrieved chunks.
    """
    subtopics = json.loads(topic.subtopics_json or "[]")
    candidate_items: List[Tuple[str, Dict[str, Any]]] = []
    for block in retrieved_blocks:
        for sent in _extract_sentences(block["content"]):
            candidate_items.append((sent, block))

    questions: List[Dict[str, Any]] = []
    used_sentences = set()

    # Build a pool of candidate key terms from retrieved blocks + user notes for distractors
    local_terms: List[str] = []
    for block in retrieved_blocks:
        for tok in re.findall(r"\b[A-Za-z][A-Za-z0-9\-]{3,}\b", block["content"]):
            if tok.lower() not in {"this", "that", "these", "those", "which", "where", "there", "with", "from", "into", "during", "about", "because", "called", "known"}:
                if tok not in local_terms:
                    local_terms.append(tok)

    rng = random.Random()

    # Prefer sentences with clear "is/are/produces/uses/converts/defines/occurs" patterns
    def _sentence_priority(item: Tuple[str, Dict[str, Any]]) -> int:
        s = item[0].lower()
        score = 0
        for kw in (" is ", " are ", " occurs ", " produces ", " converts ", " involves ", " requires ", " defines ", " means ", " consists "):
            if kw in s:
                score += 2
        if any(st.lower() in s for st in subtopics):
            score += 3
        return score

    candidate_items.sort(key=_sentence_priority, reverse=True)

    for sent, block in candidate_items:
        if len(questions) >= count:
            break
        if sent in used_sentences:
            continue

        # Decide whether last question should be short-answer
        make_short = include_short_answer and count >= 2 and len(questions) == count - 1
        words = re.findall(r"\b[A-Za-z][A-Za-z0-9\-]{3,}\b", sent)
        meaningful = [w for w in words if w.lower() not in set(tokenize(topic.name)) and w.lower() not in {"which", "where", "there", "these", "those", "their", "about", "other", "first", "second", "within", "between", "through", "process", "system"}]
        if not meaningful:
            continue

        # Pick a strong content term (prefer capitalized technical terms or longer words)
        meaningful.sort(key=lambda w: (1 if w[0].isupper() else 0, len(w)), reverse=True)
        target = meaningful[0]

        if make_short:
            prompt_q = (
                f"Based on your study material on {topic.name}, explain the key concept described here: "
                f"\"{re.sub(re.escape(target), '______', sent, count=1)}\""
            )
            questions.append(
                {
                    "id": str(uuid.uuid4())[:8],
                    "topic_id": topic.id,
                    "topic_name": topic.name,
                    "question_type": "short_answer",
                    "question": prompt_q,
                    "options": [],
                    "correct_answer": target,
                    "explanation": f"From {block['citation']}: {sent}",
                    "citation": block["citation"],
                    "source_excerpt": block["content"],
                }
            )
            used_sentences.add(sent)
            continue

        # Build MCQ
        blanked = re.sub(rf"\b{re.escape(target)}\b", "______", sent, count=1)
        if blanked == sent:
            continue

        distractor_pool = [
            t for t in (local_terms + all_note_terms)
            if t.lower() != target.lower() and abs(len(t) - len(target)) <= 10
        ]
        # Deduplicate case-insensitively
        seen_d = {target.lower()}
        unique_distractors = []
        for d in distractor_pool:
            if d.lower() not in seen_d:
                seen_d.add(d.lower())
                unique_distractors.append(d)
        rng.shuffle(unique_distractors)
        distractors = unique_distractors[:3]
        if len(distractors) < 3:
            # Avoid inventing placeholder options; convert to a short-answer question instead
            questions.append(
                {
                    "id": str(uuid.uuid4())[:8],
                    "topic_id": topic.id,
                    "topic_name": topic.name,
                    "question_type": "short_answer",
                    "question": f"Based on your notes on {topic.name}, fill in the missing concept: \"{blanked}\"",
                    "options": [],
                    "correct_answer": target,
                    "explanation": f"Your notes state: \"{sent}\" ({block['citation']}).",
                    "citation": block["citation"],
                    "source_excerpt": block["content"],
                }
            )
            used_sentences.add(sent)
            continue

        options = [target] + distractors
        rng.shuffle(options)

        questions.append(
            {
                "id": str(uuid.uuid4())[:8],
                "topic_id": topic.id,
                "topic_name": topic.name,
                "question_type": "mcq",
                "question": f"According to your notes on {topic.name}, complete the statement: \"{blanked}\"",
                "options": options,
                "correct_answer": target,
                "explanation": f"Your notes state: \"{sent}\" ({block['citation']}).",
                "citation": block["citation"],
                "source_excerpt": block["content"],
            }
        )
        used_sentences.add(sent)

    return questions


def generate_diagnostic_quiz(
    db: Session,
    user_id: int,
    topic_ids: Optional[List[int]] = None,
    questions_per_topic: int = 2,
    include_short_answer: bool = True,
) -> Tuple[QuizAttempt, str]:
    """
    Generate a diagnostic quiz grounded strictly in Stage A retrieved chunks.
    """
    query = db.query(Topic).filter(Topic.user_id == user_id)
    if topic_ids:
        query = query.filter(Topic.id.in_(topic_ids))
    topics = query.order_by(Topic.past_paper_frequency.desc(), Topic.id.asc()).all()
    if not topics:
        raise ValueError("No syllabus topics found. Upload materials and build the topic map first.")

    selected_topics = topics

    all_notes = get_chunks_by_type(user_id, "notes")
    all_note_terms: List[str] = []
    for c in all_notes:
        for tok in re.findall(r"\b[A-Za-z][A-Za-z0-9\-]{4,}\b", c["content"]):
            if tok not in all_note_terms:
                all_note_terms.append(tok)

    all_questions: List[Dict[str, Any]] = []
    generation_mode = "offline_grounded"

    for topic in selected_topics:
        subtopics = json.loads(topic.subtopics_json or "[]")
        search_query = f"{topic.name} {' '.join(subtopics)} {topic.description}"

        # STAGE A: RETRIEVAL ONLY
        retrieved = retrieve_context(user_id, search_query, doc_type="notes", top_k=4)
        if not retrieved:
            retrieved = retrieve_context(user_id, search_query, doc_type="syllabus", top_k=3)
        if not retrieved:
            continue

        topic_qs: Optional[List[Dict[str, Any]]] = None
        if get_active_gemini_key():
            context_str = build_context_prompt_block(retrieved)
            short_rule = (
                "Include 1 short_answer question and the rest mcq."
                if include_short_answer and questions_per_topic >= 2
                else "Make all questions mcq."
            )
            prompt = f"""
You are a diagnostic exam generator testing a student on "{topic.name}".

STRICT RAG RULES:
1. Base EVERY question, option, correct_answer, and explanation ONLY on the Context provided below. Do NOT use outside knowledge.
2. Copy the exact citation string from [Citation: ...] into each question's "citation" field.
3. Generate {questions_per_topic} diagnostic questions. {short_rule}
4. Return a JSON object with key "questions", a list of objects with keys:
   - "question_type": "mcq" or "short_answer"
   - "question": string
   - "options": array of 4 option strings (empty array [] for short_answer)
   - "correct_answer": string (must match one of the options exactly for mcq)
   - "explanation": string citing why the answer is correct from the context
   - "citation": exact citation string from Context
   - "source_excerpt": short verbatim quote from Context proving the answer

Context:
{context_str}
"""
            parsed = call_gemini_json(prompt)
            if isinstance(parsed, dict) and isinstance(parsed.get("questions"), list) and parsed["questions"]:
                topic_qs = []
                for q in parsed["questions"][:questions_per_topic]:
                    q_type = q.get("question_type", "mcq")
                    opts = q.get("options") or []
                    if q_type == "mcq" and len(opts) < 2:
                        continue
                    topic_qs.append(
                        {
                            "id": str(uuid.uuid4())[:8],
                            "topic_id": topic.id,
                            "topic_name": topic.name,
                            "question_type": q_type,
                            "question": str(q.get("question", "")).strip(),
                            "options": [str(o) for o in opts],
                            "correct_answer": str(q.get("correct_answer", "")).strip(),
                            "explanation": str(q.get("explanation", "")).strip(),
                            "citation": str(q.get("citation", retrieved[0]["citation"])).strip(),
                            "source_excerpt": str(q.get("source_excerpt", retrieved[0]["content"][:220])).strip(),
                        }
                    )
                if topic_qs:
                    generation_mode = "gemini"

        if not topic_qs:
            topic_qs = _generate_topic_questions_offline(
                topic, retrieved, all_note_terms, questions_per_topic, include_short_answer
            )
        all_questions.extend(topic_qs)

    if not all_questions:
        raise ValueError("Could not generate grounded questions. Please upload study notes or textbook content.")

    title = (
        f"Focused Re-test: {selected_topics[0].name}"
        if len(selected_topics) == 1
        else f"Full Diagnostic Quiz ({len(selected_topics)} Topics)"
    )

    attempt = QuizAttempt(
        user_id=user_id,
        topic_id=selected_topics[0].id if len(selected_topics) == 1 else None,
        title=title,
        questions_json=json.dumps(all_questions),
        answers_json="[]",
        topic_breakdown_json="{}",
        total_count=len(all_questions),
        status="in_progress",
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    return attempt, generation_mode


# ------------------------------------------------------------------------------
# 3. ANSWER EVALUATION
# ------------------------------------------------------------------------------
def evaluate_quiz_submission(
    db: Session,
    user_id: int,
    attempt: QuizAttempt,
    submitted_answers: List[Dict[str, str]],
) -> QuizAttempt:
    questions = json.loads(attempt.questions_json or "[]")
    answer_map = {a["question_id"]: a["answer"].strip() for a in submitted_answers}

    evaluated: List[Dict[str, Any]] = []
    topic_breakdown: Dict[str, Dict[str, Any]] = {}
    correct_total = 0

    for q in questions:
        qid = q["id"]
        student_ans = answer_map.get(qid, "")
        correct_ans = q.get("correct_answer", "")
        q_type = q.get("question_type", "mcq")
        citation = q.get("citation", "Study Material")
        excerpt = q.get("source_excerpt", "")

        is_correct = False
        feedback = ""

        if not student_ans:
            is_correct = False
            feedback = f"No answer submitted. {q.get('explanation', '')} [Source: {citation}]"
        elif q_type == "mcq":
            is_correct = student_ans.strip().lower() == correct_ans.strip().lower()
            if is_correct:
                feedback = f"Correct! {q.get('explanation', '')} [Source: {citation}]"
            else:
                feedback = (
                    f"Incorrect — you selected \"{student_ans}\", whereas the source states \"{correct_ans}\". "
                    f"{q.get('explanation', '')} [Source: {citation}]"
                )
        else:
            # Short-answer evaluation: Gemini if available, else grounded keyword overlap
            gemini_eval = None
            if get_active_gemini_key():
                eval_prompt = f"""
Grade the student's short answer strictly against the Source Excerpt below.
Return JSON: {{"is_correct": boolean, "feedback": "1-2 sentence explanation citing {citation}"}}

Question: {q['question']}
Expected Key Concept: {correct_ans}
Source Excerpt ({citation}): {excerpt}
Student Answer: {student_ans}
"""
                gemini_eval = call_gemini_json(eval_prompt)

            if isinstance(gemini_eval, dict) and "is_correct" in gemini_eval:
                is_correct = bool(gemini_eval["is_correct"])
                feedback = str(gemini_eval.get("feedback", q.get("explanation", ""))).strip()
            else:
                expected_tokens = set(tokenize(f"{correct_ans} {excerpt[:180]}"))
                student_tokens = set(tokenize(student_ans))
                key_tokens = set(tokenize(correct_ans))
                direct_hit = correct_ans.lower() in student_ans.lower()
                overlap_ratio = (len(student_tokens & expected_tokens) / max(len(key_tokens), 1)) if student_tokens else 0.0
                is_correct = direct_hit or (len(student_tokens & key_tokens) >= 1 and overlap_ratio >= 0.45) or overlap_ratio >= 0.65
                if is_correct:
                    feedback = f"Correct — your response captures the key concept ({correct_ans}). {q.get('explanation', '')} [Source: {citation}]"
                else:
                    feedback = (
                        f"Needs review — your answer missed key concept \"{correct_ans}\". "
                        f"{q.get('explanation', '')} [Source: {citation}]"
                    )

        if is_correct:
            correct_total += 1

        tid_key = str(q["topic_id"])
        if tid_key not in topic_breakdown:
            topic_breakdown[tid_key] = {
                "topic_id": q["topic_id"],
                "topic_name": q["topic_name"],
                "correct": 0,
                "total": 0,
                "missed": [],
            }
        topic_breakdown[tid_key]["total"] += 1
        if is_correct:
            topic_breakdown[tid_key]["correct"] += 1
        else:
            topic_breakdown[tid_key]["missed"].append(
                {
                    "question": q["question"],
                    "expected": correct_ans,
                    "student_answer": student_ans or "(skipped)",
                    "citation": citation,
                }
            )

        evaluated.append(
            {
                "question_id": qid,
                "topic_id": q["topic_id"],
                "topic_name": q["topic_name"],
                "question_type": q_type,
                "question": q["question"],
                "options": q.get("options", []),
                "student_answer": student_ans,
                "correct_answer": correct_ans,
                "is_correct": is_correct,
                "feedback": feedback,
                "citation": citation,
                "source_excerpt": excerpt,
            }
        )

    for tb in topic_breakdown.values():
        tb["accuracy_pct"] = round((tb["correct"] / tb["total"]) * 100, 1) if tb["total"] else 0.0

    attempt.answers_json = json.dumps(evaluated)
    attempt.topic_breakdown_json = json.dumps(topic_breakdown)
    attempt.correct_count = correct_total
    attempt.total_count = len(questions)
    attempt.score_pct = round((correct_total / len(questions)) * 100, 1) if questions else 0.0
    attempt.status = "completed"
    attempt.completed_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(attempt)

    # Automatically update existing revision plan when a quiz completes
    existing_plan = (
        db.query(RevisionPlan)
        .filter(RevisionPlan.user_id == user_id)
        .order_by(RevisionPlan.updated_at.desc())
        .first()
    )
    if existing_plan:
        build_revision_plan(
            db,
            user_id=user_id,
            days_available=existing_plan.days_available,
            hours_per_day=existing_plan.hours_per_day,
            latest_attempt_id=attempt.id,
        )

    return attempt


# ------------------------------------------------------------------------------
# 4. GAP REPORT (MAIN OUTPUT)
# ------------------------------------------------------------------------------
def compute_gap_report(db: Session, user_id: int) -> Dict[str, Any]:
    topics = db.query(Topic).filter(Topic.user_id == user_id).order_by(Topic.id.asc()).all()
    completed_attempts = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.user_id == user_id, QuizAttempt.status == "completed")
        .order_by(QuizAttempt.completed_at.asc(), QuizAttempt.id.asc())
        .all()
    )

    # Track latest score AND historical trend per topic
    latest_by_topic: Dict[int, Dict[str, Any]] = {}
    history_by_topic: Dict[int, List[Dict[str, Any]]] = {}

    for idx, att in enumerate(completed_attempts, start=1):
        breakdown = json.loads(att.topic_breakdown_json or "{}")
        for tid_str, tb in breakdown.items():
            tid = int(tid_str)
            entry = {
                "attempt_id": att.id,
                "attempt_number": idx,
                "correct": tb["correct"],
                "total": tb["total"],
                "accuracy_pct": tb["accuracy_pct"],
                "missed": tb.get("missed", []),
            }
            history_by_topic.setdefault(tid, []).append(entry)
            latest_by_topic[tid] = entry

    report_items: List[Dict[str, Any]] = []
    for topic in topics:
        subtopics = json.loads(topic.subtopics_json or "[]")
        latest = latest_by_topic.get(topic.id)
        history = history_by_topic.get(topic.id, [])

        correct = latest["correct"] if latest else 0
        total = latest["total"] if latest else 0
        gap_meta = classify_topic_gap(correct, total, topic.past_paper_frequency)

        # Build data-backed diagnostic reason
        if not latest:
            if topic.past_paper_frequency > 0:
                reason = (
                    f"Not tested yet, and appears {topic.past_paper_frequency} time(s) in past exam papers. "
                    f"Prioritize taking a diagnostic quiz on {', '.join(subtopics[:3]) or topic.name}."
                )
            else:
                reason = f"Not tested yet. Take a diagnostic quiz to measure your mastery of {topic.name}."
        else:
            missed = latest.get("missed", [])
            if gap_meta["status"] == "Strong":
                reason = (
                    f"Scored {correct}/{total} ({gap_meta['accuracy_pct']}%) on the latest check. "
                    f"Concepts in {topic.name} are well understood."
                )
            else:
                missed_concepts = ", ".join(m["expected"] for m in missed[:3] if m.get("expected"))
                citations = ", ".join(dict.fromkeys(m["citation"] for m in missed if m.get("citation")))
                reason = (
                    f"Got {total - correct} of {total} question(s) wrong ({gap_meta['accuracy_pct']}% accuracy)"
                    + (f", specifically around {missed_concepts}" if missed_concepts else "")
                    + (f" — review {citations}." if citations else ".")
                )

                # Optional Gemini concise synthesis if API key is configured
                if get_active_gemini_key() and missed:
                    missed_text = "\n".join(
                        f"- Q: {m['question']} | Expected: {m['expected']} | Student: {m['student_answer']} | Source: {m['citation']}"
                        for m in missed[:4]
                    )
                    ai_reason = call_gemini_text(
                        f"Write ONE concise medical-style diagnostic sentence (max 28 words) explaining why the student struggled on '{topic.name}' ({correct}/{total} correct) based ONLY on these missed items:\n{missed_text}"
                    )
                    if ai_reason:
                        reason = ai_reason

        delta_pct = None
        if len(history) >= 2:
            delta_pct = round(history[-1]["accuracy_pct"] - history[0]["accuracy_pct"], 1)

        report_items.append(
            {
                "topic_id": topic.id,
                "topic_name": topic.name,
                "subtopics": subtopics,
                "past_paper_frequency": topic.past_paper_frequency,
                "tested": latest is not None,
                "correct": correct,
                "total": total,
                "accuracy_pct": gap_meta["accuracy_pct"],
                "status": gap_meta["status"],
                "badge_color": gap_meta["badge_color"],
                "priority_score": gap_meta["priority_score"],
                "reason": reason,
                "attempts_count": len(history),
                "improvement_delta_pct": delta_pct,
                "history": history,
            }
        )

    # Sort Weak first, then highest priority_score
    status_rank = {"Weak": 0, "Medium": 1, "Strong": 2}
    report_items.sort(key=lambda x: (status_rank.get(x["status"], 3), -x["priority_score"]))

    summary = {
        "total_topics": len(report_items),
        "weak_count": sum(1 for r in report_items if r["status"] == "Weak"),
        "medium_count": sum(1 for r in report_items if r["status"] == "Medium"),
        "strong_count": sum(1 for r in report_items if r["status"] == "Strong"),
        "tested_count": sum(1 for r in report_items if r["tested"]),
        "total_quiz_attempts": len(completed_attempts),
    }

    return {"summary": summary, "topics": report_items}


# ------------------------------------------------------------------------------
# 5. ADAPTIVE REVISION PLAN
# ------------------------------------------------------------------------------
def build_revision_plan(
    db: Session,
    user_id: int,
    days_available: int = 5,
    hours_per_day: float = 2.0,
    latest_attempt_id: Optional[int] = None,
) -> Dict[str, Any]:
    gap_report = compute_gap_report(db, user_id)
    topics = gap_report["topics"]
    if not topics:
        return {
            "days_available": days_available,
            "hours_per_day": hours_per_day,
            "total_hours": round(days_available * hours_per_day, 1),
            "schedule": [],
            "prioritized_topics": [],
        }

    # Sort purely by priority_score descending (Priority = (1 - Accuracy) * Weightage)
    prioritized = sorted(topics, key=lambda x: (-x["priority_score"], x["accuracy_pct"]))

    total_budget_hours = round(days_available * hours_per_day, 2)
    # Assign weights: Strong topics get minimal recap weight only when Weak/Medium don't need full budget
    weights = [max(t["priority_score"], 0.1 if t["status"] == "Strong" else 0.5) for t in prioritized]
    weight_sum = sum(weights) or 1.0

    # Normalize allocated hours so the sum strictly matches total_budget_hours
    raw_hours = [(w / weight_sum) * total_budget_hours for w in weights]
    allocated_list = [round(h, 2) for h in raw_hours]
    if allocated_list:
        diff = round(total_budget_hours - sum(allocated_list), 2)
        allocated_list[0] = max(0.1, round(allocated_list[0] + diff, 2))

    topic_allocations: List[Dict[str, Any]] = []
    for t, alloc_hours in zip(prioritized, allocated_list):
        if alloc_hours <= 0.05:
            continue
        # Retrieve citations for study pointers (notes first, then any uploaded doc)
        ctx = retrieve_context(user_id, t["topic_name"], doc_type="notes", top_k=2)
        if not ctx:
            ctx = retrieve_context(user_id, t["topic_name"], doc_type=None, top_k=2)
        citations = [c["citation"] for c in ctx]
        topic_allocations.append(
            {
                "topic_id": t["topic_id"],
                "topic_name": t["topic_name"],
                "status": t["status"],
                "badge_color": t["badge_color"],
                "accuracy_pct": t["accuracy_pct"],
                "tested": t["tested"],
                "past_paper_frequency": t["past_paper_frequency"],
                "priority_score": t["priority_score"],
                "allocated_hours": alloc_hours,
                "subtopics": t["subtopics"],
                "citations": citations,
                "reason": t["reason"],
            }
        )

    # Distribute into days_available respecting hours_per_day capacity
    schedule: List[Dict[str, Any]] = [
        {"day": d, "label": f"Day {d}", "hours_planned": 0.0, "sessions": []}
        for d in range(1, days_available + 1)
    ]

    day_idx = 0
    for item in topic_allocations:
        remaining = item["allocated_hours"]
        while remaining > 0.05 and day_idx < days_available:
            cap = round(hours_per_day - schedule[day_idx]["hours_planned"], 2)
            if cap <= 0.1:
                day_idx += 1
                continue
            chunk_hrs = round(min(remaining, cap), 2)
            action = (
                f"Active recall & fix gaps in {', '.join(item['subtopics'][:2]) or item['topic_name']}"
                if item["status"] == "Weak"
                else (
                    f"Targeted practice on {', '.join(item['subtopics'][:2]) or item['topic_name']}"
                    if item["status"] == "Medium"
                    else f"Quick retention check for {item['topic_name']}"
                )
            )
            schedule[day_idx]["sessions"].append(
                {
                    "topic_id": item["topic_id"],
                    "topic_name": item["topic_name"],
                    "status": item["status"],
                    "badge_color": item["badge_color"],
                    "hours": chunk_hrs,
                    "priority_score": item["priority_score"],
                    "action": action,
                    "citations": item["citations"],
                }
            )
            schedule[day_idx]["hours_planned"] = round(schedule[day_idx]["hours_planned"] + chunk_hrs, 2)
            remaining = round(remaining - chunk_hrs, 2)
            if schedule[day_idx]["hours_planned"] >= hours_per_day - 0.05:
                day_idx += 1

    # Add final day re-test reminder on the last active day
    last_active = next((d for d in reversed(schedule) if d["sessions"]), schedule[-1])
    last_active["retest_tip"] = "Take a focused re-test on your Weak topics to update your Gap Report & shrink this schedule."

    # Persist plan
    existing = (
        db.query(RevisionPlan)
        .filter(RevisionPlan.user_id == user_id)
        .order_by(RevisionPlan.updated_at.desc())
        .first()
    )
    if existing:
        existing.days_available = days_available
        existing.hours_per_day = hours_per_day
        existing.schedule_json = json.dumps(schedule)
        existing.generated_from_attempt_id = latest_attempt_id or existing.generated_from_attempt_id
        existing.updated_at = datetime.now(timezone.utc)
        plan_row = existing
    else:
        plan_row = RevisionPlan(
            user_id=user_id,
            days_available=days_available,
            hours_per_day=hours_per_day,
            schedule_json=json.dumps(schedule),
            generated_from_attempt_id=latest_attempt_id,
        )
        db.add(plan_row)

    db.commit()
    db.refresh(plan_row)

    return {
        "id": plan_row.id,
        "days_available": days_available,
        "hours_per_day": hours_per_day,
        "total_hours": round(days_available * hours_per_day, 1),
        "updated_at": plan_row.updated_at.isoformat(),
        "prioritized_topics": topic_allocations,
        "schedule": schedule,
    }


# ------------------------------------------------------------------------------
# 6. GROUNDED "EXPLAIN THIS TOPIC" CHAT (Stage A Retrieval -> Stage B Answer)
# ------------------------------------------------------------------------------
def explain_topic_grounded(
    user_id: int,
    question: str,
    topic_name: Optional[str] = None,
) -> Dict[str, Any]:
    search_query = f"{topic_name}: {question}" if topic_name else question

    # STAGE A: RETRIEVAL ONLY
    retrieved = retrieve_context(user_id, search_query, doc_type="notes", top_k=4)
    if not retrieved:
        retrieved = retrieve_context(user_id, search_query, doc_type=None, top_k=4)

    if not retrieved or max(b["score"] for b in retrieved) < 0.06:
        return {
            "answer": (
                "Your uploaded study material does not contain enough information to answer this question. "
                "Because GapFinder AI only answers from your uploaded notes and syllabus (no outside internet knowledge), "
                "please upload the relevant chapter or rephrase using terms from your material."
            ),
            "citations": [],
            "retrieved_chunks": retrieved,
            "generation_mode": "grounded_refusal",
        }

    # STAGE B: CONSTRAINED GENERATION
    generation_mode = "offline_grounded"
    answer_text: Optional[str] = None

    if get_active_gemini_key():
        context_str = build_context_prompt_block(retrieved)
        prompt = f"""
You are a strictly grounded study tutor ("Explain this topic" assistant).

MANDATORY RULES:
1. Answer the student's question using ONLY the Context excerpts below.
2. Do NOT add outside facts, internet knowledge, or unstated assumptions.
3. If the Context does not cover part of the question, state explicitly that the uploaded material does not cover it.
4. Cite sources inline using the exact strings from [Citation: ...] (e.g., [Biology_Notes.pdf, Page 2]).

Context:
{context_str}

Student Question: {question}
"""
        answer_text = call_gemini_text(prompt)
        if answer_text:
            generation_mode = "gemini"

    if not answer_text:
        # Extractive grounded synthesis directly from retrieved excerpts
        q_tokens = set(tokenize(search_query))
        selected_lines: List[str] = []
        for block in retrieved[:3]:
            sents = _extract_sentences(block["content"])
            if not sents:
                sents = [block["content"][:220].replace("\n", " ")]
            sents.sort(key=lambda s: len(set(tokenize(s)) & q_tokens), reverse=True)
            best = sents[0]
            selected_lines.append(f"• {best} [{block['citation']}]")

        header = f"Based strictly on your uploaded material" + (f" for **{topic_name}**" if topic_name else "") + ":\n\n"
        answer_text = header + "\n".join(selected_lines)

    citations = list(dict.fromkeys(b["citation"] for b in retrieved))
    return {
        "answer": answer_text,
        "citations": citations,
        "retrieved_chunks": retrieved,
        "generation_mode": generation_mode,
    }
