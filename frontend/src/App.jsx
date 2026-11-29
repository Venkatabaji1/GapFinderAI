import React, { useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  CalendarClock,
  ClipboardList,
  FolderUp,
  LogOut,
  MessageSquareText,
  Stethoscope,
} from "lucide-react";
import { apiFetch, getToken, setToken } from "./api";
import Login from "./pages/Login.jsx";
import GapReport from "./pages/GapReport.jsx";
import Upload from "./pages/Upload.jsx";
import Quiz from "./pages/Quiz.jsx";
import RevisionPlan from "./pages/RevisionPlan.jsx";
import Dashboard from "./pages/Dashboard.jsx";
import TopicChat from "./components/TopicChat.jsx";

const NAV_ITEMS = [
  { id: "gap", label: "Gap Report", icon: Activity },
  { id: "upload", label: "Upload & Topics", icon: FolderUp },
  { id: "quiz", label: "Diagnostic Quiz", icon: ClipboardList },
  { id: "plan", label: "Revision Plan", icon: CalendarClock },
  { id: "dashboard", label: "Progress", icon: BarChart3 },
];

export default function App() {
  const [user, setUser] = useState(null);
  const [checkingAuth, setCheckingAuth] = useState(true);
  const [activeTab, setActiveTab] = useState("gap");
  const [preselectedTopics, setPreselectedTopics] = useState(null);
  const [chatOpen, setChatOpen] = useState(false);
  const [chatTopic, setChatTopic] = useState("");
  const [aiMode, setAiMode] = useState("offline_grounded");

  useEffect(() => {
    apiFetch("/health")
      .then((h) => setAiMode(h.ai_mode || "offline_grounded"))
      .catch(() => {});

    const tok = getToken();
    if (!tok) {
      setCheckingAuth(false);
      return;
    }
    apiFetch("/auth/me")
      .then(async (u) => {
        setUser(u);
        const m = await apiFetch("/materials").catch(() => ({ documents: [] }));
        if ((m.documents || []).length === 0) {
          setActiveTab("upload");
        }
      })
      .catch(() => setToken(""))
      .finally(() => setCheckingAuth(false));
  }, []);

  function handleLogout() {
    setToken("");
    setUser(null);
    setActiveTab("gap");
  }

  function handleStartQuiz(topicIds) {
    setPreselectedTopics(topicIds);
    setActiveTab("quiz");
  }

  function handleExplainTopic(topicName) {
    setChatTopic(topicName);
    setChatOpen(true);
  }

  if (checkingAuth) {
    return (
      <div className="min-h-screen flex items-center justify-center text-slate-500 text-sm">
        Loading GapFinder AI...
      </div>
    );
  }

  async function handleLoginSuccess(u) {
    setUser(u);
    try {
      const m = await apiFetch("/materials");
      setActiveTab((m.documents || []).length === 0 ? "upload" : "gap");
    } catch {
      setActiveTab("upload");
    }
  }

  if (!user) {
    return <Login onLogin={handleLoginSuccess} />;
  }

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col">
      {/* Top Navbar */}
      <header className="bg-white border-b border-slate-200 sticky top-0 z-30">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-2.5">
            <div className="p-2 rounded-xl bg-indigo-600 text-white">
              <Stethoscope className="w-5 h-5" />
            </div>
            <div>
              <span className="font-bold text-slate-900 tracking-tight">GapFinder AI</span>
              <span className="hidden sm:inline-block ml-2 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-slate-100 text-slate-600">
                {aiMode === "gemini" ? "Gemini RAG" : "Grounded Local RAG"}
              </span>
            </div>
          </div>

          <nav className="hidden md:flex items-center gap-1">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => setActiveTab(item.id)}
                  className={`px-3 py-2 rounded-lg text-sm font-semibold flex items-center gap-1.5 transition cursor-pointer ${
                    active
                      ? "bg-indigo-50 text-indigo-700"
                      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  {item.label}
                </button>
              );
            })}
          </nav>

          <div className="flex items-center gap-2">
            <button
              onClick={() => setChatOpen(true)}
              className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs sm:text-sm font-semibold flex items-center gap-1.5 cursor-pointer"
            >
              <MessageSquareText className="w-4 h-4" />
              <span className="hidden sm:inline">Explain Topic</span>
            </button>

            <div className="hidden sm:block text-right pl-2 border-l border-slate-200">
              <div className="text-xs font-semibold text-slate-800">{user.name}</div>
              <div className="text-[11px] text-slate-500">{user.email}</div>
            </div>

            <button
              onClick={handleLogout}
              title="Sign out"
              className="p-2 rounded-lg text-slate-500 hover:text-rose-600 hover:bg-rose-50 cursor-pointer"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Mobile Nav */}
        <div className="md:hidden border-t border-slate-100 px-2 py-1.5 flex overflow-x-auto gap-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setActiveTab(item.id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 shrink-0 ${
                  active ? "bg-indigo-50 text-indigo-700" : "text-slate-600"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                {item.label}
              </button>
            );
          })}
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-6">
        {activeTab === "gap" && (
          <GapReport
            onStartQuiz={handleStartQuiz}
            onExplainTopic={handleExplainTopic}
            onNavigate={setActiveTab}
          />
        )}
        {activeTab === "upload" && <Upload onNavigate={setActiveTab} />}
        {activeTab === "quiz" && (
          <Quiz
            preselectedTopicIds={preselectedTopics}
            clearPreselectedTopics={() => setPreselectedTopics(null)}
            onNavigate={setActiveTab}
          />
        )}
        {activeTab === "plan" && <RevisionPlan onStartQuiz={handleStartQuiz} />}
        {activeTab === "dashboard" && <Dashboard onNavigate={setActiveTab} />}
      </main>

      {/* Grounded Chat Drawer */}
      <TopicChat
        open={chatOpen}
        onClose={() => setChatOpen(false)}
        initialTopic={chatTopic}
      />
    </div>
  );
}

