"use client";

import { useState } from "react";

import type { ChatMessage } from "@/lib/types";
import { IconArrowUpRight, IconCheck, IconCopy, IconGlobe } from "./icons";

function inline(text: string, keyPrefix: string) {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).filter(Boolean);
  return parts.map((part, index) => {
    const key = `${keyPrefix}-${index}`;
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={key} className="font-semibold text-slate-100">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <code key={key} className="rounded bg-reactor/10 px-1 py-0.5 font-mono text-[0.86em] text-reactor-soft">
          {part.slice(1, -1)}
        </code>
      );
    }
    return <span key={key}>{part}</span>;
  });
}

function TextBlock({ text }: { text: string }) {
  const lines = text.split("\n");

  return (
    <div className="space-y-1.5">
      {lines.map((line, index) => {
        const trimmed = line.trim();
        const key = `line-${index}`;

        if (!trimmed) return <div key={key} className="h-1" />;

        if (/^#{1,4}\s+/.test(trimmed)) {
          return (
            <h4 key={key} className="pt-1 text-[13.5px] font-semibold text-slate-100">
              {inline(trimmed.replace(/^#{1,4}\s+/, ""), key)}
            </h4>
          );
        }

        if (/^[-*•]\s+/.test(trimmed)) {
          return (
            <div key={key} className="flex gap-2">
              <span className="mt-[7px] h-1 w-1 shrink-0 rounded-full bg-reactor/60" />
              <span className="min-w-0">{inline(trimmed.replace(/^[-*•]\s+/, ""), key)}</span>
            </div>
          );
        }

        const numbered = trimmed.match(/^(\d+)\.\s+(.*)$/);
        if (numbered) {
          return (
            <div key={key} className="flex gap-2">
              <span className="w-4 shrink-0 text-right font-mono text-[11px] leading-[1.6] text-reactor/70">
                {numbered[1]}.
              </span>
              <span className="min-w-0">{inline(numbered[2], key)}</span>
            </div>
          );
        }

        return <p key={key}>{inline(trimmed, key)}</p>;
      })}
    </div>
  );
}

function CodeBlock({ chunk }: { chunk: string }) {
  const [copied, setCopied] = useState(false);
  const match = chunk.match(/^```([\w-]*)\n?([\s\S]*?)```$/);
  const language = (match?.[1] || "code").toLowerCase();
  const code = (match?.[2] ?? chunk.slice(3, -3)).replace(/\n$/, "");

  async function copy() {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="overflow-hidden rounded-xl border border-white/10 bg-black/40">
      <div className="flex items-center justify-between border-b border-white/[0.07] px-3 py-1.5">
        <span className="font-mono text-[10px] uppercase tracking-wider text-slate-500">{language}</span>
        <button
          type="button"
          onClick={copy}
          className="inline-flex items-center gap-1 text-[10px] text-slate-500 transition hover:text-reactor-soft"
        >
          {copied ? <IconCheck className="h-3 w-3" /> : <IconCopy className="h-3 w-3" />}
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre className="scroll-thin overflow-x-auto p-3 text-[12px] leading-relaxed">
        <code className="font-mono text-slate-300">{code}</code>
      </pre>
    </div>
  );
}

export function MessageContent({ content }: { content: string }) {
  const chunks = content.split(/(```[\s\S]*?```)/g).filter((chunk) => chunk.length > 0);

  return (
    <div className="space-y-3 text-[13.5px] leading-relaxed text-slate-300">
      {chunks.map((chunk, index) =>
        chunk.startsWith("```") && chunk.endsWith("```") ? (
          <CodeBlock key={`code-${index}`} chunk={chunk} />
        ) : (
          <TextBlock key={`text-${index}`} text={chunk.trim()} />
        ),
      )}
    </div>
  );
}

function hostname(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return "source";
  }
}

export function MessageBubble({ message }: { message: ChatMessage }) {
  const isUser = message.role === "user";
  const time = message.createdAt
    ? new Date(message.createdAt).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })
    : "";
  const langLabel = message.lang === "ta" ? "தமிழ்" : message.lang === "mixed" ? "TA + EN" : "EN";

  return (
    <div className={`message-enter flex gap-2.5 ${isUser ? "justify-end" : "justify-start"}`}>
      {!isUser && (
        <div className="relative mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center">
          <div className="orb absolute inset-0 rounded-full opacity-80 blur-[3px]" />
          <div className="orb-ring absolute inset-0 rounded-full" />
          <div className="relative h-1.5 w-1.5 rounded-full bg-reactor" />
        </div>
      )}

      <div className={`flex min-w-0 max-w-[min(100%,760px)] flex-col ${isUser ? "items-end" : "items-start"}`}>
        <div
          className={`w-fit max-w-full rounded-2xl border px-4 py-3 ${
            isUser
              ? "rounded-tr-md border-reactor/20 bg-reactor/[0.09] text-slate-200"
              : message.error
                ? "rounded-tl-md border-red-400/20 bg-red-500/[0.06]"
                : "rounded-tl-md border-white/[0.07] bg-white/[0.028]"
          }`}
        >
          <MessageContent content={message.content} />
        </div>

        {!!message.sources?.length && (
          <div className="mt-2 flex flex-wrap items-center gap-1.5">
            <span className="mr-1 inline-flex items-center gap-1 text-[10px] uppercase tracking-wider text-slate-600">
              <IconGlobe className="h-3 w-3" /> Sources
            </span>
            {message.sources.slice(0, 4).map((source) => (
              <a
                key={`${source.url}-${source.title}`}
                href={source.url}
                target="_blank"
                rel="noreferrer"
                className="source-link"
                title={source.title}
              >
                <span className="max-w-[180px] truncate">{hostname(source.url)}</span>
                <IconArrowUpRight className="h-3 w-3 shrink-0" />
              </a>
            ))}
          </div>
        )}

        <div className="mt-1 flex items-center gap-2 px-1 text-[10px] text-slate-600">
          {time && <span>{time}</span>}
          {!isUser && <span className="rounded border border-white/[0.06] px-1 py-px">{langLabel}</span>}
        </div>
      </div>
    </div>
  );
}
