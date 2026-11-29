import React, { useEffect, useState } from "react";
import { BookMarked, ChevronDown, ChevronUp, MessageSquareText, Send, ShieldCheck, X } from "lucide-react";
import { apiFetch } from "../api";

export default function TopicChat({ open, onClose, initialTopic }) {
  const [topics, setTopics] = useState([]);
  const [selectedTopic, setSelectedTopic] = useState(initialTopic || "");
  const [input, setInput] = useState("");
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      text: "Ask me about any topic in your uploaded study materials. I retrieve relevant excerpts first and answer strictly from your files with citations.",
      citations: [],
      retrieved_chunks: [],
    },
  ]);
  const [loading, setLoading] = useState(false);
  const [expandedIdx, setExpandedIdx] = useState(null);

  useEffect(() => {
    if (open) {
      apiFetch("/topics")
        .then((res) => setTopics(res.topics || []))
        .catch(() => {});
    }
  }, [open]);

  useEffect(() => {
    if (initialTopic) {
      setSelectedTopic(initialTopic);
      setInput(`Explain the key concepts of ${initialTopic} from my notes.`);
    }
  }, [initialTopic]);

  async function handleSend(e) {
    e.preventDefault();
    const question = input.trim();
    if (!question || loading) return;

    setMessages((prev) => [...prev, { role: "user", text: question }]);
    setInput("");
    setLoading(true);
    try {
      const res = await apiFetch("/chat/explain", {
        method: "POST",
        body: JSON.stringify({
          question,
          topic_name: selectedTopic || null,
        }),
      });
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: res.answer,
          citations: res.citations || [],
          retrieved_chunks: res.retrieved_chunks || [],
          generation_mode: res.generation_mode,
        },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        { role: "assistant", text: `Error: ${err.message}`, citations: [], retrieved_chunks: [] },
      ]);
    } finally {
      setLoading(false);
    }
  }

  if (!open) return null;

  return (
    <aside className="fixed inset-y-0 right-0 w-full sm:w-[400px] bg-white border-l border-slate-200 shadow-2xl z-40 flex flex-col">
      {/* Header */}
      <div className="p-4 border-b border-slate-200 flex items-center justify-between bg-indigo-600 text-white">
        <div className="flex items-center gap-2">
          <MessageSquareText className="w-5 h-5" />
          <div>
            <h2 className="font-bold text-sm">Explain This Topic</h2>
            <p className="text-[11px] text-indigo-100 flex items-center gap-1">
              <ShieldCheck className="w-3 h-3" /> Grounded ONLY in your uploaded notes
            </p>
          </div>
        </div>
        <button onClick={onClose} className="p-1.5 rounded-lg hover:bg-white/15 cursor-pointer">
          <X className="w-4 h-4" />
        </button>
      </div>

      {/* Topic Selector */}
      <div className="p-3 border-b border-slate-200 bg-slate-50">
        <label className="block text-[11px] font-semibold uppercase text-slate-500 mb-1">
          Focus Topic (Optional)
        </label>
        <select
          value={selectedTopic}
          onChange={(e) => setSelectedTopic(e.target.value)}
          className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs bg-white"
        >
          <option value="">All Uploaded Materials</option>
          {topics.map((t) => (
            <option key={t.id} value={t.name}>
              {t.name}
            </option>
          ))}
        </select>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto p-4 space-y-3">
        {messages.map((m, idx) => (
          <div
            key={idx}
            className={`rounded-xl p-3 text-sm ${
              m.role === "user"
                ? "bg-indigo-600 text-white ml-8"
                : "bg-slate-100 text-slate-800 mr-4 border border-slate-200"
            }`}
          >
            <div className="whitespace-pre-wrap leading-relaxed text-xs sm:text-sm">{m.text}</div>

            {m.citations?.length > 0 && (
              <div className="mt-2 pt-2 border-t border-slate-200/80 flex flex-wrap gap-1">
                {m.citations.map((c) => (
                  <span
                    key={c}
                    className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-white border border-slate-200 text-[11px] text-indigo-700 font-medium"
                  >
                    <BookMarked className="w-3 h-3" /> {c}
                  </span>
                ))}
              </div>
            )}

            {m.retrieved_chunks?.length > 0 && (
              <div className="mt-2">
                <button
                  type="button"
                  onClick={() => setExpandedIdx(expandedIdx === idx ? null : idx)}
                  className="text-[11px] font-semibold text-indigo-700 flex items-center gap-1 cursor-pointer"
                >
                  {expandedIdx === idx ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
                  {expandedIdx === idx ? "Hide" : "View"} Stage A Retrieved Sources ({m.retrieved_chunks.length})
                </button>
                {expandedIdx === idx && (
                  <div className="mt-1.5 space-y-1.5">
                    {m.retrieved_chunks.map((rc) => (
                      <div key={rc.chunk_id} className="p-2 rounded bg-white border border-slate-200 text-[11px] text-slate-600">
                        <div className="font-semibold text-slate-800">{rc.citation} (score {rc.score})</div>
                        <div className="mt-0.5">{rc.content}</div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        ))}
        {loading && <div className="text-xs text-slate-500 italic">Retrieving from your notes...</div>}
      </div>

      {/* Input */}
      <form onSubmit={handleSend} className="p-3 border-t border-slate-200 bg-white flex gap-2">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask about a topic in your notes..."
          className="flex-1 px-3 py-2 rounded-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
        />
        <button
          type="submit"
          disabled={loading || !input.trim()}
          className="px-3.5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white cursor-pointer"
        >
          <Send className="w-4 h-4" />
        </button>
      </form>
    </aside>
  );
}
