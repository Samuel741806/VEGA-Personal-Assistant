"use client";

import { useCallback, useEffect, useState } from "react";

import { Header } from "@/components/Header";
import { ChatPanel } from "@/components/ChatPanel";
import { ProfileRail } from "@/components/ProfileRail";
import { SidePanel } from "@/components/SidePanel";
import { IconAlert } from "@/components/icons";
import { api, errorMessage } from "@/lib/api";
import { speakBilingual, stopSpeaking } from "@/lib/speech";
import type {
  ChatMessage,
  HistoryMessage,
  LanguageMode,
  MemorySummary,
  Status,
  Task,
} from "@/lib/types";

function historyToMessage(message: HistoryMessage): ChatMessage {
  return {
    id: `hist-${message.id}`,
    role: message.role,
    content: message.content,
    lang: message.lang,
    intent: message.intent,
    createdAt: message.created_at,
  };
}

export default function HomePage() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [memory, setMemory] = useState<MemorySummary | null>(null);
  const [status, setStatus] = useState<Status | null>(null);
  const [busy, setBusy] = useState(false);
  const [backendDown, setBackendDown] = useState(false);
  const [voiceEnabled, setVoiceEnabled] = useState(true);
  const [languageMode, setLanguageMode] = useState<LanguageMode>("auto");
  const [loading, setLoading] = useState(true);

  const refreshTasks = useCallback(async () => {
    try {
      const data = await api.tasks("all");
      setTasks(data.tasks);
    } catch {
      // Keep the current task list if the backend hiccups.
    }
  }, []);

  const refreshMemory = useCallback(async () => {
    try {
      const data = await api.memory();
      setMemory(data);
    } catch {
      // Keep the current memory snapshot.
    }
  }, []);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [statusData, historyData, tasksData, memoryData] = await Promise.all([
        api.status(),
        api.history(),
        api.tasks("all"),
        api.memory(),
      ]);
      setStatus(statusData);
      setMessages(historyData.messages.map(historyToMessage));
      setTasks(tasksData.tasks);
      setMemory(memoryData);
      setBackendDown(false);
    } catch {
      setBackendDown(true);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useEffect(() => {
    const storedVoice = window.localStorage.getItem("vega-voice") ?? window.localStorage.getItem("jarvis-voice");
    if (storedVoice !== null) setVoiceEnabled(storedVoice === "true");
    const storedLanguage =
      window.localStorage.getItem("vega-language") ?? window.localStorage.getItem("jarvis-language");
    if (storedLanguage === "en" || storedLanguage === "ta" || storedLanguage === "auto") {
      setLanguageMode(storedLanguage);
    }
  }, []);

  useEffect(() => {
    window.localStorage.setItem("vega-voice", String(voiceEnabled));
  }, [voiceEnabled]);

  useEffect(() => {
    window.localStorage.setItem("vega-language", languageMode);
  }, [languageMode]);

  const sendMessage = useCallback(
    async (text: string) => {
      const cleaned = text.trim();
      if (!cleaned || busy) return;

      setBusy(true);
      const userMessage: ChatMessage = {
        id: `user-${Date.now()}`,
        role: "user",
        content: cleaned,
        lang: languageMode === "ta" ? "ta" : languageMode === "en" ? "en" : undefined,
        createdAt: new Date().toISOString(),
      };
      setMessages((current) => [...current, userMessage]);

      try {
        const response = await api.chat(cleaned, languageMode);
        const assistantMessage: ChatMessage = {
          id: `assistant-${Date.now()}`,
          role: "assistant",
          content: response.reply,
          lang: response.lang,
          intent: response.intent,
          sources: response.sources,
          createdAt: new Date().toISOString(),
        };
        setMessages((current) => [...current, assistantMessage]);
        setBackendDown(false);

        if (voiceEnabled) speakBilingual(response.reply);

        const actionTypes = new Set(response.actions.map((action) => action.type));
        if (actionTypes.has("task_created") || actionTypes.has("task_updated")) {
          void refreshTasks();
        }
        if (actionTypes.has("profile_updated") || actionTypes.has("fact_added")) {
          void refreshMemory();
        }
      } catch (error) {
        if (error instanceof TypeError) setBackendDown(true);
        const detail = errorMessage(error);
        setMessages((current) => [
          ...current,
          {
            id: `error-${Date.now()}`,
            role: "assistant",
            content: `⚠ ${detail}\n\nMake sure the VEGA backend is running on port 8000, then send that again.`,
            error: true,
            createdAt: new Date().toISOString(),
          },
        ]);
      } finally {
        setBusy(false);
      }
    },
    [busy, languageMode, refreshMemory, refreshTasks, voiceEnabled],
  );

  const analyzeScreen = useCallback(
    async (image: Blob, customQuestion?: string) => {
      const question =
        customQuestion?.trim() ||
        "What's on my screen? Describe the main content and any important text.";
      setBusy(true);
      setMessages((current) => [
        ...current,
        {
          id: `user-screen-${Date.now()}`,
          role: "user",
          content: `🖥 ${question}`,
          createdAt: new Date().toISOString(),
        },
      ]);

      try {
        const response = await api.vision(image, question, languageMode);
        const assistantMessage: ChatMessage = {
          id: `assistant-screen-${Date.now()}`,
          role: "assistant",
          content: response.reply,
          lang: response.lang,
          intent: "vision",
          sources: response.sources,
          createdAt: new Date().toISOString(),
        };
        setMessages((current) => [...current, assistantMessage]);
        setBackendDown(false);
        if (voiceEnabled) speakBilingual(response.reply);
      } catch (error) {
        if (error instanceof TypeError) setBackendDown(true);
        setMessages((current) => [
          ...current,
          {
            id: `error-${Date.now()}`,
            role: "assistant",
            content: `⚠ ${errorMessage(error)}`,
            error: true,
            createdAt: new Date().toISOString(),
          },
        ]);
      } finally {
        setBusy(false);
      }
    },
    [languageMode, voiceEnabled],
  );

  const clearConversation = useCallback(async () => {
    if (!window.confirm("Clear this conversation? Your tasks and memories are kept.")) return;
    try {
      await api.clearHistory();
      setMessages([]);
      stopSpeaking();
    } catch (error) {
      setMessages((current) => [
        ...current,
        {
          id: `error-${Date.now()}`,
          role: "assistant",
          content: `⚠ ${errorMessage(error)}`,
          error: true,
          createdAt: new Date().toISOString(),
        },
      ]);
    }
  }, []);

  function changeLanguage(mode: LanguageMode) {
    setLanguageMode(mode);
    stopSpeaking();
  }

  function toggleVoice() {
    setVoiceEnabled((enabled) => {
      if (enabled) stopSpeaking();
      return !enabled;
    });
  }

  return (
    <main className="mx-auto flex min-h-[100dvh] w-full max-w-[1720px] flex-col gap-3 p-3 sm:p-4 min-[880px]:h-[100dvh] min-[880px]:overflow-hidden">
      <Header status={status} voiceEnabled={voiceEnabled} onToggleVoice={toggleVoice} backendDown={backendDown} />

      {backendDown && (
        <div className="flex shrink-0 flex-wrap items-center gap-3 rounded-xl border border-red-400/20 bg-red-500/[0.06] px-3 py-2.5">
          <IconAlert className="h-4 w-4 shrink-0 text-red-300" />
          <div className="min-w-0 flex-1">
            <p className="text-xs font-medium text-red-200">Backend offline</p>
            <p className="text-[10.5px] leading-relaxed text-red-300/70">
              Start FastAPI on port 8000. From <code className="font-mono">jarvis-tn/backend</code>:{" "}
              <code className="font-mono">.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000 --reload</code>
            </p>
          </div>
          <button type="button" onClick={() => void loadAll()} className="ghost-button">
            {loading ? "Retrying…" : "Retry"}
          </button>
        </div>
      )}

      <div className="grid min-h-0 flex-1 gap-3 min-[880px]:grid-cols-[minmax(0,1fr)_300px] min-[1180px]:grid-cols-[240px_minmax(0,1fr)_320px]">
        <ProfileRail
          memory={memory}
          status={status}
          backendDown={backendDown}
          languageMode={languageMode}
          onLanguageChange={changeLanguage}
          onPrompt={sendMessage}
        />

        <ChatPanel
          messages={messages}
          busy={busy}
          status={status}
          languageMode={languageMode}
          onLanguageChange={changeLanguage}
          onSend={sendMessage}
          onClear={() => void clearConversation()}
          onScreenAnalysis={analyzeScreen}
        />

        <SidePanel
          tasks={tasks}
          memory={memory}
          onRefreshTasks={refreshTasks}
          onRefreshMemory={refreshMemory}
        />
      </div>
    </main>
  );
}
