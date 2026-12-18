"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { api, errorMessage } from "@/lib/api";
import { captureScreenFrame, screenCaptureSupported } from "@/lib/screen";
import type { ChatMessage, LanguageMode, Status } from "@/lib/types";
import { useAudioRecorder, useSpeechRecognition } from "@/lib/speech";
import { MessageBubble } from "./MessageBubble";
import {
  IconMic,
  IconMonitor,
  IconSend,
  IconSparkle,
  IconStop,
  IconTrash,
  IconWave,
} from "./icons";

interface ChatPanelProps {
  messages: ChatMessage[];
  busy: boolean;
  status: Status | null;
  languageMode: LanguageMode;
  onLanguageChange: (mode: LanguageMode) => void;
  onSend: (text: string) => void;
  onClear: () => void;
  onScreenAnalysis: (image: Blob, question?: string) => Promise<void>;
}

const EXAMPLES = [
  {
    label: "Weather",
    hint: "Live Open-Meteo",
    prompt: "இன்று Chennai weather எப்படி இருக்கு?",
  },
  {
    label: "Tomorrow",
    hint: "Tasks + planner",
    prompt: "Tomorrow என்ன tasks இருக்குனு சொல்லு",
  },
  {
    label: "Roadmap",
    hint: "AI Engineer path",
    prompt: "AI Engineer ஆகணும். Give me a roadmap.",
  },
];

function EmptyState({ onPrompt }: { onPrompt: (text: string) => void }) {
  return (
    <div className="flex min-h-full flex-col items-center justify-center px-3 py-4 text-center">
      <div className="relative mb-4 flex h-24 w-24 animate-float-slow items-center justify-center">
        <div className="orb absolute inset-0 rounded-full blur-xl" />
        <div className="orb-ring absolute inset-0 animate-ring-pulse rounded-full opacity-50" />
        <div className="orb-ring absolute inset-4 rounded-full opacity-80" />
        <div className="absolute inset-8 rounded-full border border-reactor/20" />
        <div className="relative flex h-11 w-11 items-center justify-center rounded-full border border-reactor/30 bg-ink-900 shadow-glow">
          <span className="h-2 w-2 rounded-full bg-reactor shadow-glow-sm" />
        </div>
      </div>

      <p className="eyebrow mb-2 text-reactor/70">System online</p>
      <h2 className="font-tamil text-xl font-semibold tracking-tight text-slate-100 sm:text-2xl">
        வணக்கம். <span className="font-sans">I&apos;m VEGA.</span>
      </h2>
      <p className="mt-2 max-w-md text-xs leading-relaxed text-slate-500">
        Ask in English, <span className="font-tamil">தமிழ்</span>, or a natural mix. I&apos;ll mirror your
        language, remember what matters and use live tools when needed.
      </p>

      <div className="mt-3 flex flex-wrap justify-center gap-1.5">
        {["voice input", "persistent memory", "live weather", "screen vision", "safe app control"].map((capability) => (
          <span key={capability} className="chip">
            {capability}
          </span>
        ))}
      </div>

      <div className="mt-5 grid w-full max-w-xl gap-2 sm:grid-cols-3">
        {EXAMPLES.map((example) => (
          <button
            key={example.label}
            type="button"
            onClick={() => onPrompt(example.prompt)}
            className="group rounded-xl border border-white/[0.07] bg-white/[0.025] p-3 text-left transition hover:border-reactor/25 hover:bg-reactor/[0.04]"
          >
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold text-slate-200">{example.label}</span>
              <IconSparkle className="h-3.5 w-3.5 text-slate-600 transition group-hover:text-reactor" />
            </div>
            <p className="mt-1 font-tamil text-[10.5px] leading-relaxed text-slate-500">{example.prompt}</p>
            <p className="mt-1.5 text-[9.5px] uppercase tracking-wider text-slate-700">{example.hint}</p>
          </button>
        ))}
      </div>
    </div>
  );
}

function formatSeconds(total: number): string {
  const minutes = Math.floor(total / 60);
  const seconds = total % 60;
  return `${minutes}:${seconds.toString().padStart(2, "0")}`;
}

function TypingIndicator() {
  return (
    <div className="message-enter flex gap-2.5">
      <div className="relative mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center">
        <div className="orb absolute inset-0 rounded-full opacity-80 blur-[3px]" />
        <div className="orb-ring absolute inset-0 rounded-full" />
      </div>
      <div className="flex items-center gap-1 rounded-2xl rounded-tl-md border border-white/[0.07] bg-white/[0.028] px-4 py-3.5">
        {[0, 1, 2].map((dot) => (
          <span
            key={dot}
            className="h-1.5 w-1.5 animate-dot-breathe rounded-full bg-reactor/70"
            style={{ animationDelay: `${dot * 0.16}s` }}
          />
        ))}
      </div>
    </div>
  );
}

export function ChatPanel({
  messages,
  busy,
  status,
  languageMode,
  onLanguageChange,
  onSend,
  onClear,
  onScreenAnalysis,
}: ChatPanelProps) {
  const [input, setInput] = useState("");
  const [transcribing, setTranscribing] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [toolError, setToolError] = useState("");
  const [screenReady, setScreenReady] = useState(false);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const recognitionLang = languageMode === "ta" ? "ta-IN" : "en-IN";

  const handleFinal = useCallback(
    (text: string) => {
      const cleaned = text.trim();
      if (!cleaned) return;
      onSend(cleaned);
    },
    [onSend],
  );

  const { supported, listening, interim, start, stop } = useSpeechRecognition(recognitionLang, handleFinal);

  const handleWhisperComplete = useCallback(
    async (blob: Blob) => {
      setToolError("");
      setTranscribing(true);
      try {
        const result = await api.transcribe(blob, languageMode);
        const transcript = result.text.trim();
        if (!transcript) {
          setToolError("Whisper returned an empty transcript. Please try again.");
          return;
        }
        setInput((current) => (current.trim() ? `${current.trim()} ${transcript}` : transcript));
        window.setTimeout(() => textareaRef.current?.focus(), 0);
      } catch (error) {
        setToolError(errorMessage(error));
      } finally {
        setTranscribing(false);
      }
    },
    [languageMode],
  );

  const recorder = useAudioRecorder(handleWhisperComplete);
  const whisperReady = Boolean(status?.voice.whisper_ready);
  const visionReady = Boolean(status?.vision.configured);
  const toolBusy = busy || transcribing || analyzing || recorder.recording;
  const inlineError = toolError || recorder.error;

  useEffect(() => {
    setScreenReady(screenCaptureSupported());
  }, []);

  useEffect(() => {
    const element = textareaRef.current;
    if (!element) return;
    element.style.height = "auto";
    element.style.height = `${Math.min(element.scrollHeight, 120)}px`;
    if (!input) element.scrollLeft = 0;
  }, [input]);

  useEffect(() => {
    if (messages.length === 0 && !busy) return;
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages.length, busy]);

  async function analyzeScreen() {
    setToolError("");
    setAnalyzing(true);
    const question = input.trim();
    try {
      const image = await captureScreenFrame();
      if (question) {
        setInput("");
        if (textareaRef.current) textareaRef.current.scrollLeft = 0;
      }
      await onScreenAnalysis(image, question || undefined);
    } catch (error) {
      if (error instanceof DOMException && error.name === "NotAllowedError") {
        setToolError("Screen sharing was cancelled.");
      } else {
        setToolError(errorMessage(error));
      }
    } finally {
      setAnalyzing(false);
    }
  }

  function submit() {
    const text = input.trim();
    if (!text || toolBusy) return;
    setInput("");
    if (textareaRef.current) textareaRef.current.scrollLeft = 0;
    onSend(text);
  }

  function handleKeyDown(event: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      submit();
    }
  }

  const modeLabel =
    languageMode === "auto" ? "Auto mirror" : languageMode === "ta" ? "தமிழ் mode" : "English mode";
  const micLabel = languageMode === "ta" ? "TA-IN" : "EN-IN";

  return (
    <section className="panel flex h-[74dvh] min-h-[540px] flex-col overflow-hidden min-[880px]:h-full">
      <div className="flex shrink-0 items-center justify-between gap-2 border-b border-white/[0.06] px-4 py-3">
        <div className="flex items-center gap-2">
          <span className="relative flex h-2 w-2">
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-40" />
            <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-400" />
          </span>
          <p className="text-xs font-semibold tracking-wide text-slate-300">Conversation</p>
          <span className="chip hidden !px-2 !py-0.5 !text-[9.5px] sm:inline-flex">{messages.length} msg</span>
        </div>

        <div className="flex items-center gap-2">
          <div className="segmented" role="group" aria-label="Reply language">
            {(
              [
                { value: "auto", label: "Auto" },
                { value: "en", label: "EN" },
                { value: "ta", label: "தமிழ்" },
              ] as const
            ).map((option) => (
              <button
                key={option.value}
                type="button"
                data-active={languageMode === option.value}
                onClick={() => onLanguageChange(option.value)}
                title={
                  option.value === "auto"
                    ? "Mirror the language you type"
                    : option.value === "ta"
                      ? "Tamil mic and Tamil-first prompts"
                      : "English mic and English prompts"
                }
                className={`!px-2 ${option.value === "ta" ? "font-tamil" : ""}`}
              >
                {option.label}
              </button>
            ))}
          </div>
          <span className="sr-only">{modeLabel}</span>
          <button
            type="button"
            onClick={onClear}
            disabled={!messages.length}
            className="icon-button"
            title="Clear conversation"
            aria-label="Clear conversation"
          >
            <IconTrash className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      <div className="scroll-thin flex-1 space-y-5 overflow-y-auto px-3 py-4 sm:px-5">
        {messages.length === 0 ? (
          <EmptyState onPrompt={onSend} />
        ) : (
          messages.map((message) => <MessageBubble key={message.id} message={message} />)
        )}
        {busy && <TypingIndicator />}
        <div ref={endRef} />
      </div>

      <div className="shrink-0 border-t border-white/[0.06] bg-ink-950/30 p-2.5 sm:p-3">
        {interim && (
          <div className="mb-2 flex items-center gap-2 rounded-lg border border-reactor/20 bg-reactor/[0.05] px-3 py-2 text-[11px] text-reactor-soft">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-reactor" />
            <span className="font-tamil">{interim}</span>
          </div>
        )}

        {recorder.recording && (
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-red-400/25 bg-red-500/[0.06] px-3 py-2 text-[11px] text-red-200">
            <span className="flex items-center gap-2">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-red-400" />
              Recording mixed voice · {formatSeconds(recorder.seconds)}
            </span>
            <button
              type="button"
              onClick={recorder.stop}
              className="rounded-md border border-red-300/25 px-2 py-0.5 text-[10px] text-red-100 transition hover:border-red-300/50"
            >
              Stop &amp; transcribe
            </button>
          </div>
        )}

        {transcribing && (
          <div className="mb-2 flex items-center gap-2 rounded-lg border border-reactor/20 bg-reactor/[0.05] px-3 py-2 text-[11px] text-reactor-soft">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-reactor" />
            Transcribing with Whisper…
          </div>
        )}

        {analyzing && (
          <div className="mb-2 flex items-center gap-2 rounded-lg border border-reactor/20 bg-reactor/[0.05] px-3 py-2 text-[11px] text-reactor-soft">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-reactor" />
            Reading your screen…
          </div>
        )}

        {inlineError && (
          <div className="mb-2 rounded-lg border border-red-400/20 bg-red-500/[0.05] px-3 py-2 text-[10.5px] leading-relaxed text-red-300">
            {inlineError}
          </div>
        )}

        <div className="flex items-end gap-1.5 rounded-2xl border border-white/[0.09] bg-white/[0.03] p-1.5 transition focus-within:border-reactor/35 focus-within:bg-white/[0.04]">
          <button
            type="button"
            onClick={listening ? stop : start}
            disabled={!supported || (toolBusy && !listening)}
            className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border transition ${
              listening
                ? "mic-live border-reactor/40 bg-reactor text-ink-950"
                : "border-white/[0.08] bg-white/[0.03] text-slate-400 hover:border-reactor/30 hover:text-reactor-soft"
            } disabled:cursor-not-allowed disabled:opacity-40`}
            title={
              !supported
                ? "Speech recognition needs Chrome or Edge"
                : listening
                  ? "Stop listening"
                  : `Speak in ${micLabel}`
            }
            aria-label={listening ? "Stop listening" : "Start voice input"}
          >
            {listening ? <IconStop className="h-4 w-4" /> : <IconMic className="h-4 w-4" />}
          </button>

          <button
            type="button"
            onClick={recorder.recording ? recorder.stop : () => void recorder.start()}
            disabled={!recorder.supported || !whisperReady || busy || transcribing || analyzing || listening}
            className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border transition ${
              recorder.recording
                ? "border-red-400/40 bg-red-500/20 text-red-200"
                : "border-white/[0.08] bg-white/[0.03] text-slate-400 hover:border-reactor/30 hover:text-reactor-soft"
            } disabled:cursor-not-allowed disabled:opacity-40`}
            title={
              !whisperReady
                ? "Mixed Tamil/English Whisper needs OPENAI_API_KEY in backend/.env"
                : !recorder.supported
                  ? "Audio recording is not supported in this browser"
                  : recorder.recording
                    ? "Stop and transcribe"
                    : "Record mixed Tamil + English with Whisper"
            }
            aria-label={recorder.recording ? "Stop Whisper recording" : "Record mixed-language voice"}
          >
            {recorder.recording ? <IconStop className="h-4 w-4" /> : <IconWave className="h-4 w-4" />}
          </button>

          <button
            type="button"
            onClick={() => void analyzeScreen()}
            disabled={!screenReady || !visionReady || toolBusy || listening}
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-white/[0.08] bg-white/[0.03] text-slate-400 transition hover:border-reactor/30 hover:text-reactor-soft disabled:cursor-not-allowed disabled:opacity-40"
            title={
              !visionReady
                ? "Screen vision needs OPENAI_API_KEY in backend/.env"
                : !screenReady
                  ? "Screen capture needs Chrome or Edge on localhost"
                  : "Analyze my screen — type a question first to ask something specific"
            }
            aria-label="Analyze my screen"
          >
            <IconMonitor className="h-4 w-4" />
          </button>

          <textarea
            ref={textareaRef}
            value={input}
            onChange={(event) => setInput(event.target.value)}
            onKeyDown={handleKeyDown}
            rows={1}
            placeholder={
              languageMode === "ta"
                ? "தமிழ்-ல அல்லது English-ல எழுதுங்க…"
                : "Ask VEGA — English, தமிழ், or mixed…"
            }
            className="scroll-thin max-h-[120px] min-h-[40px] flex-1 resize-none bg-transparent px-2 py-2.5 text-sm leading-relaxed text-slate-100 outline-none placeholder:text-slate-600"
          />

          <button
            type="button"
            onClick={submit}
            disabled={!input.trim() || toolBusy}
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-reactor text-ink-950 transition hover:bg-reactor-soft disabled:cursor-not-allowed disabled:bg-white/[0.06] disabled:text-slate-600"
            title="Send message"
            aria-label="Send message"
          >
            <IconSend className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-1.5 flex flex-wrap items-center justify-between gap-1 px-1 text-[9.5px] text-slate-600">
          <span>
            {supported
              ? listening
                ? `Listening in ${micLabel}…`
                : `Mic ${micLabel} · ${status?.voice.whisper_ready ? "Whisper ready" : "browser STT"}${
                    status?.vision.configured ? " · Vision ready" : ""
                  }`
              : "Voice input needs Chrome/Edge — typing works everywhere"}
          </span>
          <span>Enter to send · Shift+Enter for a new line</span>
        </div>
      </div>
    </section>
  );
}
