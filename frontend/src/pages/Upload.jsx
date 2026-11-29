import React, { useEffect, useState } from "react";
import {
  BookOpen,
  FileText,
  Layers,
  Trash2,
  Upload as UploadIcon,
  RefreshCw,
  ChevronDown,
  ChevronUp,
} from "lucide-react";
import { apiFetch } from "../api";

const DOC_TYPES = [
  { id: "syllabus", label: "Syllabus", desc: "List of units, topics & subtopics" },
  { id: "notes", label: "Textbook / Notes", desc: "Chapters, study guides & lecture notes" },
  { id: "past_paper", label: "Past Exam Papers", desc: "Previous year questions for weightage" },
];

export default function Upload({ onNavigate }) {
  const [docs, setDocs] = useState([]);
  const [topics, setTopics] = useState([]);
  const [docType, setDocType] = useState("notes");
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [expandedTopic, setExpandedTopic] = useState(null);

  async function refreshAll() {
    try {
      const [mRes, tRes] = await Promise.all([apiFetch("/materials"), apiFetch("/topics")]);
      setDocs(mRes.documents || []);
      setTopics(tRes.topics || []);
    } catch (err) {
      setError(err.message);
    }
  }

  useEffect(() => {
    refreshAll();
  }, []);

  async function handleUpload(e) {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const fd = new FormData();
      fd.append("doc_type", docType);
      fd.append("file", file);
      const res = await apiFetch("/materials/upload", { method: "POST", body: fd });
      setMessage(
        `Uploaded "${res.document.filename}" (${res.document.page_count} page(s), ${res.document.chunk_count} indexed chunks).`
      );
      setFile(null);
      await refreshAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleRebuildTopics() {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const res = await apiFetch("/topics/build", { method: "POST" });
      setTopics(res.topics || []);
      setMessage(
        `Built Topic Map with ${res.topics.length} syllabus topics and linked past-paper frequencies (${res.generation_mode}).`
      );
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleDelete(id) {
    setBusy(true);
    setError("");
    try {
      await apiFetch(`/materials/${id}`, { method: "DELETE" });
      await refreshAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Study Materials &amp; Topic Map</h1>
          <p className="text-sm text-slate-600 mt-1">
            Upload your syllabus, notes, and past papers (.pdf or .txt), then build the topic weightage map.
          </p>
        </div>
      </div>

      {message && (
        <div className="p-3.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm">
          {message}
        </div>
      )}
      {error && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm">
          {error}
        </div>
      )}

      {/* Upload Form + File List */}
      <div className="grid lg:grid-cols-5 gap-6">
        <form
          onSubmit={handleUpload}
          className="lg:col-span-2 bg-white border border-slate-200 rounded-xl p-5 space-y-4"
        >
          <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
            <UploadIcon className="w-4 h-4 text-indigo-600" />
            Upload Document
          </h2>

          <div className="space-y-2">
            <label className="text-xs font-semibold uppercase text-slate-500">Document Category</label>
            <div className="grid grid-cols-1 gap-2">
              {DOC_TYPES.map((dt) => (
                <button
                  type="button"
                  key={dt.id}
                  onClick={() => setDocType(dt.id)}
                  className={`text-left px-3.5 py-2.5 rounded-lg border text-sm transition cursor-pointer ${
                    docType === dt.id
                      ? "border-indigo-500 bg-indigo-50 text-indigo-900"
                      : "border-slate-200 hover:bg-slate-50 text-slate-700"
                  }`}
                >
                  <div className="font-semibold">{dt.label}</div>
                  <div className="text-xs text-slate-500">{dt.desc}</div>
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold uppercase text-slate-500 mb-1.5">
              Select PDF or Text File
            </label>
            <input
              type="file"
              accept=".pdf,.txt,.md"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="block w-full text-sm text-slate-600 file:mr-3 file:py-2 file:px-3 file:rounded-lg file:border-0 file:bg-slate-100 file:text-slate-700 file:font-semibold hover:file:bg-slate-200"
            />
          </div>

          <button
            type="submit"
            disabled={!file || busy}
            className="w-full py-2.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-sm font-semibold cursor-pointer"
          >
            {busy ? "Processing & Indexing..." : "Upload & Index Chunks"}
          </button>
        </form>

        <div className="lg:col-span-3 bg-white border border-slate-200 rounded-xl p-5 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
                <FileText className="w-4 h-4 text-indigo-600" />
                Indexed Materials ({docs.length})
              </h2>
              <button
                onClick={handleRebuildTopics}
                disabled={busy || docs.length === 0}
                className="px-3.5 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 disabled:opacity-50 text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                Build / Refresh Topic Map
              </button>
            </div>

            {docs.length === 0 ? (
              <div className="py-10 text-center text-sm text-slate-500">
                No documents uploaded yet. Upload your syllabus, study notes, and past papers using the panel on the left.
              </div>
            ) : (
              <div className="space-y-2.5">
                {docs.map((doc) => (
                  <div
                    key={doc.id}
                    className="flex items-center justify-between p-3 rounded-lg border border-slate-200 bg-slate-50/60"
                  >
                    <div>
                      <div className="font-semibold text-sm text-slate-900">{doc.filename}</div>
                      <div className="text-xs text-slate-500 mt-0.5">
                        <span className="uppercase font-semibold text-indigo-700 mr-2">
                          {doc.doc_type.replace("_", " ")}
                        </span>
                        {doc.page_count} page(s) · {doc.chunk_count} vector chunks
                      </div>
                    </div>
                    <button
                      onClick={() => handleDelete(doc.id)}
                      className="p-2 text-slate-400 hover:text-rose-600 rounded-lg cursor-pointer"
                      title="Remove document"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="mt-4 pt-3 border-t border-slate-100 text-xs text-slate-500 flex items-center justify-between">
            <span>Chunks store filename, page number, and section heading for exact citations.</span>
            {topics.length > 0 && (
              <button
                onClick={() => onNavigate("quiz")}
                className="text-indigo-600 font-semibold hover:underline cursor-pointer"
              >
                Proceed to Diagnostic Quiz &rarr;
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Extracted Topic Map */}
      <div className="bg-white border border-slate-200 rounded-xl p-5">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
              <Layers className="w-4 h-4 text-indigo-600" />
              Syllabus Topic Map &amp; Exam Weightage ({topics.length} Topics)
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Topics extracted from your syllabus and linked with past-paper questions to measure exam importance.
            </p>
          </div>
        </div>

        {topics.length === 0 ? (
          <div className="py-8 text-center text-sm text-slate-500">
            No topics yet. Upload your syllabus or study notes above.
          </div>
        ) : (
          <div className="grid md:grid-cols-2 gap-3">
            {topics.map((t) => {
              const isOpen = expandedTopic === t.id;
              async function handleDelete(id) {
    setBusy(true);
    setError("");
    try {
      await apiFetch(`/materials/${id}`, { method: "DELETE" });
      await refreshAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
                <div key={t.id} className="border border-slate-200 rounded-xl p-4 bg-slate-50/40">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h3 className="font-bold text-slate-900 text-sm flex items-center gap-2">
                        <BookOpen className="w-4 h-4 text-indigo-600 shrink-0" />
                        {t.name}
                      </h3>
                      {t.description && (
                        <p className="text-xs text-slate-600 mt-1">{t.description}</p>
                      )}
                    </div>
                    <span className="shrink-0 px-2 py-0.5 rounded-full bg-indigo-100 text-indigo-800 text-xs font-semibold">
                      {t.past_paper_frequency} Past Qs
                    </span>
                  </div>

                  {t.subtopics?.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 mt-3">
                      {t.subtopics.map((s) => (
                        <span key={s} className="px-2 py-0.5 rounded bg-white border border-slate-200 text-xs text-slate-600">
                          {s}
                        </span>
                      ))}
                    </div>
                  )}

                  {t.matched_questions?.length > 0 && (
                    <div className="mt-3 pt-2 border-t border-slate-200">
                      <button
                        type="button"
                        onClick={() => setExpandedTopic(isOpen ? null : t.id)}
                        className="text-xs font-semibold text-indigo-600 flex items-center gap-1 cursor-pointer"
                      >
                        {isOpen ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                        {isOpen ? "Hide" : "Show"} {t.matched_questions.length} Linked Past-Paper Question(s)
                      </button>
                      {isOpen && (
                        <ul className="mt-2 space-y-1.5 text-xs text-slate-700">
                          {t.matched_questions.map((mq, idx) => (
                            <li key={idx} className="bg-white p-2 rounded border border-slate-200">
                              <div>{mq.question}</div>
                              <div className="text-[11px] text-slate-400 mt-0.5">{mq.citation}</div>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
