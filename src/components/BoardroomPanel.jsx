/**
 * Boardroom — 7-agent adversarial review.
 * POST /api/boardroom/sessions {project} (WS /api/ws/boardroom for progress)
 * -> {agents:[{id,name,role,strengths,concerns,missing_decisions,score,evidence}],
 *     challenges, responses, verdict, unresolved, timeline, source, model}
 * Every agent, the verdict and the session carry a Gemini-vs-fallback
 * source badge. Advisory only — stated on screen.
 */

import { useState } from "react";
import { Gavel, Loader2, Users } from "lucide-react";

import {
  EmptyState, ErrorState, LoadingState, OriginBadge, PanelHeader,
  SourceBadge, TextList, asList, itemText,
} from "@/components/shared";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { createBoardroomSession } from "@/lib/api";
import { cn } from "@/lib/utils";

function scoreTone(score) {
  const n = Number(score);
  if (!Number.isFinite(n)) return "text-muted-foreground";
  const pct = n <= 10 ? n * 10 : n;
  return pct >= 70 ? "text-confirmed" : pct >= 45 ? "text-unclear" : "text-missing";
}

function AgentCard({ agent, session }) {
  const sourcePayload = agent;
  return (
    <Card className="p-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-base font-bold">{agent.name || agent.agent || agent.agent_key || agent.id || "Agent"}</h3>
          {(agent.role || agent.focus) && <p className="text-[0.85rem] text-faint">{agent.role || agent.focus}</p>}
        </div>
        {agent.score != null && (
          <span className={cn("text-[1.5rem] font-extrabold leading-none", scoreTone(agent.score))}>
            {agent.score}
            <span className="text-[0.8rem] font-semibold text-faint">
              {Number(agent.score) <= 10 ? "/10" : "/100"}
            </span>
          </span>
        )}
      </div>
      <div className="mt-2.5 flex flex-wrap gap-1.5">
        <SourceBadge payload={sourcePayload} fallbackPayload={session} />
        <OriginBadge approved={false} />
      </div>
      <div className="mt-3 grid gap-3">
        <div>
          <h4 className="mb-1 text-[0.8rem] font-extrabold uppercase tracking-[0.08em] text-confirmed">Strengths</h4>
          <TextList items={agent.strengths} emptyText="None reported." />
        </div>
        <div>
          <h4 className="mb-1 text-[0.8rem] font-extrabold uppercase tracking-[0.08em] text-missing">Concerns</h4>
          <TextList items={agent.concerns} emptyText="None reported." />
        </div>
        <div>
          <h4 className="mb-1 text-[0.8rem] font-extrabold uppercase tracking-[0.08em] text-unclear">Missing decisions</h4>
          <TextList items={agent.missing_decisions || agent.missingDecisions} emptyText="None reported." />
        </div>
        {asList(agent.evidence || agent.evidence_refs).length > 0 && (
          <div>
            <h4 className="mb-1 text-[0.8rem] font-extrabold uppercase tracking-[0.08em] text-brand">Evidence</h4>
            <TextList items={asList(agent.evidence || agent.evidence_refs).map((ref) =>
                typeof ref === "object" ? `[${ref.requirement_id || "?"}] ${ref.quote || ""}`.trim() : ref)} />
          </div>
        )}
      </div>
    </Card>
  );
}

function ExchangeList({ title, items, session }) {
  const list = asList(items);
  if (!list.length) return null;
  return (
    <Card className="p-6">
      <h2 className="mb-3 text-base font-bold">{title}</h2>
      <ul className="grid gap-3">
        {list.map((item, i) => (
          <li key={i} className="rounded-2xl border border-white/[0.08] bg-black/25 p-4">
            {typeof item === "object" && (item.from || item.from_agent || item.agent || item.to || item.to_agent) && (
              <p className="mb-1 text-[0.85rem] font-bold text-muted-foreground">
                {item.from || item.from_agent || item.agent}
                {(item.to || item.to_agent) ? ` → ${item.to || item.to_agent}` : ""}
              </p>
            )}
            <p className="whitespace-pre-wrap break-words text-[0.93rem] text-muted-foreground">
              {item.challenge || itemText(item)}
            </p>
            {item.response && (
              <p className="mt-1.5 whitespace-pre-wrap break-words text-[0.93rem] text-muted-foreground">
                <strong className="text-foreground">Response:</strong> {item.response}
              </p>
            )}
            <SourceBadge
              payload={item && typeof item === "object" && (item.source || item.model) ? item : session}
              className="mt-2"
            />
          </li>
        ))}
      </ul>
    </Card>
  );
}

export default function BoardroomPanel({ project, onSaveArtifact }) {
  const [session, setSession] = useState(project.boardroom || null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [progress, setProgress] = useState([]);

  async function convene() {
    setBusy(true);
    setError(null);
    setProgress([]);
    try {
      const data = await createBoardroomSession(project, (event) =>
        setProgress((prev) => [...prev.slice(-7), event])
      );
      const next = data?.session || data;
      if (!next || !Array.isArray(next.agents) || !next.agents.length) {
        throw new Error("The boardroom service returned no agent reviews.");
      }
      setSession(next);
      await onSaveArtifact("boardroom", next, "Boardroom review",
        `${next.agents.length} agents. Verdict: ${itemText(next.verdict) || "not reported"}`);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  const verdictText = session ? itemText(session.verdict) : "";
  const timeline = asList(session?.timeline);

  return (
    <section aria-label="Boardroom">
      <PanelHeader
        title="Boardroom"
        description={`Seven specialist agents stress-test “${project.title}” — challenging scope, evidence and missing decisions before you commit.`}
      >
        <Button onClick={convene} disabled={busy}>
          {busy ? <Loader2 className="animate-spin" /> : <Users />}
          {session ? "Reconvene boardroom" : "Convene boardroom"}
        </Button>
      </PanelHeader>

      <p className="mb-4 rounded-2xl border border-unclear/40 bg-unclear/[0.05] px-4 py-3 text-[0.92rem] text-muted-foreground" role="note">
        <strong className="text-unclear">Advisory only.</strong> Boardroom scores and the
        verdict are AI-generated advice (labelled Gemini or deterministic fallback) — they do
        not approve scope. Human review and approval still decide.
        {session?.disclaimer ? <span className="mt-1 block">{session.disclaimer}</span> : null}
        {session?.human_approval_status ? (
          <span className="mt-1 block">
            Human approval status: <strong className="text-foreground">{session.human_approval_status}</strong>
            {session.average_score != null ? ` · Average agent score: ${session.average_score}` : ""}
          </span>
        ) : null}
      </p>

      {error && (
        <div className="mb-4">
          <ErrorState title="Boardroom unavailable" error={error} onRetry={convene} />
        </div>
      )}
      {busy && (
        <div className="mb-4">
          <LoadingState label="Agents reviewing — challenges and responses take a moment…" />
          {progress.length > 0 && (
            <ul className="mt-3 space-y-1 text-[0.88rem] text-muted-foreground" aria-live="polite">
              {progress.map((event, i) => (
                <li key={i}>
                  <span className="font-semibold text-foreground">{event.agent || "Boardroom"}:</span>{" "}
                  {event.message}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {!session && !busy && !error && (
        <EmptyState
          title="No boardroom review yet"
          description="Convene the boardroom to get seven independent agent reviews, their challenges and responses, unresolved decisions and a verdict — each labelled with its source."
          action={<Button size="sm" onClick={convene}><Users /> Convene boardroom</Button>}
        />
      )}

      {session && (
        <div className="grid gap-4">
          <Card className="p-6">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="flex items-center gap-2 text-base font-bold">
                <Gavel className="size-5 text-brand" aria-hidden="true" /> Verdict
              </h2>
              <SourceBadge payload={session.verdict && typeof session.verdict === "object" && (session.verdict.source || session.verdict.model) ? session.verdict : session} />
              <OriginBadge approved={false} />
            </div>
            <p className="mt-2 whitespace-pre-wrap break-words text-[0.98rem] text-muted-foreground">
              {verdictText || "No verdict was returned by the boardroom service."}
            </p>
            {asList(session.unresolved || session.unresolved_issues).length > 0 && (
              <div className="mt-4">
                <h3 className="mb-1.5 text-[0.85rem] font-extrabold uppercase tracking-[0.08em] text-unclear">
                  Unresolved decisions
                </h3>
                <TextList items={session.unresolved || session.unresolved_issues} />
              </div>
            )}
          </Card>

          <div>
            <h2 className="mb-3 text-base font-bold">
              Agent reviews ({session.agents.length})
              {session.agents.length !== 7 && (
                <span className="ml-2 text-[0.88rem] font-semibold text-unclear">
                  (expected 7 — the API returned {session.agents.length})
                </span>
              )}
            </h2>
            <div className="grid gap-3.5 md:grid-cols-2 xl:grid-cols-3">
              {session.agents.map((agent, i) => (
                <AgentCard key={agent.id || agent.agent_key || agent.agent || agent.name || i} agent={agent} session={session} />
              ))}
            </div>
          </div>

          {asList(session.conditions).length > 0 && (
            <Card className="p-6">
              <h2 className="mb-3 text-base font-bold">Conditions</h2>
              <TextList items={session.conditions} />
            </Card>
          )}
          <ExchangeList title="Challenges" items={session.challenges} session={session} />
          <ExchangeList title="Responses" items={session.responses} session={session} />

          {timeline.length > 0 && (
            <Card className="p-6">
              <h2 className="mb-3 text-base font-bold">Timeline</h2>
              <ol className="grid gap-2.5">
                {timeline.map((entry, i) => (
                  <li key={i} className="flex gap-3 text-[0.93rem] text-muted-foreground">
                    <span className="mt-1.5 size-2 shrink-0 rounded-full bg-brand" aria-hidden="true" />
                    <span className="break-words">
                      {typeof entry === "object" && (entry.ts || entry.time || entry.at) && (
                        <time className="mr-2 text-faint">
                          {new Date(entry.ts || entry.time || entry.at).toLocaleString()}
                        </time>
                      )}
                      {typeof entry === "object" && entry.agent && (
                        <strong className="mr-1 text-foreground">{entry.agent}:</strong>
                      )}
                      {typeof entry === "object" ? entry.event || itemText(entry) : itemText(entry)}
                    </span>
                  </li>
                ))}
              </ol>
            </Card>
          )}
        </div>
      )}
    </section>
  );
}
