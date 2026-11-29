import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  MessageSquareText,
  Play,
  RefreshCw,
  ShieldAlert,
  TrendingUp,
} from "lucide-react";
import { apiFetch } from "../api";

const STATUS_STYLES = {
  Weak: {
    border: "border-rose-200",
    bg: "bg-rose-50/70",
    badge: "bg-rose-100 text-rose-800 border-rose-200",
    bar: "bg-rose-500",
    dot: "bg-rose-500",
  },
  Medium: {
    border: "border-amber-200",
    bg: "bg-amber-50/60",
    badge: "bg-amber-100 text-amber-800 border-amber-200",
    bar: "bg-amber-500",
    dot: "bg-amber-500",
  },
  Strong: {
    border: "border-emerald-200",
    bg: "bg-emerald-50/50",
    badge: "bg-emerald-100 text-emerald-800 border-emerald-200",
    bar: "bg-emerald-500",
    dot: "bg-emerald-500",
  },
};

export default function GapReport({ onStartQuiz, onExplainTopic, onNavigate }) {
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function loadReport() {
    setLoading(true);
    setError("");
    try {
      const data = await apiFetch("/gap-report");
      setReport(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadReport();
  }, []);

  if (loading) {
    return <div className="p-8 text-slate-500 text-sm">Loading diagnostic gap report...</div>;
  }

  if (error) {
    return (
      <div className="p-6 bg-rose-50 border border-rose-200 rounded-xl text-rose-700 text-sm">
        {error}
      </div>
    );
  }

  const summary = report?.summary || {};
  const topics = report?.topics || [];
  const weakTopicIds = topics.filter((t) => t.status === "Weak").map((t) => t.topic_id);

  return (
    <div className="space-y-6">
      {/* Header + Primary Actions */}
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Diagnostic Gap Report</h1>
          <p className="text-sm text-slate-600 mt-1">
            Medical-style topic diagnosis based on your quiz answers and past-paper exam weightage.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {weakTopicIds.length > 0 && (
            <button
              onClick={() => onStartQuiz(weakTopicIds)}
              className="px-4 py-2 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-sm font-semibold flex items-center gap-2 shadow-sm cursor-pointer"
            >
              <Play className="w-4 h-4" />
              Re-test {weakTopicIds.length} Weak Topic{weakTopicIds.length > 1 ? "s" : ""}
            </button>
          )}
          <button
            onClick={() => onStartQuiz(null)}
            className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold flex items-center gap-2 shadow-sm cursor-pointer"
          >
            <RefreshCw className="w-4 h-4" />
            New Diagnostic Quiz
          </button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white border border-slate-200 rounded-xl p-4">
          <div className="text-xs font-semibold uppercase text-slate-500">Total Syllabus Topics</div>
          <div className="text-2xl font-bold text-slate-900 mt-1">{summary.total_topics || 0}</div>
          <div className="text-xs text-slate-500 mt-1">{summary.total_quiz_attempts || 0} completed quiz attempt(s)</div>
        </div>

        <div className="bg-rose-50 border border-rose-200 rounded-xl p-4">
          <div className="text-xs font-semibold uppercase text-rose-700 flex items-center gap-1.5">
            <ShieldAlert className="w-4 h-4" /> Weak (&lt; 50%)
          </div>
          <div className="text-2xl font-bold text-rose-700 mt-1">{summary.weak_count || 0}</div>
          <div className="text-xs text-rose-600 mt-1">Immediate priority</div>
        </div>

        <div className="bg-amber-50 border border-amber-200 rounded-xl p-4">
          <div className="text-xs font-semibold uppercase text-amber-700 flex items-center gap-1.5">
            <AlertTriangle className="w-4 h-4" /> Medium (50–79%)
          </div>
          <div className="text-2xl font-bold text-amber-700 mt-1">{summary.medium_count || 0}</div>
          <div className="text-xs text-amber-600 mt-1">Needs targeted practice</div>
        </div>

        <div className="bg-emerald-50 border border-emerald-200 rounded-xl p-4">
          <div className="text-xs font-semibold uppercase text-emerald-700 flex items-center gap-1.5">
            <CheckCircle2 className="w-4 h-4" /> Strong (&ge; 80%)
          </div>
          <div className="text-2xl font-bold text-emerald-700 mt-1">{summary.strong_count || 0}</div>
          <div className="text-xs text-emerald-600 mt-1">Ready for exam</div>
        </div>
      </div>

      {/* Empty state */}
      {topics.length === 0 ? (
        <div className="bg-white border border-dashed border-slate-300 rounded-xl p-10 text-center">
          <h3 className="text-lg font-semibold text-slate-800">No Syllabus Topics Found Yet</h3>
          <p className="text-sm text-slate-500 mt-1 mb-4">
            Upload your syllabus, textbook notes, and past papers to generate your topic map and start your first diagnosis.
          </p>
          <button
            onClick={() => onNavigate("upload")}
            className="px-4 py-2 rounded-lg bg-indigo-600 text-white text-sm font-semibold cursor-pointer"
          >
            Go to Upload &amp; Topic Map
          </button>
        </div>
      ) : (
        /* Topic Diagnosis List */
        <div className="space-y-3">
          {topics.map((topic) => {
            const st = STATUS_STYLES[topic.status] || STATUS_STYLES.Weak;
            return (
              <div
                key={topic.topic_id}
                className={`bg-white border ${st.border} rounded-xl p-5 shadow-xs transition`}
              >
                <div className="flex flex-col lg:flex-row lg:items-start lg:justify-between gap-4">
                  <div className="space-y-2 flex-1">
                    <div className="flex flex-wrap items-center gap-2.5">
                      <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-bold border ${st.badge}`}>
                        <span className={`w-2 h-2 rounded-full ${st.dot}`} />
                        {topic.status}
                      </span>
                      <h3 className="text-lg font-bold text-slate-900">{topic.topic_name}</h3>
                      {topic.past_paper_frequency > 0 && (
                        <span className="px-2 py-0.5 rounded-md bg-indigo-50 text-indigo-700 border border-indigo-200 text-xs font-medium">
                          {topic.past_paper_frequency}× in Past Papers
                        </span>
                      )}
                      {topic.improvement_delta_pct !== null && topic.improvement_delta_pct !== 0 && (
                        <span
                          className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-xs font-semibold ${
                            topic.improvement_delta_pct > 0
                              ? "bg-emerald-50 text-emerald-700"
                              : "bg-rose-50 text-rose-700"
                          }`}
                        >
                          <TrendingUp className="w-3.5 h-3.5" />
                          {topic.improvement_delta_pct > 0 ? "+" : ""}
                          {topic.improvement_delta_pct}% vs Attempt 1
                        </span>
                      )}
                    </div>

                    {/* Diagnostic Reason */}
                    <p className="text-sm text-slate-700 leading-relaxed">{topic.reason}</p>

                    {/* Subtopics */}
                    {topic.subtopics?.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        {topic.subtopics.map((sub) => (
                          <span
                            key={sub}
                            className="px-2 py-0.5 rounded bg-slate-100 text-slate-600 text-xs"
                          >
                            {sub}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* Right score + actions */}
                  <div className="flex flex-row lg:flex-col items-center lg:items-end justify-between gap-3 shrink-0 min-w-[180px]">
                    <div className="text-left lg:text-right">
                      <div className="text-2xl font-bold text-slate-900">
                        {topic.tested ? `${topic.accuracy_pct}%` : "Untested"}
                      </div>
                      <div className="text-xs text-slate-500">
                        {topic.tested
                          ? `${topic.correct}/${topic.total} correct · Priority ${topic.priority_score}`
                          : `Priority ${topic.priority_score}`}
                      </div>
                      <div className="w-36 h-2 bg-slate-100 rounded-full overflow-hidden mt-1.5">
                        <div
                          className={`h-full ${st.bar}`}
                          style={{ width: `${topic.tested ? Math.max(topic.accuracy_pct, 6) : 0}%` }}
                        />
                      </div>
                    </div>

                    <div className="flex items-center gap-2">
                      <button
                        onClick={() => onExplainTopic(topic.topic_name)}
                        className="px-3 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50 text-slate-700 text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
                      >
                        <MessageSquareText className="w-3.5 h-3.5 text-indigo-600" />
                        Explain
                      </button>
                      <button
                        onClick={() => onStartQuiz([topic.topic_id])}
                        className="px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
                      >
                        <Play className="w-3.5 h-3.5" />
                        Test Topic
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
