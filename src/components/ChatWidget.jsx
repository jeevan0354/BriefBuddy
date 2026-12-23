/**
 * Floating AI chatbot — available across the app shell.
 *
 * Project-aware: when a project is open it is sent with each turn so
 * the backend grounds answers in its requirements / proposal /
 * boardroom verdict / risks and returns verbatim evidence citations.
 * With no project open it answers general BriefBuddy questions.
 * Every assistant reply carries a Gemini-vs-deterministic source
 * badge; suggested actions deep-link to real app views.
 */

import { useEffect, useRef, useState } from "react";
import {
  Loader2, MessageCircle, RotateCcw, Send, Sparkles, Trash2, X,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import { SourceBadge } from "@/components/shared";
import { sendChat } from "@/lib/api";
import { cn } from "@/lib/utils";

const PROJECT_STARTERS = [
  "What's missing in this project?",
  "What was the boardroom verdict?",
  "What are the top risks?",
  "Summarise the current status",
];

const GENERAL_STARTERS = [
  "How does BriefBuddy work?",
  "What is the Virtual Boardroom?",
  "How does discovery work?",
  "What if Gemini isn't configured?",
];

export default function ChatWidget({ project, view, onNavigate }) {
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const listRef = useRef(null);
  const inputRef = useRef(null);
  const toggleRef = useRef(null);
  const lastSentRef = useRef(null);

  const starters = project ? PROJECT_STARTERS : GENERAL_STARTERS;

  useEffect(() => {
    if (open) inputRef.current?.focus();
  }, [open]);

  useEffect(() => {
    const el = listRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, busy, open]);

  async function ask(text) {
    const message = String(text || "").trim();
    if (!message || busy) return;
    setError(null);
    setDraft("");
    const history = messages.map((m) => ({ role: m.role, content: m.content }));
    setMessages((prev) => [...prev, { role: "user", content: message }]);
    lastSentRef.current = { message, history };
    setBusy(true);
    try {
      const data = await sendChat({ message, history, project, view });
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: data.answer,
          citations: Array.isArray(data.citations) ? data.citations : [],
          actions: Array.isArray(data.suggested_actions)
            ? data.suggested_actions
            : [],
          sourcePayload: data,
        },
      ]);
    } catch (err) {
      setError(err?.message || "The chatbot could not be reached.");
    } finally {
      setBusy(false);
      inputRef.current?.focus();
    }
  }

  async function retry() {
    const last = lastSentRef.current;
    if (!last || busy) return;
    setError(null);
    setBusy(true);
    try {
      const data = await sendChat({
        message: last.message, history: last.history, project, view,
      });
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: data.answer,
          citations: Array.isArray(data.citations) ? data.citations : [],
          actions: Array.isArray(data.suggested_actions)
            ? data.suggested_actions
            : [],
          sourcePayload: data,
        },
      ]);
    } catch (err) {
      setError(err?.message || "The chatbot could not be reached.");
    } finally {
      setBusy(false);
    }
  }

  function clearChat() {
    setMessages([]);
    setError(null);
    setDraft("");
    lastSentRef.current = null;
    inputRef.current?.focus();
  }

  function closePanel() {
    setOpen(false);
    toggleRef.current?.focus();
  }

  return (
    <div className="no-print fixed bottom-5 right-5 z-40 max-sm:bottom-4 max-sm:right-4">
      {open && (
        <section
          role="dialog"
          aria-label="BriefBuddy AI chatbot"
          className="mb-3 flex h-[min(560px,calc(100dvh-110px))] w-[min(400px,calc(100vw-32px))] flex-col overflow-hidden rounded-3xl border border-white/10 bg-ink2 shadow-2xl shadow-black/60"
          onKeyDown={(e) => {
            if (e.key === "Escape") closePanel();
          }}
        >
          <header className="flex items-center gap-2 border-b border-white/[0.08] px-4 py-3">
            <span className="grid size-8 shrink-0 place-items-center rounded-full bg-brand/20 text-[#b9b9ff]">
              <Sparkles className="size-4" aria-hidden="true" />
            </span>
            <div className="min-w-0 flex-1">
              <h2 className="truncate text-[0.95rem] font-bold leading-tight">
                BriefBuddy assistant
              </h2>
              <p className="truncate text-[0.78rem] text-faint">
                {project
                  ? `Grounded in “${project.title || "current project"}”`
                  : "Ask about BriefBuddy, or open a project for grounded answers"}
              </p>
            </div>
            <Button
              variant="ghost"
              size="sm"
              onClick={clearChat}
              aria-label="Clear chat"
              title="Clear chat"
            >
              <Trash2 />
            </Button>
            <Button
              variant="ghost"
              size="sm"
              onClick={closePanel}
              aria-label="Close chatbot"
              title="Close"
            >
              <X />
            </Button>
          </header>

          <div
            ref={listRef}
            className="min-h-0 flex-1 overflow-y-auto px-4 py-3"
            aria-live="polite"
            aria-label="Chat messages"
          >
            {messages.length === 0 && (
              <div>
                <p className="text-[0.9rem] text-muted-foreground">
                  {project
                    ? "Ask anything about this project's requirements, proposal, boardroom verdict or risks — answers cite the client's evidence."
                    : "Ask how BriefBuddy works, or open a project and I'll answer from its actual requirements with evidence citations."}
                </p>
                <div className="mt-3 flex flex-wrap gap-2">
                  {starters.map((starter) => (
                    <button
                      key={starter}
                      type="button"
                      onClick={() => ask(starter)}
                      className="rounded-full border border-white/15 px-3 py-1.5 text-[0.82rem] font-semibold text-muted-foreground transition-colors hover:border-brand/60 hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand"
                    >
                      {starter}
                    </button>
                  ))}
                </div>
              </div>
            )}

            <ul className="grid gap-3">
              {messages.map((message, index) => (
                <li
                  key={index}
                  className={cn(
                    "max-w-[92%] rounded-2xl px-3.5 py-2.5 text-[0.92rem] leading-relaxed",
                    message.role === "user"
                      ? "justify-self-end bg-brand/25 text-foreground"
                      : "justify-self-start border border-white/[0.08] bg-cell text-foreground"
                  )}
                >
                  <span className="sr-only">
                    {message.role === "user" ? "You: " : "Assistant: "}
                  </span>
                  <p className="whitespace-pre-wrap">{message.content}</p>

                  {message.citations?.length > 0 && (
                    <ul className="mt-2 grid gap-1.5 border-t border-white/[0.08] pt-2">
                      {message.citations.map((citation, i) => (
                        <li key={i} className="text-[0.8rem] text-muted-foreground">
                          <span className="font-bold uppercase tracking-wide text-faint">
                            {citation.type || "evidence"}
                          </span>{" "}
                          {citation.title}
                          {citation.evidence && (
                            <span className="block italic text-faint">
                              “{citation.evidence}”
                            </span>
                          )}
                        </li>
                      ))}
                    </ul>
                  )}

                  {message.role === "assistant" && (
                    <div className="mt-2 flex flex-wrap items-center gap-2">
                      <SourceBadge payload={message.sourcePayload} />
                      {message.actions?.map((action) => (
                        <button
                          key={`${action.view}-${action.label}`}
                          type="button"
                          onClick={() => {
                            onNavigate?.(action.view);
                            closePanel();
                          }}
                          className="rounded-full border border-brand/50 bg-brand/10 px-2.5 py-1 text-[0.78rem] font-bold text-[#b9b9ff] transition-colors hover:bg-brand/20 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand"
                        >
                          {action.label}
                        </button>
                      ))}
                    </div>
                  )}
                </li>
              ))}
            </ul>

            {busy && (
              <p
                role="status"
                className="mt-3 inline-flex items-center gap-2 rounded-2xl border border-white/[0.08] bg-cell px-3.5 py-2.5 text-[0.9rem] text-muted-foreground"
              >
                <Loader2 className="size-4 animate-spin" aria-hidden="true" />
                Thinking…
              </p>
            )}

            {error && (
              <div
                role="alert"
                className="mt-3 rounded-2xl border border-missing/40 bg-missing/10 px-3.5 py-2.5 text-[0.9rem]"
              >
                <p>{error}</p>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={retry}
                  disabled={busy}
                  className="mt-1.5"
                >
                  <RotateCcw /> Retry
                </Button>
              </div>
            )}
          </div>

          <form
            className="flex items-end gap-2 border-t border-white/[0.08] px-3 py-3"
            onSubmit={(e) => {
              e.preventDefault();
              ask(draft);
            }}
          >
            <label htmlFor="briefbuddy-chat-input" className="sr-only">
              Message the BriefBuddy assistant
            </label>
            <textarea
              id="briefbuddy-chat-input"
              ref={inputRef}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  ask(draft);
                }
              }}
              rows={1}
              maxLength={2000}
              placeholder={project ? "Ask about this project…" : "Ask BriefBuddy…"}
              className="max-h-28 min-h-10 flex-1 resize-none rounded-2xl border border-white/10 bg-cell px-3.5 py-2.5 text-[0.92rem] text-foreground placeholder:text-faint focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand"
            />
            <Button
              type="submit"
              size="sm"
              disabled={busy || !draft.trim()}
              aria-label="Send message"
              className="h-10 rounded-full px-3.5"
            >
              {busy ? <Loader2 className="animate-spin" /> : <Send />}
              <span className="max-sm:sr-only">Send</span>
            </Button>
          </form>
        </section>
      )}

      <button
        ref={toggleRef}
        type="button"
        onClick={() => (open ? closePanel() : setOpen(true))}
        aria-expanded={open}
        aria-label={open ? "Close BriefBuddy chatbot" : "Open BriefBuddy chatbot"}
        className="ml-auto flex items-center gap-2 rounded-full bg-brand px-4 py-3 font-bold text-white shadow-xl shadow-black/50 transition-transform hover:scale-[1.03] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white"
      >
        {open ? <X className="size-5" aria-hidden="true" /> : (
          <MessageCircle className="size-5" aria-hidden="true" />
        )}
        <span className="max-sm:sr-only">{open ? "Close" : "Ask AI"}</span>
      </button>
    </div>
  );
}
