"use client";

import { useState } from "react";

import type { MemorySummary, Task } from "@/lib/types";
import { MemoryPanel } from "./MemoryPanel";
import { TasksPanel } from "./TasksPanel";
import { IconDatabase, IconList } from "./icons";

interface SidePanelProps {
  tasks: Task[];
  memory: MemorySummary | null;
  onRefreshTasks: () => Promise<void>;
  onRefreshMemory: () => Promise<void>;
}

export function SidePanel({ tasks, memory, onRefreshTasks, onRefreshMemory }: SidePanelProps) {
  const [tab, setTab] = useState<"tasks" | "memory">("tasks");
  const openTasks = tasks.filter((task) => task.status === "todo").length;
  const factCount = memory?.facts.length ?? 0;

  return (
    <section className="panel flex h-[540px] min-h-0 flex-col overflow-hidden min-[880px]:h-full">
      <div className="shrink-0 border-b border-white/[0.06] p-2">
        <div className="segmented w-full" role="tablist" aria-label="Tasks and memory">
          <button
            type="button"
            role="tab"
            aria-selected={tab === "tasks"}
            data-active={tab === "tasks"}
            onClick={() => setTab("tasks")}
            className="!inline-flex items-center justify-center gap-1.5"
          >
            <IconList className="h-3.5 w-3.5" />
            Tasks
            <span className="rounded-full bg-white/[0.06] px-1.5 text-[9px] text-slate-400">{openTasks}</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "memory"}
            data-active={tab === "memory"}
            onClick={() => setTab("memory")}
            className="!inline-flex items-center justify-center gap-1.5"
          >
            <IconDatabase className="h-3.5 w-3.5" />
            Memory
            <span className="rounded-full bg-white/[0.06] px-1.5 text-[9px] text-slate-400">{factCount}</span>
          </button>
        </div>
      </div>

      <div className="scroll-thin min-h-0 flex-1 overflow-y-auto">
        {tab === "tasks" ? (
          <TasksPanel tasks={tasks} onRefresh={onRefreshTasks} />
        ) : memory ? (
          <MemoryPanel memory={memory} onRefresh={onRefreshMemory} />
        ) : (
          <div className="space-y-3 p-4">
            <div className="h-4 w-20 animate-pulse rounded bg-white/[0.05]" />
            <div className="h-9 w-full animate-pulse rounded-xl bg-white/[0.04]" />
            <div className="h-9 w-full animate-pulse rounded-xl bg-white/[0.04]" />
            <div className="h-24 w-full animate-pulse rounded-xl bg-white/[0.03]" />
          </div>
        )}
      </div>
    </section>
  );
}
