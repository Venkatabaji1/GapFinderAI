import React, { useEffect, useState } from "react";
import { BarChart3, TrendingUp, Award, Clock } from "lucide-react";
import { apiFetch } from "../api";

export default function Dashboard({ onNavigate }) {
  const [attempts, setAttempts] = useState([]);
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([apiFetch("/quiz/attempts"), apiFetch("/gap-report")])
      .then(([attRes, gapRes]) => {
        setAttempts(attRes.attempts || []);
        setReport(gapRes);
      })
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return <div className="p-8 text-sm text-slate-500">Loading progress dashboard...</div>;
  }

  const topics = report?.topics || [];
  const latestScore = attempts.length > 0 ? attempts[attempts.length - 1].score_pct : 0;
  const firstScore = attempts.length > 0 ? attempts[0].score_pct : 0;
  const overallDelta = attempts.length >= 2 ? Math.round((latestScore - firstScore) * 10) / 10 : null;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Progress Dashboard</h1>
          <p className="text-sm text-slate-600 mt-1">
            Track score improvement across attempts and watch weak spots turn strong.
          </p>
        </div>
        <button
          onClick={() => onNavigate("quiz")}
          className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold cursor-pointer self-start sm:self-auto"
        >
          Take Another Quiz
        </button>
      </div>

      {/* Top Metrics */}
      <div className="grid sm:grid-cols-3 gap-4">
        <div className="bg-white border border-slate-200 rounded-xl p-5">
          <div className="text-xs font-semibold uppercase text-slate-500 flex items-center gap-1.5">
            <BarChart3 className="w-4 h-4 text-indigo-600" /> Completed Quizzes
          </div>
          <div className="text-3xl font-bold text-slate-900 mt-1">{attempts.length}</div>
        </div>
        <div className="bg-white border border-slate-200 rounded-xl p-5">
          <div className="text-xs font-semibold uppercase text-slate-500 flex items-center gap-1.5">
            <Award className="w-4 h-4 text-emerald-600" /> Latest Score
          </div>
          <div className="text-3xl font-bold text-slate-900 mt-1">{latestScore}%</div>
        </div>
        <div className="bg-white border border-slate-200 rounded-xl p-5">
          <div className="text-xs font-semibold uppercase text-slate-500 flex items-center gap-1.5">
            <TrendingUp className="w-4 h-4 text-indigo-600" /> Overall Growth
          </div>
          <div className="text-3xl font-bold text-slate-900 mt-1">
            {overallDelta === null ? "Baseline" : `${overallDelta > 0 ? "+" : ""}${overallDelta}%`}
          </div>
        </div>
      </div>

      {/* Attempt Trend Bar Chart */}
      <div className="bg-white border border-slate-200 rounded-xl p-5">
        <h2 className="text-base font-bold text-slate-900 mb-4">Attempt-over-Attempt Score Progression</h2>
        {attempts.length === 0 ? (
          <div className="py-8 text-center text-sm text-slate-500">
            No completed quizzes yet. Take a diagnostic quiz to start tracking progress.
          </div>
        ) : (
          <div className="space-y-3">
            {attempts.map((a, idx) => (
              <div key={a.id} className="space-y-1">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold text-slate-800">
                    Attempt {idx + 1}: {a.title}
                  </span>
                  <span className="font-bold text-slate-900">
                    {a.score_pct}% ({a.correct_count}/{a.total_count})
                  </span>
                </div>
                <div className="w-full h-3.5 bg-slate-100 rounded-full overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all ${
                      a.score_pct >= 80
                        ? "bg-emerald-500"
                        : a.score_pct >= 50
                        ? "bg-amber-500"
                        : "bg-rose-500"
                    }`}
                    style={{ width: `${Math.max(a.score_pct, 4)}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Topic Mastery Progression */}
      <div className="bg-white border border-slate-200 rounded-xl p-5">
        <h2 className="text-base font-bold text-slate-900 mb-4">Topic Mastery History</h2>
        {topics.length === 0 ? (
          <div className="text-sm text-slate-500">No topics mapped yet.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                  <th className="py-2 pr-4">Topic</th>
                  <th className="py-2 pr-4">Current Status</th>
                  <th className="py-2 pr-4">Latest Accuracy</th>
                  <th className="py-2">Attempt Progression</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {topics.map((t) => (
                  <tr key={t.topic_id}>
                    <td className="py-3 pr-4 font-semibold text-slate-900">{t.topic_name}</td>
                    <td className="py-3 pr-4">
                      <span
                        className={`px-2 py-0.5 rounded-full text-xs font-bold ${
                          t.status === "Strong"
                            ? "bg-emerald-100 text-emerald-800"
                            : t.status === "Medium"
                            ? "bg-amber-100 text-amber-800"
                            : "bg-rose-100 text-rose-800"
                        }`}
                      >
                        {t.status}
                      </span>
                    </td>
                    <td className="py-3 pr-4 font-medium text-slate-700">
                      {t.tested ? `${t.accuracy_pct}%` : "Untested"}
                    </td>
                    <td className="py-3 text-xs text-slate-600">
                      {t.history?.length > 0 ? (
                        <div className="flex flex-wrap items-center gap-1.5">
                          {t.history.map((h, i) => (
                            <span key={h.attempt_id} className="inline-flex items-center gap-1">
                              <span className="px-2 py-0.5 rounded bg-slate-100 font-medium">
                                #{i + 1}: {h.accuracy_pct}%
                              </span>
                              {i < t.history.length - 1 && <span>&rarr;</span>}
                            </span>
                          ))}
                        </div>
                      ) : (
                        <span className="text-slate-400 inline-flex items-center gap-1">
                          <Clock className="w-3.5 h-3.5" /> Pending first quiz
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
