/**
 * Shared panel primitives: source labelling (Gemini vs deterministic
 * fallback), AI-suggestion vs human-approved markers, and honest
 * loading / empty / error states. Used by every platform panel so no
 * screen fakes success or presents fallback output as Gemini.
 */

import { AlertTriangle, BadgeCheck, Info, Loader2, Sparkles, Wrench } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { classifySource } from "@/lib/source";
import { cn } from "@/lib/utils";

/**
 * Badge labelling who produced an AI output. Pass the whole API payload
 * (or a raw source string); classification is conservative — see
 * lib/source.js. Gemini = violet sparkle, fallback = amber wrench,
 * unreported = neutral.
 */
export function SourceBadge({ payload, fallbackPayload, className }) {
  let classified = classifySource(payload);
  if (classified.kind === "unknown" && classified.label === "Source not reported" && fallbackPayload) {
    classified = classifySource(fallbackPayload);
  }
  const { kind, label, detail } = classified;
  const Icon = kind === "gemini" ? Sparkles : kind === "fallback" ? Wrench : kind === "human" ? BadgeCheck : Info;
  return (
    <span
      title={detail}
      className={cn(
        "inline-flex shrink-0 items-center gap-1 rounded-full border px-2.5 py-[3px] text-[0.72rem] font-extrabold uppercase tracking-[0.06em]",
        kind === "gemini" && "border-brand/60 bg-brand/10 text-[#b9b9ff]",
        kind === "fallback" && "border-unclear/50 bg-unclear/[0.08] text-unclear",
        kind === "human" && "border-approved/50 bg-approved/10 text-approved",
        kind === "unknown" && "border-white/20 text-muted-foreground",
        className
      )}
    >
      <Icon className="size-3.5" aria-hidden="true" />
      {label}
    </span>
  );
}

/** Distinguishes machine suggestions from human-approved content. */
export function OriginBadge({ approved, className }) {
  return approved ? (
    <span
      className={cn(
        "inline-flex shrink-0 items-center gap-1 rounded-full border border-approved/50 bg-approved/10 px-2.5 py-[3px] text-[0.72rem] font-extrabold uppercase tracking-[0.06em] text-approved",
        className
      )}
    >
      <BadgeCheck className="size-3.5" aria-hidden="true" /> Human-approved
    </span>
  ) : (
    <span
      className={cn(
        "inline-flex shrink-0 items-center gap-1 rounded-full border border-dashed border-white/30 px-2.5 py-[3px] text-[0.72rem] font-extrabold uppercase tracking-[0.06em] text-muted-foreground",
        className
      )}
    >
      <Sparkles className="size-3.5" aria-hidden="true" /> AI suggestion — not approved
    </span>
  );
}

export function PanelHeader({ title, description, children }) {
  return (
    <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
      <div className="max-w-[720px]">
        <h1 className="text-[clamp(1.6rem,3.6vw,2.3rem)] font-extrabold tracking-[-0.03em]">
          {title}
        </h1>
        {description && <p className="mt-2 text-muted-foreground">{description}</p>}
      </div>
      {children}
    </div>
  );
}

export function LoadingState({ label = "Working…" }) {
  return (
    <Card className="flex items-center gap-3 p-6" role="status" aria-live="polite">
      <Loader2 className="size-5 animate-spin text-brand" aria-hidden="true" />
      <p className="text-muted-foreground">{label}</p>
    </Card>
  );
}

export function EmptyState({ title, description, action }) {
  return (
    <Card className="p-6">
      <h2 className="text-base font-bold">{title}</h2>
      {description && <p className="mt-1.5 text-[0.95rem] text-muted-foreground">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </Card>
  );
}

/**
 * Labelled error/fallback state. `error` is an ApiError/Error; the message
 * shown is the real failure, never a fabricated result.
 */
export function ErrorState({ title = "This couldn't be loaded", error, onRetry, hint }) {
  return (
    <Card className="border-missing/40 bg-missing/[0.04] p-6" role="alert">
      <h2 className="flex items-center gap-2 text-base font-bold text-missing">
        <AlertTriangle className="size-5" aria-hidden="true" /> {title}
      </h2>
      <p className="mt-1.5 text-[0.95rem] text-muted-foreground">
        {error?.message || "Something went wrong."}
      </p>
      {hint && <p className="mt-1.5 text-[0.9rem] text-faint">{hint}</p>}
      {onRetry && (
        <div className="mt-4">
          <Button size="sm" variant="ghost" onClick={onRetry}>
            Try again
          </Button>
        </div>
      )}
    </Card>
  );
}

export function ProgressBar({ value, label }) {
  const pct = Math.max(0, Math.min(100, Math.round(Number(value) || 0)));
  return (
    <div>
      <div className="mb-1.5 flex justify-between text-[0.85rem] font-semibold text-muted-foreground">
        <span>{label}</span>
        <span>{pct}%</span>
      </div>
      <div
        role="progressbar"
        aria-valuenow={pct}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label={label}
        className="h-2.5 overflow-hidden rounded-full bg-white/[0.08]"
      >
        <div
          className="h-full rounded-full bg-gradient-to-r from-brand to-confirmed transition-[width] duration-300"
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}

/** Normalise unknown API list shapes into renderable strings/objects. */
export function asList(value) {
  if (Array.isArray(value)) return value;
  if (value == null || value === "") return [];
  return [value];
}

export function itemText(item) {
  if (item == null) return "";
  if (typeof item === "string" || typeof item === "number") return String(item);
  return (
    item.title || item.name || item.text || item.detail || item.description ||
    item.message || item.question || item.criterion || item.case ||
    JSON.stringify(item)
  );
}

export function TextList({ items, emptyText, className }) {
  const list = asList(items).filter((i) => itemText(i).trim());
  if (!list.length) {
    return emptyText ? <p className="text-[0.9rem] text-faint">{emptyText}</p> : null;
  }
  return (
    <ul className={cn("grid list-disc gap-1.5 pl-5 text-[0.93rem] text-muted-foreground", className)}>
      {list.map((item, i) => (
        <li key={i} className="break-words">
          {itemText(item)}
          {item && typeof item === "object" && (item.source || item.model || item.meta || item.llm) ? (
            <SourceBadge payload={item} className="ml-2 align-middle" />
          ) : null}
          {item && typeof item === "object" && item.evidence ? (
            <span className="block text-[0.85rem] italic text-faint">
              Evidence: “{String(item.evidence)}”
            </span>
          ) : null}
        </li>
      ))}
    </ul>
  );
}

/** Shown when a project-scoped screen has no project selected yet. */
export function ProjectRequired({ feature, onAnalyse, onProjects }) {
  return (
    <EmptyState
      title={`Select a project to use ${feature}`}
      description="This works on an analysed project. Analyse a client request first (no account needed), or open one of your saved projects."
      action={
        <div className="flex flex-wrap gap-2">
          <Button size="sm" onClick={onAnalyse}>Analyse a request</Button>
          <Button size="sm" variant="ghost" onClick={onProjects}>Saved projects</Button>
        </div>
      }
    />
  );
}
