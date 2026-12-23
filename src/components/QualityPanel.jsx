/**
 * Quality — definition of done, acceptance criteria, test cases,
 * traceability matrix and coverage.
 * POST /api/quality/generate {project}
 * -> {definition_of_done, acceptance_criteria, test_cases, traceability,
 *     coverage, uncovered, source, model}
 * Each section and item is source-badged (Gemini vs fallback) and marked
 * as an AI suggestion until a human approves it elsewhere.
 */

import { useState } from "react";
import { ClipboardCheck, Loader2 } from "lucide-react";

import {
  EmptyState, ErrorState, LoadingState, OriginBadge, PanelHeader,
  ProgressBar, SourceBadge, TextList, asList, itemText,
} from "@/components/shared";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { generateQuality } from "@/lib/api";
import { cn } from "@/lib/utils";

function coveragePct(coverage) {
  if (typeof coverage === "number") return coverage <= 1 ? coverage * 100 : coverage;
  if (coverage && typeof coverage === "object") {
    for (const key of ["coverage_percent", "percent", "percentage", "overall_coverage_percent", "coverage", "score", "ratio"]) {
      if (typeof coverage[key] === "number") {
        return coverage[key] <= 1 ? coverage[key] * 100 : coverage[key];
      }
    }
    if (coverage.total) return (Number(coverage.covered || 0) / Number(coverage.total)) * 100;
  }
  return null;
}

function Section({ title, items, quality, emptyText }) {
  return (
    <Card className="p-6">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h2 className="text-base font-bold">{title}</h2>
        <SourceBadge payload={quality} />
        <OriginBadge approved={false} />
      </div>
      <TextList items={items} emptyText={emptyText} />
    </Card>
  );
}

function TestCases({ cases, quality }) {
  const list = asList(cases);
  return (
    <Card className="p-6">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h2 className="text-base font-bold">Test cases ({list.length})</h2>
        <SourceBadge payload={quality} />
        <OriginBadge approved={false} />
      </div>
      {list.length === 0 ? (
        <p className="text-[0.92rem] text-faint">No test cases returned.</p>
      ) : (
        <ul className="grid gap-3">
          {list.map((tc, i) => (
            <li key={tc?.id || i} className="rounded-2xl border border-white/[0.08] bg-black/25 p-4">
              <p className="flex flex-wrap items-center gap-2 font-semibold">
                {typeof tc === "object" ? tc.title || tc.name || `Test case ${i + 1}` : tc}
                {typeof tc === "object" && (tc.source || tc.model) && <SourceBadge payload={tc} />}
              </p>
              {typeof tc === "object" && (
                <dl className="mt-2 grid gap-1.5 text-[0.9rem] text-muted-foreground">
                  {tc.requirement_id || tc.requirementId || tc.requirement ? (
                    <div><dt className="inline font-bold text-foreground">Requirement: </dt>
                      <dd className="inline">{String(tc.requirement_id || tc.requirementId || tc.requirement)}</dd></div>
                  ) : null}
                  {tc.steps && (
                    <div><dt className="font-bold text-foreground">Steps</dt>
                      <dd><TextList items={tc.steps} /></dd></div>
                  )}
                  {tc.expected || tc.expected_result ? (
                    <div><dt className="inline font-bold text-foreground">Expected: </dt>
                      <dd className="inline">{itemText(tc.expected || tc.expected_result)}</dd></div>
                  ) : null}
                  {tc.priority && (
                    <div><dt className="inline font-bold text-foreground">Priority: </dt>
                      <dd className="inline">{String(tc.priority)}</dd></div>
                  )}
                </dl>
              )}
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function Traceability({ rows, project, quality }) {
  const list = asList(rows);
  const byId = Object.fromEntries((project.requirements || []).map((r) => [r.id, r]));
  // Normalise object-map shapes {reqId: [tests]} into rows too.
  const normalised = list.length
    ? list
    : rows && typeof rows === "object"
      ? Object.entries(rows).map(([requirement_id, tests]) => ({ requirement_id, tests }))
      : [];
  return (
    <Card className="p-6">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h2 className="text-base font-bold">Traceability matrix</h2>
        <SourceBadge payload={quality} />
      </div>
      {normalised.length === 0 ? (
        <p className="text-[0.92rem] text-faint">No traceability rows returned.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[560px] border-collapse text-left text-[0.9rem]">
            <caption className="sr-only">Requirement to test coverage traceability</caption>
            <thead>
              <tr className="border-b border-white/[0.12] text-muted-foreground">
                <th scope="col" className="py-2 pr-3 font-bold">Requirement</th>
                <th scope="col" className="py-2 pr-3 font-bold">Covered by</th>
                <th scope="col" className="py-2 font-bold">Status</th>
              </tr>
            </thead>
            <tbody>
              {normalised.map((row, i) => {
                const reqId = row?.requirement_id || row?.requirementId || row?.id || "";
                const req = byId[reqId];
                const coveredBy = asList(row?.tests || row?.test_cases || row?.test_ids || row?.covered_by || row?.criteria)
                  .map(itemText).join("; ");
                const status = row?.coverage_status || row?.status || (coveredBy ? "Covered" : "Uncovered");
                return (
                  <tr key={reqId || i} className="border-b border-white/[0.06] align-top">
                    <td className="py-2.5 pr-3">
                      <span className="font-semibold">{req ? req.title : itemText(row?.requirement || row) || reqId}</span>
                      {reqId && <span className="block text-[0.8rem] text-faint">{reqId}</span>}
                    </td>
                    <td className="py-2.5 pr-3 text-muted-foreground">{coveredBy || "—"}</td>
                    <td className={cn(
                      "py-2.5 font-semibold",
                      /uncover|missing|gap|not_eligible/i.test(status) ? "text-missing" : "text-confirmed"
                    )}>
                      {status}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

export default function QualityPanel({ project, onSaveArtifact }) {
  const [quality, setQuality] = useState(project.quality || null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  async function generate() {
    setBusy(true);
    setError(null);
    try {
      const data = await generateQuality(project);
      const next = data?.quality || data;
      if (!next || typeof next !== "object" ||
          (!next.definition_of_done && !next.acceptance_criteria && !next.test_cases &&
           !next.traceability && !next.traceability_matrix)) {
        throw new Error("The quality service returned no usable quality plan.");
      }
      setQuality(next);
      await onSaveArtifact("quality", next, "Quality plan generated",
        `${asList(next.test_cases).length} test cases, ${asList(next.uncovered_requirements || next.uncovered).length} uncovered.`);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  const pct = quality ? coveragePct(quality.coverage) : null;

  return (
    <section aria-label="Quality">
      <PanelHeader
        title="Quality"
        description={`Definition of done, acceptance criteria, test cases and traceability for “${project.title}” — generated from the requirements, labelled by source, and advisory until your team adopts them.`}
      >
        <Button onClick={generate} disabled={busy}>
          {busy ? <Loader2 className="animate-spin" /> : <ClipboardCheck />}
          {quality ? "Regenerate quality plan" : "Generate quality plan"}
        </Button>
      </PanelHeader>

      {error && (
        <div className="mb-4">
          <ErrorState title="Quality service unavailable" error={error} onRetry={generate} />
        </div>
      )}
      {busy && !quality && <LoadingState label="Building the quality plan from your requirements…" />}
      {!quality && !busy && !error && (
        <EmptyState
          title="No quality plan yet"
          description="Generate a definition of done, acceptance criteria and test cases traced back to each requirement, with coverage and uncovered gaps called out."
          action={<Button size="sm" onClick={generate}><ClipboardCheck /> Generate quality plan</Button>}
        />
      )}

      {quality && (
        <div className="grid gap-4">
          <Card className="p-6">
            <div className="mb-3 flex flex-wrap items-center gap-2">
              <h2 className="text-base font-bold">Coverage</h2>
              <SourceBadge payload={quality} />
            </div>
            {pct != null ? (
              <ProgressBar value={pct} label="Requirement coverage" />
            ) : (
              <p className="text-[0.93rem] text-faint">
                Coverage figure not reported by the quality service.
                {quality.coverage != null && ` Raw value: ${itemText(quality.coverage)}`}
              </p>
            )}
            <h3 className="mb-1.5 mt-4 text-[0.85rem] font-extrabold uppercase tracking-[0.08em] text-missing">
              Uncovered ({asList(quality.uncovered_requirements || quality.uncovered).length})
            </h3>
            <TextList
              items={quality.uncovered_requirements || quality.uncovered}
              emptyText="Nothing uncovered — every requirement the service checked has coverage."
            />
          </Card>

          <Section
            title="Definition of done"
            items={quality.definition_of_done}
            quality={quality}
            emptyText="No definition of done returned."
          />
          <Section
            title="Acceptance criteria"
            items={quality.acceptance_criteria}
            quality={quality}
            emptyText="No acceptance criteria returned."
          />
          <TestCases cases={quality.test_cases} quality={quality} />
          <Traceability rows={quality.traceability || quality.traceability_matrix} project={project} quality={quality} />
        </div>
      )}
    </section>
  );
}
