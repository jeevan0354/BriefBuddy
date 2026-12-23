/**
 * Change intelligence — impact simulator, drift timeline, version compare.
 * POST /api/change/impact | /api/change/compare | /api/change/drift
 * Payloads are sent with several tolerant keys ({project, change, message,
 * before, after, baseline, current}) so the concurrently-built backend can
 * pick what it needs. Results render defensively and always carry a
 * Gemini-vs-fallback source badge; failures show a labelled error.
 */

import { useState } from "react";
import { GitCompareArrows, Loader2, Radar, Waves } from "lucide-react";

import {
  ErrorState, OriginBadge, PanelHeader, SourceBadge, TextList, asList, itemText,
} from "@/components/shared";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import { changeCompare, changeDrift, changeImpact } from "@/lib/api";

const SCALAR_KEYS = [
  ["summary", "Summary"], ["verdict", "Verdict"], ["impact_level", "Impact level"],
  ["impactLevel", "Impact level"], ["severity", "Severity"], ["risk", "Risk"],
  ["effort", "Effort"], ["cost_impact", "Cost impact"], ["timeline_impact", "Timeline impact"],
  ["drift_score", "Drift score"], ["driftScore", "Drift score"], ["score", "Score"],
];
const LIST_KEYS = [
  ["directly_affected", "Directly affected requirements"],
  ["indirectly_affected", "Indirectly affected (via dependencies)"],
  ["affected_requirements", "Affected requirements"],
  ["affected", "Affected items"],
  ["affected_features", "Affected features"],
  ["affected_deliverables", "Affected deliverables"],
  ["drift_indicators", "Drift indicators"],
  ["added", "Added"], ["removed", "Removed"], ["changed", "Changed"],
  ["new_requirements", "New requirements"],
  ["dependencies", "Dependency effects"],
  ["risks", "Risks"], ["recommendations", "Recommendations"],
  ["flagged", "Flagged as scope change"], ["covered", "Already covered"],
  ["events", "Events"], ["timeline", "Timeline"], ["history", "History"],
  ["differences", "Differences"], ["unresolved", "Unresolved"],
];

function ResultView({ title, result }) {
  if (!result) return null;
  const data = result.result || result.impact || result.diff || result.drift || result;
  const scalars = SCALAR_KEYS.filter(([k]) => data[k] != null && data[k] !== "");
  const lists = LIST_KEYS.filter(([k]) => asList(data[k]).length > 0);
  const known = new Set([...SCALAR_KEYS, ...LIST_KEYS].map(([k]) => k));
  const extra = Object.entries(data).filter(
    ([k, v]) => !known.has(k) &&
      !["source", "model", "fallback", "provider", "llm", "meta", "narrative", "change", "estimates", "what_if", "advisory"].includes(k) &&
      v != null && v !== ""
  );
  return (
    <Card className="p-6" aria-label={title}>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h2 className="text-base font-bold">{title}</h2>
        <SourceBadge payload={data} />
        <OriginBadge approved={false} />
      </div>
      {scalars.length === 0 && lists.length === 0 && extra.length === 0 && (
        <p className="text-[0.93rem] text-faint">
          The service responded without detail fields the UI can display.
        </p>
      )}
      <dl className="grid gap-2">
        {scalars.map(([key, label]) => (
          <div key={key} className="flex flex-wrap gap-x-3 text-[0.94rem]">
            <dt className="font-bold">{label}:</dt>
            <dd className="whitespace-pre-wrap break-words text-muted-foreground">{itemText(data[key])}</dd>
          </div>
        ))}
      </dl>
      {data.advisory && <p className="mt-2 text-[0.88rem] text-faint">{data.advisory}</p>}
      {data.narrative && (
        <div className="mt-3 rounded-2xl border border-white/[0.08] bg-black/25 p-4">
          <p className="flex flex-wrap items-center gap-2 font-bold">
            Assessment <SourceBadge payload={data.narrative} />
          </p>
          {data.narrative.summary && (
            <p className="mt-1.5 whitespace-pre-wrap break-words text-[0.93rem] text-muted-foreground">
              {data.narrative.summary}
            </p>
          )}
          {asList(data.narrative.risks).length > 0 && (
            <div className="mt-2">
              <h3 className="mb-1 text-[0.8rem] font-extrabold uppercase tracking-[0.08em] text-missing">Risks</h3>
              <TextList items={data.narrative.risks} />
            </div>
          )}
          {asList(data.narrative.recommendations).length > 0 && (
            <div className="mt-2">
              <h3 className="mb-1 text-[0.8rem] font-extrabold uppercase tracking-[0.08em] text-confirmed">Recommendations</h3>
              <TextList items={data.narrative.recommendations} />
            </div>
          )}
        </div>
      )}
      {data.estimates && (
        <div className="mt-3 rounded-2xl border border-white/[0.08] bg-black/25 p-4">
          <p className="font-bold">Estimates</p>
          <p className="mt-1 text-[0.88rem] text-faint">{data.estimates.label}</p>
          <ul className="mt-2 grid list-disc gap-1 pl-5 text-[0.93rem] text-muted-foreground">
            <li>Effort units: {data.estimates.effort_units}</li>
            <li>Timeline impact: {data.estimates.timeline_impact_days?.min}–{data.estimates.timeline_impact_days?.max} developer-days (estimate)</li>
            <li>Scope delta: {data.estimates.scope_delta_percent}%</li>
            <li>Cost impact: {data.estimates.cost_impact?.level} — {data.estimates.cost_impact?.note}</li>
            <li>Risk impact: {data.estimates.risk_impact?.level} — {data.estimates.risk_impact?.reason}</li>
          </ul>
          <TextList items={data.estimates.assumptions} className="mt-2" />
        </div>
      )}
      <div className="mt-3 grid gap-4">
        {lists.map(([key, label]) => (
          <div key={key}>
            <h3 className="mb-1.5 text-[0.85rem] font-extrabold uppercase tracking-[0.08em] text-muted-foreground">
              {label}
            </h3>
            {key === "timeline" || key === "events" || key === "history" ? (
              <ol className="grid gap-2">
                {asList(data[key]).map((entry, i) => (
                  <li key={i} className="flex gap-3 text-[0.93rem] text-muted-foreground">
                    <span className="mt-1.5 size-2 shrink-0 rounded-full bg-brand" aria-hidden="true" />
                    <span className="break-words">
                      {typeof entry === "object" && (entry.ts || entry.time || entry.at || entry.date) && (
                        <time className="mr-2 text-faint">
                          {new Date(entry.ts || entry.time || entry.at || entry.date).toLocaleString()}
                        </time>
                      )}
                      {itemText(entry)}
                    </span>
                  </li>
                ))}
              </ol>
            ) : (
              <TextList items={data[key]} />
            )}
          </div>
        ))}
        {extra.map(([key, value]) => (
          <div key={key}>
            <h3 className="mb-1.5 text-[0.85rem] font-extrabold uppercase tracking-[0.08em] text-muted-foreground">
              {key.replace(/_/g, " ")}
            </h3>
            {Array.isArray(value) ? (
              <TextList items={value} />
            ) : (
              <p className="whitespace-pre-wrap break-words text-[0.93rem] text-muted-foreground">
                {itemText(value)}
              </p>
            )}
          </div>
        ))}
      </div>
    </Card>
  );
}

export default function ChangePanel({ project, projects = [], onSaveArtifact }) {
  const [changeText, setChangeText] = useState("");
  const [compareId, setCompareId] = useState("");
  const [busy, setBusy] = useState("");
  const [errors, setErrors] = useState({});
  const [results, setResults] = useState(project.change || {});

  async function run(kind, fn, payload, ledgerDetail) {
    setBusy(kind);
    setErrors((e) => ({ ...e, [kind]: null }));
    try {
      const data = await fn(payload);
      const next = { ...results, [kind]: data?.result || data, updatedAt: new Date().toISOString() };
      setResults(next);
      await onSaveArtifact("change", next, `Change ${kind} run`, ledgerDetail);
    } catch (err) {
      setErrors((e) => ({ ...e, [kind]: err }));
    } finally {
      setBusy("");
    }
  }

  const runImpact = () =>
    run("impact", changeImpact,
      {
        project,
        change: { type: "modify", description: changeText.trim() },
        message: changeText.trim(),
      },
      changeText.trim().slice(0, 160));
  const runDrift = () =>
    run("drift", changeDrift,
      { project },
      "Drift checked against the recorded baseline/ledger.");
  const compareTarget = projects.find((p) => p.id === compareId) || null;
  const runCompare = () =>
    compareTarget &&
    run("compare", changeCompare,
      { before: compareTarget, after: project },
      `Compared “${compareTarget.title}” (before) with “${project.title}” (after).`);

  return (
    <section aria-label="Change intelligence">
      <PanelHeader
        title="Change"
        description={`Simulate scope changes against “${project.title}”, compare a new client message with the agreed baseline, and check drift from the recorded decisions.`}
      />

      <div className="grid gap-4">
        <Card className="p-6">
          <h2 className="mb-1.5 flex items-center gap-2 text-base font-bold">
            <Waves className="size-5 text-brand" aria-hidden="true" /> Impact simulator
          </h2>
          <p className="mb-3 text-[0.92rem] text-muted-foreground">
            Describe a proposed change. The result estimates affected requirements,
            dependencies, effort and risk — an AI suggestion, not an approval.
          </p>
          <label htmlFor="change-input" className="sr-only">Proposed change</label>
          <Textarea
            id="change-input"
            rows={4}
            value={changeText}
            onChange={(e) => setChangeText(e.target.value)}
            placeholder="e.g. Add UPI refunds and a Hindi language option before launch…"
            className="min-h-[90px] resize-y"
          />
          <div className="mt-3">
            <Button size="sm" onClick={runImpact} disabled={busy === "impact" || changeText.trim().length < 10}>
              {busy === "impact" ? <Loader2 className="animate-spin" /> : <Waves />} Simulate impact
            </Button>
            {changeText.trim().length > 0 && changeText.trim().length < 10 && (
              <span className="ml-3 text-[0.88rem] text-faint">Describe the change in a bit more detail.</span>
            )}
          </div>
        </Card>
        {errors.impact && <ErrorState title="Impact simulation unavailable" error={errors.impact} onRetry={runImpact} />}
        <ResultView title="Impact result" result={results.impact} />

        <Card className="p-6">
          <h2 className="mb-1.5 flex items-center gap-2 text-base font-bold">
            <GitCompareArrows className="size-5 text-brand" aria-hidden="true" /> Compare with baseline
          </h2>
          <p className="mb-3 text-[0.92rem] text-muted-foreground">
            Compare this project (after) against another saved project or earlier
            version (before) to surface added, removed and changed requirements,
            questions and proposal sections.
          </p>
          {projects.filter((p) => p.id !== project.id).length === 0 ? (
            <p className="text-[0.92rem] text-faint">
              No other saved project to compare against yet — analyse another
              request or version and it will appear here.
            </p>
          ) : (
            <div className="flex flex-wrap items-center gap-2">
              <label htmlFor="compare-select" className="text-sm font-semibold">
                Compare against
              </label>
              <select
                id="compare-select"
                className="bb-select"
                value={compareId}
                onChange={(e) => setCompareId(e.target.value)}
              >
                <option value="">Choose a saved project…</option>
                {projects
                  .filter((p) => p.id !== project.id)
                  .map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.title} · {new Date(p.updatedAt).toLocaleDateString()}
                    </option>
                  ))}
              </select>
              <Button size="sm" onClick={runCompare} disabled={busy === "compare" || !compareTarget}>
                {busy === "compare" ? <Loader2 className="animate-spin" /> : <GitCompareArrows />} Compare
              </Button>
            </div>
          )}
        </Card>
        {errors.compare && <ErrorState title="Compare unavailable" error={errors.compare} onRetry={runCompare} />}
        <ResultView title="Comparison result" result={results.compare} />

        <Card className="p-6">
          <h2 className="mb-1.5 flex items-center gap-2 text-base font-bold">
            <Radar className="size-5 text-brand" aria-hidden="true" /> Drift timeline
          </h2>
          <p className="mb-3 text-[0.92rem] text-muted-foreground">
            Checks how far the current brief has drifted from the original request and the
            hash-chained decision ledger ({project.ledger?.length || 0} entries recorded).
          </p>
          <Button size="sm" onClick={runDrift} disabled={busy === "drift"}>
            {busy === "drift" ? <Loader2 className="animate-spin" /> : <Radar />} Check drift
          </Button>
        </Card>
        {errors.drift && <ErrorState title="Drift check unavailable" error={errors.drift} onRetry={runDrift} />}
        <ResultView title="Drift result" result={results.drift} />
      </div>
    </section>
  );
}
