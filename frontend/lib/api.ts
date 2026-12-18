import type {
  ChatResponse,
  Fact,
  HistoryMessage,
  MemorySummary,
  Profile,
  Status,
  Task,
  TranscriptionResponse,
  VisionResponse,
} from "./types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const isFormData = init?.body instanceof FormData;
  const response = await fetch(path, {
    ...init,
    cache: "no-store",
    headers: {
      ...(isFormData ? {} : { "Content-Type": "application/json" }),
      ...(init?.headers ?? {}),
    },
  });

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      if (typeof body?.detail === "string") message = body.detail;
    } catch {
      // Keep the status-based message.
    }
    throw new Error(message);
  }

  return (await response.json()) as T;
}

export const api = {
  status: () => request<Status>("/api/status"),

  history: () => request<{ messages: HistoryMessage[] }>("/api/history?limit=80"),
  clearHistory: () => request<{ cleared: boolean }>("/api/history", { method: "DELETE" }),

  chat: (message: string, langHint: string = "auto") =>
    request<ChatResponse>("/api/chat", {
      method: "POST",
      body: JSON.stringify({ message, lang_hint: langHint }),
    }),

  tasks: (status: "open" | "completed" | "all" = "all") =>
    request<{ tasks: Task[] }>(`/api/tasks?status=${status}`),
  createTask: (title: string, dueAt: string | null) =>
    request<{ task: Task }>("/api/tasks", {
      method: "POST",
      body: JSON.stringify({ title, due_at: dueAt || null }),
    }),
  updateTask: (id: number, changes: Partial<Pick<Task, "title" | "due_at" | "priority" | "status">>) =>
    request<{ task: Task }>(`/api/tasks/${id}`, {
      method: "PATCH",
      body: JSON.stringify(changes),
    }),
  deleteTask: (id: number) =>
    request<{ deleted: boolean }>(`/api/tasks/${id}`, { method: "DELETE" }),

  memory: () => request<MemorySummary>("/api/memory"),
  saveProfile: (profile: Partial<Profile>) =>
    request<{ profile: Profile }>("/api/memory/profile", {
      method: "PUT",
      body: JSON.stringify(profile),
    }),
  addFact: (text: string) =>
    request<{ fact: Fact }>("/api/memory/facts", {
      method: "POST",
      body: JSON.stringify({ text }),
    }),
  deleteFact: (id: number) =>
    request<{ deleted: boolean }>(`/api/memory/facts/${id}`, { method: "DELETE" }),

  transcribe: (audio: Blob, lang: string = "auto") => {
    const form = new FormData();
    form.append("file", audio, `vega-voice-${Date.now()}.webm`);
    form.append("lang", lang);
    return request<TranscriptionResponse>("/api/transcribe", { method: "POST", body: form });
  },

  vision: (image: Blob, question: string, lang: string = "auto") => {
    const form = new FormData();
    form.append("file", image, `vega-screen-${Date.now()}.png`);
    form.append("question", question);
    form.append("lang", lang);
    return request<VisionResponse>("/api/vision", { method: "POST", body: form });
  },
};

export function errorMessage(error: unknown): string {
  if (error instanceof Error) return error.message;
  return "Something went wrong. Please try again.";
}
