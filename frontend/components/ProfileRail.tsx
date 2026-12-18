"use client";

import type { LanguageMode, MemorySummary, Status } from "@/lib/types";
import {
  IconArrowUpRight,
  IconCloud,
  IconDatabase,
  IconGlobe,
  IconList,
  IconMonitor,
  IconSparkle,
} from "./icons";

interface ProfileRailProps {
  memory: MemorySummary | null;
  status: Status | null;
  backendDown: boolean;
  languageMode: LanguageMode;
  onLanguageChange: (mode: LanguageMode) => void;
  onPrompt: (text: string) => void;
}

const PROMPTS: Record<LanguageMode, string[]> = {
  auto: [
    "இன்று Chennai weather எப்படி இருக்கு?",
    "Tomorrow என்ன tasks இருக்குனு சொல்லு",
    "AI Engineer ஆகணும். Give me a roadmap.",
    "Latest AI news சொல்லு",
  ],
  en: [
    "What's the weather in Chennai today?",
    "What tasks do I have tomorrow?",
    "Give me an AI Engineer roadmap",
    "Latest AI news and sources",
  ],
  ta: [
    "இன்று சென்னை வானிலை எப்படி?",
    "நாளை என்ன tasks இருக்கு?",
    "AI Engineer ஆகணும். Roadmap சொல்லு",
    "சமீபத்திய AI செய்திகள் சொல்லு",
  ],
};

export function ProfileRail({
  memory,
  status,
  backendDown,
  languageMode,
  onLanguageChange,
  onPrompt,
}: ProfileRailProps) {
  const profile = memory?.profile;
  const name = profile?.name?.trim() || "Guest operator";
  const initial = profile?.name?.trim()?.charAt(0)?.toUpperCase() || "V";

  const tools = [
    {
      icon: IconCloud,
      label: "Weather",
      value: backendDown ? "offline" : "Open-Meteo · live",
    },
    {
      icon: IconList,
      label: "Planner",
      value: "tasks in SQLite",
    },
    {
      icon: IconDatabase,
      label: "Memory",
      value: `${memory?.stats.facts ?? 0} facts stored`,
    },
    {
      icon: IconGlobe,
      label: "Research",
      value: backendDown ? "offline" : `${status?.search.provider ?? "web"} search`,
    },
    {
      icon: IconMonitor,
      label: "Vision",
      value: backendDown ? "offline" : status?.vision.configured ? "screen reading" : "needs API key",
    },
  ];

  return (
    <aside className="panel scroll-thin hidden h-full min-h-0 flex-col gap-5 overflow-y-auto p-4 min-[1180px]:flex">
      <div>
        <p className="eyebrow mb-3">Operator</p>
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl border border-reactor/20 bg-reactor/[0.07] text-base font-semibold text-reactor-soft">
            {initial}
          </div>
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold text-slate-100">{name}</p>
            <p className="truncate text-[11px] text-slate-500">
              {profile?.city ? `${profile.city}, India` : "Chennai, India"}
            </p>
          </div>
        </div>
        <div className="mt-3 rounded-xl border border-white/[0.06] bg-white/[0.025] px-3 py-2.5">
          <p className="text-[10px] uppercase tracking-[0.18em] text-slate-600">Current mission</p>
          <p className="mt-1 text-xs leading-relaxed text-slate-300">
            {profile?.goal || "Set a goal in the Memory panel — I'll tailor roadmaps around it."}
          </p>
        </div>
      </div>

      <div>
        <p className="eyebrow mb-2">Conversation language</p>
        <div className="segmented" role="group" aria-label="Language mode">
          {(
            [
              { value: "auto", label: "Auto" },
              { value: "en", label: "English" },
              { value: "ta", label: "தமிழ்" },
            ] as const
          ).map((option) => (
            <button
              key={option.value}
              type="button"
              data-active={languageMode === option.value}
              onClick={() => onLanguageChange(option.value)}
              className={option.value === "ta" ? "font-tamil" : ""}
            >
              {option.label}
            </button>
          ))}
        </div>
        <p className="mt-2 text-[10px] leading-relaxed text-slate-600">
          Auto mirrors your mix. தமிழ் also sets the microphone to Tamil.
        </p>
      </div>

      <div className="flex-1">
        <div className="mb-2 flex items-center gap-1.5">
          <IconSparkle className="h-3.5 w-3.5 text-reactor/70" />
          <p className="eyebrow !mb-0">Try asking</p>
        </div>
        <div className="space-y-2">
          {PROMPTS[languageMode].map((prompt) => (
            <button
              key={prompt}
              type="button"
              onClick={() => onPrompt(prompt)}
              className="prompt-button group flex items-start justify-between gap-2"
            >
              <span className={/[அ-ஹ]/.test(prompt) ? "font-tamil" : ""}>{prompt}</span>
              <IconArrowUpRight className="mt-0.5 h-3 w-3 shrink-0 text-slate-600 transition group-hover:text-reactor" />
            </button>
          ))}
        </div>
      </div>

      <div>
        <p className="eyebrow mb-2">Toolkit</p>
        <div className="space-y-2">
          {tools.map((tool) => (
            <div key={tool.label} className="flex items-center gap-2.5">
              <div className="flex h-7 w-7 items-center justify-center rounded-lg border border-white/[0.06] bg-white/[0.02] text-slate-500">
                <tool.icon className="h-3.5 w-3.5" />
              </div>
              <div className="min-w-0 flex-1">
                <p className="text-[11px] text-slate-300">{tool.label}</p>
                <p className="truncate text-[10px] text-slate-600">{tool.value}</p>
              </div>
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400/70" />
            </div>
          ))}
        </div>
      </div>

      <div className="border-t border-white/[0.06] pt-3 text-[10px] leading-relaxed text-slate-600">
        <p className="font-medium text-slate-500">VEGA · v0.2.0</p>
        <p>Final-year build · voice, vision & tools</p>
      </div>
    </aside>
  );
}
