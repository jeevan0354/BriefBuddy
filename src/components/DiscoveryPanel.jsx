/**
 * Discovery — guided domain interview.
 * POST /api/discovery/sessions {domain, analysis, project}
 * POST /api/discovery/sessions/{id}/answer {question_id, answer}
 * Session shape (tolerated defensively):
 * {id, domain, progress, next_question, answered, unresolved, source, model}
 * next_question may be a string or {id, question, options, rationale, source}.
 */

import { useMemo, useState } from "react";
import { Compass, Loader2, Send } from "lucide-react";

import {
  ErrorState, LoadingState, OriginBadge, PanelHeader, ProgressBar,
  SourceBadge, TextList, asList, itemText,
} from "@/components/shared";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { answerDiscoveryQuestion, createDiscoverySession } from "@/lib/api";
import { cn } from "@/lib/utils";

const DOMAINS = [
  "E-commerce", "Healthcare", "Education", "Fintech", "Hospitality",
  "Logistics", "Real estate", "SaaS / B2B", "Internal tools", "Other",
];

function normaliseQuestion(raw) {
  if (!raw) return null;
  if (typeof raw === "string") return { id: "", question: raw, options: [] };
  return {
    id: String(raw.id || raw.question_id || ""),
    question: String(raw.question || raw.text || raw.title || ""),
    options: asList(raw.options).map(String),
    rationale: raw.rationale || raw.why || "",
    source: raw.source, model: raw.model, fallback: raw.fallback,
  };
}

function progressPct(session) {
  const p = session?.progress;
  if (typeof p === "number") return p <= 1 ? p * 100 : p;
  if (p && typeof p === "object") {
    if (typeof p.percent === "number") return p.percent;
    if (p.total) return (Number(p.answered || 0) / Number(p.total)) * 100;
  }
  const answered = asList(session?.answered).length;
  const unresolved = asList(session?.unresolved).length;
  return answered + unresolved ? (answered / (answered + unresolved)) * 100 : 0;
}

export default function DiscoveryPanel({ project, onSaveArtifact }) {
  const [domain, setDomain] = useState(project.discovery?.domain || "");
  const [customDomain, setCustomDomain] = useState("");
  const [session, setSession] = useState(project.discovery?.session || null);
  const [answer, setAnswer] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const question = useMemo(() => normaliseQuestion(session?.next_question), [session]);
  const answered = asList(session?.answered);
  const unresolved = asList(session?.unresolved);
  const chosenDomain = domain === "Other" ? customDomain.trim() : domain;

  async function persist(nextSession, usedDomain) {
    setSession(nextSession);
    await onSaveArtifact(
      "discovery",
      { domain: usedDomain, session: nextSession, updatedAt: new Date().toISOString() },
      "Discovery session updated",
      `Domain: ${usedDomain}. ${asList(nextSession?.answered).length} answered, ${asList(nextSession?.unresolved).length} unresolved.`
    );
  }

  async function start() {
    if (!chosenDomain || busy) return;
    setBusy(true);
    setError(null);
    try {
      const data = await createDiscoverySession({
        domain: chosenDomain,
        analysis: {
          title: project.title, summary: project.summary,
          requirements: project.requirements, questions: project.questions,
          features: project.features, source: project.source, model: project.model,
        },
        project,
      });
      const next = data?.session || data;
      if (!next || (!next.id && !next.next_question)) {
        throw new Error("The discovery service returned an empty session.");
      }
      await persist(next, chosenDomain);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  async function submit(value) {
    const text = String(value ?? answer).trim();
    if (!text || busy || !session?.id) return;
    setBusy(true);
    setError(null);
    try {
      const data = await answerDiscoveryQuestion(session.id, {
        question_id: question?.id || "",
        answer: text,
      });
      const next = data?.session || data;
      if (!next || typeof next !== "object") throw new Error("The discovery service returned an empty update.");
      // Preserve answer history locally if the API only returns the delta.
      const merged = {
        ...session, ...next,
        answered: next.answered ?? [...answered, { question: question?.question, answer: text }],
      };
      setAnswer("");
      await persist(merged, chosenDomain || session.domain || "");
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="discovery-heading">
      <PanelHeader
        title="Discovery"
        description={`Guided interview for “${project.title}” — domain-aware questions that close the gaps the analysis found, one decision at a time.`}
      />
      <span id="discovery-heading" className="sr-only">Discovery</span>

      <Card className="mb-4 p-6">
        <h2 className="mb-3 text-base font-bold">1 · Choose a domain</h2>
        <div className="flex flex-wrap gap-2" role="group" aria-label="Domain">
          {DOMAINS.map((d) => (
            <button
              key={d}
              type="button"
              aria-pressed={domain === d}
              onClick={() => setDomain(d)}
              className={cn(
                "rounded-full border px-[15px] py-2 text-[0.9rem] transition-all",
                domain === d
                  ? "border-brand bg-brand font-semibold text-white"
                  : "border-white/20 bg-white/[0.03] text-muted-foreground hover:text-foreground"
              )}
            >
              {d}
            </button>
          ))}
        </div>
        {domain === "Other" && (
          <div className="mt-3 max-w-md">
            <label htmlFor="custom-domain" className="mb-1.5 block text-sm font-semibold">
              Your domain
            </label>
            <Input
              id="custom-domain"
              value={customDomain}
              onChange={(e) => setCustomDomain(e.target.value)}
              placeholder="e.g. veterinary clinics"
            />
          </div>
        )}
        <div className="mt-4">
          <Button onClick={start} disabled={!chosenDomain || busy}>
            {busy ? <Loader2 className="animate-spin" /> : <Compass />}
            {session ? "Restart interview" : "Start guided interview"}
          </Button>
          {!chosenDomain && (
            <span className="ml-3 text-[0.88rem] text-faint">Pick a domain to begin.</span>
          )}
        </div>
      </Card>

      {error && (
        <div className="mb-4">
          <ErrorState
            title="Discovery is unavailable right now"
            error={error}
            onRetry={session ? () => submit() : start}
            hint="Your analysis and saved project are unaffected. Nothing was recorded as answered."
          />
        </div>
      )}
      {busy && !session && <LoadingState label="Preparing your guided interview…" />}

      {session && (
        <div className="grid gap-4">
          <Card className="p-6">
            <div className="mb-4 flex flex-wrap items-center gap-2">
              <h2 className="text-base font-bold">2 · Interview</h2>
              <SourceBadge payload={session} />
              <OriginBadge approved={false} />
            </div>
            <ProgressBar value={progressPct(session)} label="Discovery progress" />

            {question?.question ? (
              <div className="mt-5">
                <p className="flex flex-wrap items-center gap-2 text-[1.05rem] font-bold">
                  {question.question}
                  {(question.source || question.model) && <SourceBadge payload={question} />}
                </p>
                {question.rationale && (
                  <p className="mt-1 text-[0.9rem] text-muted-foreground">Why this matters: {question.rationale}</p>
                )}
                {question.options.length > 0 && (
                  <div className="mt-3 flex flex-wrap gap-2">
                    {question.options.map((option) => (
                      <button
                        key={option}
                        type="button"
                        disabled={busy}
                        onClick={() => submit(option)}
                        className="rounded-full border border-white/20 bg-white/[0.03] px-[15px] py-2 text-[0.9rem] transition-all hover:border-brand hover:text-white disabled:opacity-50"
                      >
                        {option}
                      </button>
                    ))}
                  </div>
                )}
                <form
                  className="mt-3 flex flex-wrap gap-2"
                  onSubmit={(e) => { e.preventDefault(); submit(); }}
                >
                  <label htmlFor="discovery-answer" className="sr-only">Your answer</label>
                  <Input
                    id="discovery-answer"
                    value={answer}
                    onChange={(e) => setAnswer(e.target.value)}
                    placeholder="Or type the client's exact answer…"
                    className="min-w-[220px] flex-1"
                    disabled={busy}
                  />
                  <Button type="submit" size="sm" className="self-center" disabled={busy || !answer.trim()}>
                    {busy ? <Loader2 className="animate-spin" /> : <Send />} Answer
                  </Button>
                </form>
              </div>
            ) : (
              <p className="mt-5 font-semibold text-confirmed" role="status">
                Interview complete — no further questions. Review the unresolved items below before approving the proposal.
              </p>
            )}
          </Card>

          <div className="grid gap-4 md:grid-cols-2">
            <Card className="p-6">
              <h2 className="mb-3 text-base font-bold">Answered ({answered.length})</h2>
              {answered.length === 0 ? (
                <p className="text-[0.92rem] text-faint">No answers yet.</p>
              ) : (
                <ul className="grid gap-3">
                  {answered.map((item, i) => (
                    <li key={i} className="rounded-2xl border border-white/[0.08] bg-black/25 p-3.5">
                      <p className="text-[0.9rem] font-semibold">
                        {typeof item === "object" ? item.question || itemText(item) : item}
                      </p>
                      {typeof item === "object" && item.answer && (
                        <p className="mt-1 text-[0.92rem] text-confirmed">{item.answer}</p>
                      )}
                      {typeof item === "object" && (item.source || item.model) && (
                        <SourceBadge payload={item} className="mt-2" />
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </Card>
            <Card className="p-6">
              <h2 className="mb-3 text-base font-bold">Still unresolved ({unresolved.length})</h2>
              <TextList
                items={unresolved}
                emptyText="Nothing unresolved reported by the discovery service."
              />
            </Card>
          </div>
        </div>
      )}
    </section>
  );
}
