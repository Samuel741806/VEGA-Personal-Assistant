"use client";

import { useEffect, useRef, useState } from "react";

import { api, errorMessage } from "@/lib/api";
import type { MemorySummary } from "@/lib/types";
import { IconDatabase, IconPlus, IconTrash } from "./icons";

interface MemoryPanelProps {
  memory: MemorySummary;
  onRefresh: () => Promise<void>;
}

export function MemoryPanel({ memory, onRefresh }: MemoryPanelProps) {
  const [name, setName] = useState(memory.profile.name);
  const [goal, setGoal] = useState(memory.profile.goal);
  const [city, setCity] = useState(memory.profile.city);
  const [factText, setFactText] = useState("");
  const [savingProfile, setSavingProfile] = useState(false);
  const [savingFact, setSavingFact] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");
  const timerRef = useRef<number | null>(null);

  useEffect(() => {
    setName(memory.profile.name);
    setGoal(memory.profile.goal);
    setCity(memory.profile.city);
  }, [memory.profile.name, memory.profile.goal, memory.profile.city]);

  useEffect(() => {
    return () => {
      if (timerRef.current) window.clearTimeout(timerRef.current);
    };
  }, []);

  async function saveProfile(event: React.FormEvent) {
    event.preventDefault();
    setSavingProfile(true);
    setError("");
    try {
      await api.saveProfile({ name, goal, city });
      await onRefresh();
      setSaved(true);
      if (timerRef.current) window.clearTimeout(timerRef.current);
      timerRef.current = window.setTimeout(() => setSaved(false), 2000);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSavingProfile(false);
    }
  }

  async function addFact(event: React.FormEvent) {
    event.preventDefault();
    const cleaned = factText.trim();
    if (cleaned.length < 3) return;
    setSavingFact(true);
    setError("");
    try {
      await api.addFact(cleaned);
      setFactText("");
      await onRefresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSavingFact(false);
    }
  }

  async function removeFact(id: number) {
    setError("");
    try {
      await api.deleteFact(id);
      await onRefresh();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <div className="space-y-4 p-3">
      <form onSubmit={saveProfile} className="space-y-2.5">
        <div className="flex items-center justify-between">
          <p className="text-[10px] uppercase tracking-[0.2em] text-slate-600">Profile</p>
          <span className="inline-flex items-center gap-1 text-[9.5px] text-slate-600">
            <IconDatabase className="h-3 w-3" /> SQLite
          </span>
        </div>

        <div className="grid grid-cols-2 gap-2">
          <label className="block">
            <span className="mb-1 block text-[9.5px] text-slate-600">Name</span>
            <input
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="Karthik"
              className="field !py-2 !text-[11px]"
              maxLength={80}
            />
          </label>
          <label className="block">
            <span className="mb-1 block text-[9.5px] text-slate-600">Default city</span>
            <input
              value={city}
              onChange={(event) => setCity(event.target.value)}
              placeholder="Chennai"
              className="field !py-2 !text-[11px]"
              maxLength={80}
            />
          </label>
        </div>

        <label className="block">
          <span className="mb-1 block text-[9.5px] text-slate-600">Goal</span>
          <input
            value={goal}
            onChange={(event) => setGoal(event.target.value)}
            placeholder="Become an AI Engineer"
            className="field !py-2 !text-[11px]"
            maxLength={160}
          />
        </label>

        <button type="submit" disabled={savingProfile} className="ghost-button w-full !text-[10.5px]">
          {savingProfile ? "Saving…" : saved ? "Saved ✓" : "Save profile"}
        </button>
      </form>

      <div className="border-t border-white/[0.06] pt-3">
        <div className="mb-2 flex items-center justify-between">
          <p className="text-[10px] uppercase tracking-[0.2em] text-slate-600">
            Memories · {memory.facts.length}
          </p>
          <span className="chip !px-2 !py-0.5 !text-[9px]">persistent</span>
        </div>

        <form onSubmit={addFact} className="mb-2 flex gap-1.5">
          <input
            value={factText}
            onChange={(event) => setFactText(event.target.value)}
            placeholder="Remember that…"
            className="field !py-2 !text-[11px]"
            maxLength={500}
          />
          <button
            type="submit"
            disabled={savingFact || factText.trim().length < 3}
            className="icon-button shrink-0"
            title="Add memory"
            aria-label="Add memory"
          >
            <IconPlus className="h-4 w-4" />
          </button>
        </form>

        {error && <p className="mb-2 rounded-lg border border-red-400/20 bg-red-500/[0.05] px-2 py-1.5 text-[10px] text-red-300">{error}</p>}

        {memory.facts.length === 0 ? (
          <div className="rounded-xl border border-dashed border-white/[0.08] px-3 py-5 text-center">
            <p className="text-[11px] text-slate-400">Nothing remembered yet</p>
            <p className="mt-1 text-[9.5px] leading-relaxed text-slate-600">
              Say “My name is Karthik” or “Remember that I&apos;m preparing for placements”.
            </p>
          </div>
        ) : (
          <div className="space-y-1.5">
            {memory.facts.map((fact) => (
              <div
                key={fact.id}
                className="group flex items-start gap-2 rounded-lg border border-white/[0.05] bg-white/[0.015] px-2.5 py-2"
              >
                <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-reactor/50" />
                <p className="min-w-0 flex-1 break-words text-[10.5px] leading-relaxed text-slate-400">
                  {fact.text}
                </p>
                <button
                  type="button"
                  onClick={() => removeFact(fact.id)}
                  className="shrink-0 text-slate-700 transition hover:text-red-300 sm:opacity-0 sm:group-hover:opacity-100"
                  title="Forget this"
                  aria-label="Forget this memory"
                >
                  <IconTrash className="h-3 w-3" />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      <p className="text-[9.5px] leading-relaxed text-slate-700">
        Stored locally in <code className="font-mono text-slate-500">backend/data/vega.sqlite</code>. Nothing leaves
        this machine except search/weather requests and optional LLM calls.
      </p>
    </div>
  );
}
