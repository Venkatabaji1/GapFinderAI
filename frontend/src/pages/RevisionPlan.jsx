import React, { useEffect, useState } from "react";
import { CalendarClock, BookOpen, RefreshCw, Sparkles, Play } from "lucide-react";
import { apiFetch } from "../api";

const BADGE_CLASSES = {
  Weak: "bg-rose-100 text-rose-800 border-rose-200",
  Medium: "bg-amber-100 text-amber-800 border-amber-200",
  Strong: "bg-emerald-100 text-emerald-800 border-emerald-200",
};

export default function RevisionPlan({ onStartQuiz }) {
  const [plan, setPlan] = useState(null);
  const [days, setDays] = useState(5);
  const [hours, setHours] = useState(2);
  const [loading, setLoading] = useState(true);
  const [updating, setUpdating] = useState(false);
  const [error, setError] = useState("");

  async function loadPlan() {
    setLoading(true);
    setError("");
    try {
      const data = await apiFetch("/revision-plan");
      setPlan(data);
      setDays(data.days_available || 5);
      setHours(data.hours_per_day || 2);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadPlan();
  }, []);

  async function handleUpdatePlan(e) {
    e.preventDefault();
    setUpdating(true);
    setError("");
    try {
      const data = await apiFetch("/revision-plan", {
        method: "POST",
        body: JSON.stringify({ days_available: Number(days), hours_per_day: Number(hours) }),
      });
      setPlan(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setUpdating(false);
    }
  }

  if (loading) {
    return <div className="p-8 text-sm text-slate-500">Building adaptive revision plan...</div>;
  }

  const prioritized = plan?.prioritized_topics || [];
  const schedule = plan?.schedule || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Adaptive Revision Plan</h1>
        <p className="text-sm text-slate-600 mt-1">
          Prioritized by <code className="bg-slate-200/70 px-1.5 py-0.5 rounded text-xs">Priority = (1 - Accuracy) × (1 + 0.25 × Exam Frequency)</code> and tailored to your available time. Updates automatically as your quiz scores improve.
        </p>
      </div>

      {error && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm">
          {error}
        </div>
      )}

      {/* Time Budget Controls */}
      <form
        onSubmit={handleUpdatePlan}
        className="bg-white border border-slate-200 rounded-xl p-5 flex flex-wrap items-end gap-4"
      >
        <div>
          <label className="block text-xs font-semibold uppercase text-slate-500 mb-1">
            Days Until Exam
          </label>
          <input
            type="number"
            min={1}
            max={30}
            value={days}
            onChange={(e) => setDays(e.target.value)}
            className="w-32 px-3 py-2 rounded-lg border border-slate-300 text-sm"
          />
        </div>
        <div>
          <label className="block text-xs font-semibold uppercase text-slate-500 mb-1">
            Hours / Day
          </label>
          <input
            type="number"
            min={0.5}
            max={12}
            step={0.5}
            value={hours}
            onChange={(e) => setHours(e.target.value)}
            className="w-32 px-3 py-2 rounded-lg border border-slate-300 text-sm"
          />
        </div>
        <button
          type="submit"
          disabled={updating}
          className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold flex items-center gap-2 cursor-pointer"
        >
          <RefreshCw className="w-4 h-4" />
          {updating ? "Recalculating..." : "Regenerate Plan"}
        </button>

        <div className="ml-auto text-sm text-slate-600">
          Total Study Budget: <strong className="text-slate-900">{plan?.total_hours || 0} hrs</strong>
        </div>
      </form>

      {/* Priority Order Bar */}
      {prioritized.length > 0 && (
        <div className="bg-white border border-slate-200 rounded-xl p-5">
          <h2 className="text-sm font-bold uppercase tracking-wide text-slate-700 mb-3">
            Topic Priority Ranking &amp; Time Allocation
          </h2>
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {prioritized.map((item, idx) => (
              <div key={item.topic_id} className="p-3 rounded-lg border border-slate-200 bg-slate-50/70">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-bold text-slate-500">#{idx + 1} PRIORITY</span>
                  <span className={`px-2 py-0.5 rounded-full text-[11px] font-bold border ${BADGE_CLASSES[item.status]}`}>
                    {item.status} ({item.tested ? `${item.accuracy_pct}%` : "Untested"})
                  </span>
                </div>
                <div className="font-bold text-sm text-slate-900 mt-1">{item.topic_name}</div>
                <div className="text-xs text-slate-500 mt-1 flex items-center justify-between">
                  <span>Score: {item.priority_score} · {item.past_paper_frequency}× Past</span>
                  <span className="font-semibold text-indigo-700">{item.allocated_hours} hrs</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Day-by-Day Schedule */}
      {schedule.length === 0 ? (
        <div className="bg-white border border-dashed border-slate-300 rounded-xl p-10 text-center text-sm text-slate-500">
          Upload your syllabus and notes first to build your personalized revision schedule.
        </div>
      ) : (
        <div className="space-y-4">
          {schedule.map((day) => (
            <div key={day.day} className="bg-white border border-slate-200 rounded-xl p-5">
              <div className="flex items-center justify-between border-b border-slate-100 pb-3 mb-3">
                <div className="flex items-center gap-2">
                  <CalendarClock className="w-5 h-5 text-indigo-600" />
                  <h3 className="font-bold text-slate-900">{day.label}</h3>
                </div>
                <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-slate-100 text-slate-700">
                  {day.hours_planned} hrs planned
                </span>
              </div>

              {day.sessions.length === 0 ? (
                <p className="text-xs text-slate-500">Buffer / Mock Exam Review Day</p>
              ) : (
                <div className="space-y-2.5">
                  {day.sessions.map((sess, i) => (
                    <div
                      key={`${day.day}_${sess.topic_id}_${i}`}
                      className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-3.5 rounded-lg border border-slate-200 bg-slate-50/50"
                    >
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className={`px-2 py-0.5 rounded-full text-[11px] font-bold border ${BADGE_CLASSES[sess.status]}`}>
                            {sess.status}
                          </span>
                          <span className="font-bold text-sm text-slate-900">{sess.topic_name}</span>
                          <span className="text-xs font-semibold text-indigo-700">({sess.hours} hrs)</span>
                        </div>
                        <p className="text-xs text-slate-600">{sess.action}</p>
                        {sess.citations?.length > 0 && (
                          <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-slate-500">
                            <BookOpen className="w-3 h-3 text-indigo-500" />
                            <span>Study from: {sess.citations.join(" · ")}</span>
                          </div>
                        )}
                      </div>

                      <button
                        type="button"
                        onClick={() => onStartQuiz([sess.topic_id])}
                        className="shrink-0 px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer self-start sm:self-center"
                      >
                        <Play className="w-3 h-3" />
                        Re-test Topic
                      </button>
                    </div>
                  ))}
                </div>
              )}

              {day.retest_tip && (
                <div className="mt-3 p-3 rounded-lg bg-indigo-50 border border-indigo-200 text-xs text-indigo-800 flex items-center gap-2">
                  <Sparkles className="w-4 h-4 shrink-0 text-indigo-600" />
                  <span>{day.retest_tip}</span>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
