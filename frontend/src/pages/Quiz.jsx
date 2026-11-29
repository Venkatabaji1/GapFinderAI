import React, { useEffect, useState } from "react";
import {
  BookMarked,
  CheckCircle2,
  ClipboardCheck,
  FileSearch,
  Play,
  RotateCcw,
  XCircle,
} from "lucide-react";
import { apiFetch } from "../api";

export default function Quiz({ preselectedTopicIds, clearPreselectedTopics, onNavigate }) {
  const [topics, setTopics] = useState([]);
  const [selectedIds, setSelectedIds] = useState([]);
  const [questionsPerTopic, setQuestionsPerTopic] = useState(2);
  const [includeShort, setIncludeShort] = useState(true);

  const [activeQuiz, setActiveQuiz] = useState(null);
  const [answers, setAnswers] = useState({});
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [openExcerptId, setOpenExcerptId] = useState(null);

  useEffect(() => {
    apiFetch("/topics")
      .then((res) => {
        const list = res.topics || [];
        setTopics(list);
        if (preselectedTopicIds && preselectedTopicIds.length > 0) {
          setSelectedIds(preselectedTopicIds);
        } else {
          setSelectedIds(list.map((t) => t.id));
        }
      })
      .catch((err) => setError(err.message));
  }, [preselectedTopicIds]);

  function toggleTopic(id) {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  }

  async function handleGenerate() {
    setLoading(true);
    setError("");
    setResult(null);
    setAnswers({});
    try {
      const payload = {
        topic_ids: selectedIds.length > 0 ? selectedIds : null,
        questions_per_topic: questionsPerTopic,
        include_short_answer: includeShort,
      };
      const data = await apiFetch("/quiz/generate", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setActiveQuiz(data);
      if (clearPreselectedTopics) clearPreselectedTopics();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleSubmit(e) {
    e.preventDefault();
    if (!activeQuiz) return;
    setLoading(true);
    setError("");
    try {
      const payload = {
        answers: activeQuiz.questions.map((q) => ({
          question_id: q.id,
          answer: answers[q.id] || "",
        })),
      };
      const res = await apiFetch(`/quiz/${activeQuiz.attempt_id}/submit`, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setResult(res);
      setActiveQuiz(null);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Grounded Diagnostic Quiz</h1>
        <p className="text-sm text-slate-600 mt-1">
          Every question is generated strictly from retrieved chunks of your uploaded study material, with exact page citations.
        </p>
      </div>

      {error && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm">
          {error}
        </div>
      )}

      {/* Setup View */}
      {!activeQuiz && !result && (
        <div className="bg-white border border-slate-200 rounded-xl p-6 space-y-5">
          <div>
            <div className="flex items-center justify-between mb-2">
              <h2 className="text-base font-bold text-slate-900">1. Select Topics to Diagnose</h2>
              <div className="flex gap-2 text-xs">
                <button
                  type="button"
                  onClick={() => setSelectedIds(topics.map((t) => t.id))}
                  className="text-indigo-600 font-semibold hover:underline cursor-pointer"
                >
                  Select All
                </button>
                <span className="text-slate-300">|</span>
                <button
                  type="button"
                  onClick={() => setSelectedIds([])}
                  className="text-slate-500 hover:underline cursor-pointer"
                >
                  Clear
                </button>
              </div>
            </div>

            {topics.length === 0 ? (
              <div className="p-6 text-center bg-slate-50 rounded-lg border border-dashed border-slate-300 text-sm text-slate-500">
                No topics available. Go to Upload &amp; Topic Map first.
              </div>
            ) : (
              <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
                {topics.map((t) => {
                  const checked = selectedIds.includes(t.id);
                  return (
                    <button
                      type="button"
                      key={t.id}
                      onClick={() => toggleTopic(t.id)}
                      className={`text-left p-3 rounded-lg border transition cursor-pointer ${
                        checked
                          ? "border-indigo-500 bg-indigo-50/70 text-indigo-950"
                          : "border-slate-200 hover:bg-slate-50 text-slate-700"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-sm">{t.name}</span>
                        <span className="text-[11px] px-1.5 py-0.5 rounded bg-white border border-slate-200 text-slate-600">
                          {t.past_paper_frequency}× Past
                        </span>
                      </div>
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          <div className="grid sm:grid-cols-2 gap-4 pt-2 border-t border-slate-100">
            <div>
              <label className="block text-xs font-semibold uppercase text-slate-500 mb-1">
                Questions per Topic
              </label>
              <select
                value={questionsPerTopic}
                onChange={(e) => setQuestionsPerTopic(Number(e.target.value))}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm bg-white"
              >
                <option value={1}>1 question (Quick check)</option>
                <option value={2}>2 questions (Recommended)</option>
                <option value={3}>3 questions (Thorough)</option>
                <option value={4}>4 questions (Deep check)</option>
                <option value={5}>5 questions (Comprehensive)</option>
              </select>
            </div>

            <div className="flex items-end pb-1">
              <label className="flex items-center gap-2 text-sm text-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  checked={includeShort}
                  onChange={(e) => setIncludeShort(e.target.checked)}
                  className="rounded border-slate-300 text-indigo-600"
                />
                Include short-answer recall questions (with grounded grading)
              </label>
            </div>
          </div>

          <button
            type="button"
            onClick={handleGenerate}
            disabled={loading || topics.length === 0 || selectedIds.length === 0}
            className="px-5 py-2.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-sm font-semibold flex items-center gap-2 cursor-pointer"
          >
            <Play className="w-4 h-4" />
            {loading ? "Retrieving Context & Generating Quiz..." : "Start Grounded Diagnostic Quiz"}
          </button>
        </div>
      )}

      {/* Active Quiz Form */}
      {activeQuiz && (
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="bg-indigo-50 border border-indigo-200 rounded-xl p-4 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="font-bold text-indigo-950">{activeQuiz.title}</h2>
              <p className="text-xs text-indigo-700">
                {activeQuiz.questions.length} grounded question(s) · Mode:{" "}
                <span className="font-semibold">{activeQuiz.generation_mode}</span>
              </p>
            </div>
            <button
              type="button"
              onClick={() => setActiveQuiz(null)}
              className="text-xs font-semibold text-indigo-700 hover:underline cursor-pointer"
            >
              Cancel Quiz
            </button>
          </div>

          {activeQuiz.questions.map((q, idx) => (
            <div key={q.id} className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-bold uppercase tracking-wide text-indigo-700">
                  Question {idx + 1} · {q.topic_name}
                </span>
                <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-slate-100 border border-slate-200 text-xs text-slate-700 font-medium">
                  <BookMarked className="w-3.5 h-3.5 text-indigo-600" />
                  Citation: {q.citation}
                </span>
              </div>

              <p className="text-sm font-semibold text-slate-900 leading-relaxed">{q.question}</p>

              {q.question_type === "mcq" ? (
                <div className="grid sm:grid-cols-2 gap-2.5 pt-1">
                  {q.options.map((opt) => {
                    const selected = answers[q.id] === opt;
                    return (
                      <label
                        key={opt}
                        className={`flex items-center gap-2.5 p-3 rounded-lg border text-sm cursor-pointer transition ${
                          selected
                            ? "border-indigo-500 bg-indigo-50 text-indigo-950 font-medium"
                            : "border-slate-200 hover:bg-slate-50 text-slate-700"
                        }`}
                      >
                        <input
                          type="radio"
                          name={`q_${q.id}`}
                          value={opt}
                          checked={selected}
                          onChange={() => setAnswers((prev) => ({ ...prev, [q.id]: opt }))}
                          className="text-indigo-600"
                        />
                        <span>{opt}</span>
                      </label>
                    );
                  })}
                </div>
              ) : (
                <textarea
                  rows={2}
                  value={answers[q.id] || ""}
                  onChange={(e) => setAnswers((prev) => ({ ...prev, [q.id]: e.target.value }))}
                  placeholder="Type your short answer based on your notes..."
                  className="w-full px-3.5 py-2.5 rounded-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              )}
            </div>
          ))}

          <button
            type="submit"
            disabled={loading}
            className="w-full sm:w-auto px-6 py-3 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white text-sm font-bold flex items-center justify-center gap-2 cursor-pointer"
          >
            <ClipboardCheck className="w-4 h-4" />
            {loading ? "Grading & Updating Diagnosis..." : "Submit Answers & Diagnose Gaps"}
          </button>
        </form>
      )}

      {/* Graded Result View */}
      {result && (
        <div className="space-y-5">
          <div className="bg-white border border-slate-200 rounded-xl p-6 flex flex-col md:flex-row md:items-center md:justify-between gap-4">
            <div>
              <span className="text-xs font-bold uppercase tracking-wide text-emerald-700">
                Diagnosis Updated
              </span>
              <h2 className="text-xl font-bold text-slate-900 mt-0.5">{result.title}</h2>
              <p className="text-sm text-slate-600 mt-1">
                Scored <strong>{result.correct_count}/{result.total_count}</strong> ({result.score_pct}%). Your Gap Report and Adaptive Revision Plan have been updated automatically.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                onClick={() => onNavigate("gap")}
                className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold cursor-pointer"
              >
                View Updated Gap Report
              </button>
              <button
                onClick={() => onNavigate("plan")}
                className="px-4 py-2 rounded-lg border border-slate-300 hover:bg-slate-50 text-slate-800 text-sm font-semibold cursor-pointer"
              >
                View Updated Plan
              </button>
              <button
                onClick={() => setResult(null)}
                className="px-3 py-2 rounded-lg text-slate-600 hover:bg-slate-100 text-sm font-semibold flex items-center gap-1 cursor-pointer"
              >
                <RotateCcw className="w-4 h-4" /> New Quiz
              </button>
            </div>
          </div>

          <div className="space-y-3">
            {result.results.map((item, idx) => (
              <div
                key={item.question_id}
                className={`bg-white border rounded-xl p-5 space-y-2.5 ${
                  item.is_correct ? "border-emerald-200" : "border-rose-200"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    {item.is_correct ? (
                      <CheckCircle2 className="w-5 h-5 text-emerald-600" />
                    ) : (
                      <XCircle className="w-5 h-5 text-rose-600" />
                    )}
                    <span className="text-xs font-bold uppercase text-slate-600">
                      Q{idx + 1} · {item.topic_name}
                    </span>
                  </div>
                  <span className="text-xs px-2.5 py-0.5 rounded-full bg-slate-100 text-slate-700 font-medium">
                    {item.citation}
                  </span>
                </div>

                <p className="text-sm font-semibold text-slate-900">{item.question}</p>

                <div className="grid sm:grid-cols-2 gap-2 text-xs">
                  <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200">
                    <span className="text-slate-500">Your Answer:</span>{" "}
                    <span className="font-semibold text-slate-900">
                      {item.student_answer || "(skipped)"}
                    </span>
                  </div>
                  <div className="p-2.5 rounded-lg bg-emerald-50/70 border border-emerald-200">
                    <span className="text-emerald-700">Expected Answer:</span>{" "}
                    <span className="font-semibold text-emerald-900">{item.correct_answer}</span>
                  </div>
                </div>

                <p className="text-sm text-slate-700 bg-slate-50 p-3 rounded-lg border border-slate-200">
                  {item.feedback}
                </p>

                {item.source_excerpt && (
                  <div>
                    <button
                      type="button"
                      onClick={() =>
                        setOpenExcerptId(openExcerptId === item.question_id ? null : item.question_id)
                      }
                      className="text-xs font-semibold text-indigo-600 flex items-center gap-1 cursor-pointer"
                    >
                      <FileSearch className="w-3.5 h-3.5" />
                      {openExcerptId === item.question_id ? "Hide" : "Inspect"} Retrieved Source Excerpt
                    </button>
                    {openExcerptId === item.question_id && (
                      <div className="mt-2 p-3 rounded-lg bg-indigo-50/50 border border-indigo-100 text-xs text-slate-700 italic">
                        &ldquo;{item.source_excerpt}&rdquo;
                      </div>
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
