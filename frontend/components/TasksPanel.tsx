"use client";

import { useState } from "react";

import { api, errorMessage } from "@/lib/api";
import type { Task } from "@/lib/types";
import { IconCheck, IconChevronDown, IconClock, IconPlus, IconTrash } from "./icons";

interface TasksPanelProps {
  tasks: Task[];
  onRefresh: () => Promise<void>;
}

function formatDue(iso: string, status: Task["status"]) {
  const dateOnly = iso.length <= 10;
  const parsed = new Date(dateOnly ? `${iso}T23:59:59` : iso);
  if (Number.isNaN(parsed.getTime())) return { text: iso, overdue: false };

  const now = new Date();
  const startOfDay = (value: Date) => new Date(value.getFullYear(), value.getMonth(), value.getDate()).getTime();
  const days = Math.round((startOfDay(parsed) - startOfDay(now)) / 86_400_000);

  let label: string;
  if (days === 0) label = "Today";
  else if (days === 1) label = "Tomorrow";
  else if (days === -1) label = "Yesterday";
  else label = parsed.toLocaleDateString("en-IN", { day: "numeric", month: "short" });

  if (!dateOnly) {
    label += ` · ${parsed.toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" })}`;
  }

  return {
    text: label,
    overdue: status === "todo" && parsed.getTime() < now.getTime(),
  };
}

function TaskRow({
  task,
  onToggle,
  onDelete,
}: {
  task: Task;
  onToggle: (task: Task) => void;
  onDelete: (task: Task) => void;
}) {
  const done = task.status === "done";
  const due = task.due_at ? formatDue(task.due_at, task.status) : null;

  return (
    <div className="group flex items-start gap-2.5 rounded-xl border border-white/[0.06] bg-white/[0.02] p-2.5 transition hover:border-white/[0.1]">
      <button
        type="button"
        onClick={() => onToggle(task)}
        className={`mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded border transition ${
          done
            ? "border-reactor/40 bg-reactor/20 text-reactor-soft"
            : "border-white/20 text-transparent hover:border-reactor/50"
        }`}
        aria-label={done ? "Mark task as open" : "Mark task as complete"}
      >
        <IconCheck className="h-3 w-3" />
      </button>

      <div className="min-w-0 flex-1">
        <p className={`break-words text-xs leading-relaxed ${done ? "text-slate-600 line-through" : "text-slate-300"}`}>
          {task.title}
        </p>
        <div className="mt-1 flex flex-wrap items-center gap-1">
          {due && (
            <span
              className={`inline-flex items-center gap-1 rounded-full border px-1.5 py-0.5 text-[9.5px] ${
                due.overdue
                  ? "border-red-400/25 bg-red-500/[0.06] text-red-300"
                  : "border-white/[0.07] text-slate-500"
              }`}
            >
              <IconClock className="h-2.5 w-2.5" />
              {due.text}
            </span>
          )}
          {task.priority === "high" && !done && (
            <span className="rounded-full border border-amberish/25 px-1.5 py-0.5 text-[9.5px] text-amberish">
              high
            </span>
          )}
        </div>
      </div>

      <button
        type="button"
        onClick={() => onDelete(task)}
        className="mt-0.5 shrink-0 text-slate-700 transition hover:text-red-300 sm:opacity-0 sm:group-hover:opacity-100"
        title="Delete task"
        aria-label="Delete task"
      >
        <IconTrash className="h-3.5 w-3.5" />
      </button>
    </div>
  );
}

export function TasksPanel({ tasks, onRefresh }: TasksPanelProps) {
  const [adding, setAdding] = useState(false);
  const [title, setTitle] = useState("");
  const [due, setDue] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [showCompleted, setShowCompleted] = useState(false);

  const openTasks = tasks.filter((task) => task.status === "todo");
  const completedTasks = tasks.filter((task) => task.status === "done");

  async function handleAdd(event: React.FormEvent) {
    event.preventDefault();
    const cleaned = title.trim();
    if (!cleaned) return;
    setSaving(true);
    setError("");
    try {
      await api.createTask(cleaned, due || null);
      setTitle("");
      setDue("");
      setAdding(false);
      await onRefresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  async function handleToggle(task: Task) {
    try {
      await api.updateTask(task.id, { status: task.status === "todo" ? "done" : "todo" });
      await onRefresh();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function handleDelete(task: Task) {
    try {
      await api.deleteTask(task.id);
      await onRefresh();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <div className="space-y-3 p-3">
      <div className="flex items-center justify-between">
        <p className="text-[10px] uppercase tracking-[0.2em] text-slate-600">
          {openTasks.length} open · {completedTasks.length} done
        </p>
        <button
          type="button"
          onClick={() => setAdding((value) => !value)}
          className={`icon-button !h-7 !w-7 ${adding ? "border-reactor/40 text-reactor-soft" : ""}`}
          title={adding ? "Close add form" : "Add task"}
          aria-label="Add task"
        >
          <IconPlus className={`h-3.5 w-3.5 transition ${adding ? "rotate-45" : ""}`} />
        </button>
      </div>

      {adding && (
        <form onSubmit={handleAdd} className="space-y-2 rounded-xl border border-reactor/20 bg-reactor/[0.03] p-2.5">
          <input
            autoFocus
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            placeholder="Task title — e.g. Review AI project"
            className="field !py-2 !text-xs"
            maxLength={200}
          />
          <div className="flex gap-2">
            <input
              type="datetime-local"
              value={due}
              onChange={(event) => setDue(event.target.value)}
              className="field !py-2 !text-[10px] text-slate-400"
              aria-label="Due date and time"
            />
            <button type="submit" disabled={saving || !title.trim()} className="primary-button !px-3 !py-2 !text-[11px]">
              {saving ? "Saving…" : "Add"}
            </button>
          </div>
          <p className="text-[9.5px] text-slate-600">Or just tell VEGA: “நாளை 10 மணிக்கு project review task வை”.</p>
        </form>
      )}

      {error && <p className="rounded-lg border border-red-400/20 bg-red-500/[0.05] px-2 py-1.5 text-[10px] text-red-300">{error}</p>}

      {openTasks.length === 0 ? (
        <div className="rounded-xl border border-dashed border-white/[0.08] px-3 py-6 text-center">
          <p className="text-xs text-slate-400">No open tasks</p>
          <p className="mt-1 text-[10px] leading-relaxed text-slate-600">
            Add one here, or ask “Tomorrow 10 AM project review task add pannu”.
          </p>
        </div>
      ) : (
        <div className="space-y-1.5">
          {openTasks.map((task) => (
            <TaskRow key={task.id} task={task} onToggle={handleToggle} onDelete={handleDelete} />
          ))}
        </div>
      )}

      {completedTasks.length > 0 && (
        <div>
          <button
            type="button"
            onClick={() => setShowCompleted((value) => !value)}
            className="flex w-full items-center justify-between rounded-lg px-1 py-1.5 text-[10px] uppercase tracking-[0.16em] text-slate-600 transition hover:text-slate-400"
          >
            <span>Completed · {completedTasks.length}</span>
            <IconChevronDown className={`h-3 w-3 transition ${showCompleted ? "rotate-180" : ""}`} />
          </button>
          {showCompleted && (
            <div className="mt-1 space-y-1.5 opacity-80">
              {completedTasks.map((task) => (
                <TaskRow key={task.id} task={task} onToggle={handleToggle} onDelete={handleDelete} />
              ))}
            </div>
          )}
        </div>
      )}

      <p className="pt-1 text-[9.5px] leading-relaxed text-slate-700">
        Tasks are shared with chat. Completing one here updates VEGA&apos;s answers instantly.
      </p>
    </div>
  );
}
