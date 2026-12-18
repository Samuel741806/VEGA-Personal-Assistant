export type Lang = "en" | "ta" | "mixed";
export type LanguageMode = "auto" | "en" | "ta";

export interface Source {
  title: string;
  url: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  lang?: Lang;
  intent?: string;
  sources?: Source[];
  createdAt?: string;
  error?: boolean;
}

export interface Task {
  id: number;
  title: string;
  notes: string;
  due_at: string | null;
  priority: "low" | "normal" | "high";
  status: "todo" | "done";
  created_at: string;
  completed_at: string | null;
}

export interface Fact {
  id: number;
  text: string;
  tags: string;
  created_at: string;
}

export interface Profile {
  name: string;
  goal: string;
  city: string;
  reply_style: "auto" | "en" | "ta";
}

export interface MemorySummary {
  profile: Profile;
  facts: Fact[];
  stats: {
    facts: number;
    has_name: boolean;
    has_goal: boolean;
  };
}

export interface Status {
  name: string;
  version: string;
  demo_mode: boolean;
  llm: {
    configured: boolean;
    model: string | null;
  };
  search: {
    provider: string;
    keyless: boolean;
  };
  voice: {
    stt: string;
    tts: string;
    whisper_ready: boolean;
    transcribe_model: string;
  };
  vision: {
    configured: boolean;
    model: string | null;
  };
  computer_control: {
    enabled: boolean;
    local_only: boolean;
    targets: Array<{ id: string; label: string }>;
  };
  languages: string[];
  memory: {
    facts: number;
    has_name: boolean;
    has_goal: boolean;
  };
}

export interface ChatAction {
  type: string;
  [key: string]: unknown;
}

export interface ChatResponse {
  reply: string;
  lang: Lang;
  intent: string;
  actions: ChatAction[];
  sources: Source[];
  used_llm: boolean;
  demo: boolean;
}

export interface HistoryMessage {
  id: number;
  role: "user" | "assistant";
  content: string;
  lang: Lang;
  intent: string;
  created_at: string;
}

export interface VisionResponse {
  reply: string;
  lang: Lang;
  intent: string;
  sources: Source[];
}

export interface TranscriptionResponse {
  text: string;
  model: string;
}
