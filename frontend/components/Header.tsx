"use client";

import { useEffect, useState } from "react";

import type { Status } from "@/lib/types";
import { IconMute, IconVolume } from "./icons";

interface HeaderProps {
  status: Status | null;
  voiceEnabled: boolean;
  onToggleVoice: () => void;
  backendDown: boolean;
}

export function Header({ status, voiceEnabled, onToggleVoice, backendDown }: HeaderProps) {
  const [now, setNow] = useState<Date | null>(null);

  useEffect(() => {
    setNow(new Date());
    const timer = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  const time = now
    ? now.toLocaleTimeString("en-IN", {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
        hour12: false,
      })
    : "--:--:--";
  const date = now
    ? now.toLocaleDateString("en-IN", { weekday: "short", day: "2-digit", month: "short", year: "numeric" })
    : "Loading date";

  const llmLabel = backendDown
    ? "Backend offline"
    : status?.demo_mode
      ? "Demo brain"
      : status?.llm.model
        ? `${status.llm.model} linked`
        : "Connecting…";

  return (
    <header className="flex shrink-0 flex-wrap items-center justify-between gap-3">
      <div className="flex items-center gap-3">
        <div className="relative flex h-11 w-11 items-center justify-center">
          <div className="orb absolute inset-0 rounded-full blur-[6px]" />
          <div className="orb-ring absolute inset-0 animate-ring-pulse rounded-full" />
          <div className="absolute inset-[9px] rounded-full border border-reactor/20" />
          <div className="relative h-2.5 w-2.5 rounded-full bg-reactor shadow-glow-sm" />
        </div>
        <div>
          <h1 className="text-lg font-semibold leading-tight tracking-[0.32em] text-slate-100">
            VEGA
          </h1>
          <p className="text-[11px] leading-tight text-slate-500">
            Bilingual personal agent <span className="text-slate-600">·</span>{" "}
            <span className="font-tamil text-slate-400">English + தமிழ்</span>
          </p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <div className="chip hidden bg-white/[0.04] font-mono text-slate-300 sm:inline-flex">
          <span className="text-reactor">◷</span>
          <span>{time}</span>
          <span className="text-slate-600">·</span>
          <span className="font-sans text-slate-500">{date}</span>
        </div>

        <span
          className={`chip ${backendDown ? "border-red-400/25 text-red-300" : status?.demo_mode ? "border-amberish/25 text-amberish" : "chip-live"}`}
          title={
            status?.demo_mode
              ? "No LLM key configured. Local brain keeps the demo fully functional."
              : "OpenAI-compatible LLM is connected."
          }
        >
          <span
            className={`h-1.5 w-1.5 rounded-full ${backendDown ? "bg-red-400" : status?.demo_mode ? "bg-amberish" : "bg-reactor"}`}
          />
          {llmLabel}
        </span>

        <span className="chip hidden md:inline-flex" title="Keyless web search provider">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-400/80" />
          {backendDown ? "search offline" : (status?.search.provider ?? "search")}
        </span>

        <button
          type="button"
          onClick={onToggleVoice}
          className={`icon-button ${voiceEnabled ? "border-reactor/30 text-reactor-soft" : ""}`}
          title={voiceEnabled ? "Voice replies on — click to mute" : "Voice replies off — click to enable"}
          aria-label={voiceEnabled ? "Mute voice replies" : "Enable voice replies"}
        >
          {voiceEnabled ? <IconVolume className="h-4 w-4" /> : <IconMute className="h-4 w-4" />}
        </button>
      </div>
    </header>
  );
}
