/**
 * Dashboard + Projects list. Every number is computed from the user's
 * saved projects in this browser — no placeholder or fake metrics.
 */

import { FolderOpen, Plus, Trash2 } from "lucide-react";

import { EmptyState, PanelHeader, SourceBadge } from "@/components/shared";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

export function projectCounts(project) {
  const counts = {
    confirmed: 0, unclear: 0, missing: 0, assumed: 0, out_of_scope: 0,
    contradictory: 0, suggested: 0, approved: 0, rejected: 0, pendingReview: 0,
  };
  for (const r of project.requirements || []) {
    if (counts[r.type] != null) counts[r.type] += 1;
    if (r.status === "approved") counts.approved += 1;
    if (r.status === "rejected") counts.rejected += 1;
    const review = r.reviewStatus || r.review_status;
    if (!review || review === "Pending") counts.pendingReview += 1;
  }
  return counts;
}

export function ProjectCard({ project, onOpen, onDelete, isCurrent }) {
  const counts = projectCounts(project);
  const answered = (project.questions || []).filter((q) => q.answer).length;
  return (
    <Card className="p-[22px]">
      <h3 className="mb-1.5 text-[1.02rem] font-bold tracking-[-0.01em]">{project.title}</h3>
      <p className="mb-2 flex flex-wrap items-center gap-2 text-[0.82rem] text-faint">
        <span>Updated {new Date(project.updatedAt).toLocaleString()}</span>
        <SourceBadge payload={project} />
        {isCurrent && (
          <span className="rounded-full border border-brand/50 px-2 py-px text-[0.72rem] font-extrabold uppercase tracking-[0.06em] text-brand">
            Open
          </span>
        )}
      </p>
      <div className="flex flex-wrap gap-x-3 gap-y-1 text-[0.85rem] font-semibold">
        <span className="text-confirmed">{counts.confirmed} confirmed</span>
        <span className="text-unclear">{counts.unclear} unclear</span>
        <span className="text-missing">{counts.missing} missing</span>
        <span className="text-assumed">{counts.assumed} assumed</span>
        <span className="text-outofscope">{counts.out_of_scope} out of scope</span>
        {counts.contradictory > 0 && (
          <span className="text-contradictory">{counts.contradictory} contradictory</span>
        )}
        {counts.suggested > 0 && (
          <span className="text-suggested">{counts.suggested} suggested</span>
        )}
      </div>
      <p className="mt-2 text-[0.85rem] text-muted-foreground">
        {answered}/{(project.questions || []).length} questions answered ·{" "}
        {counts.approved} approved · {project.ledger?.length || 0} ledger entries
        {project.proposal ? " · proposal generated" : ""}
        {project.boardroom ? " · boardroom reviewed" : ""}
        {project.quality ? " · quality plan generated" : ""}
      </p>
      <div className="mt-3.5 flex items-center justify-between">
        <Button size="sm" onClick={() => onOpen(project.id)}>Open</Button>
        <Button size="sm" variant="ghost" onClick={() => onDelete(project)}>
          <Trash2 /> Delete
        </Button>
      </div>
    </Card>
  );
}

export function ProjectsPanel({ projects, currentId, onOpen, onDelete, onNew }) {
  const sorted = [...projects].sort((a, b) => b.updatedAt.localeCompare(a.updatedAt));
  return (
    <section aria-label="Projects">
      <PanelHeader
        title="Projects"
        description="Projects analysed in this browser (guest mode included). Open one to continue in Analysis, Discovery, Proposal, Boardroom, Change, Quality, Ledger or Reports."
      >
        <Button onClick={onNew}><Plus /> New analysis</Button>
      </PanelHeader>
      {sorted.length === 0 ? (
        <EmptyState
          title="No saved projects yet"
          description="Analyse a client request and it will be saved here automatically — no account needed."
          action={<Button size="sm" onClick={onNew}><Plus /> Analyse a request</Button>}
        />
      ) : (
        <div className="grid grid-cols-[repeat(auto-fill,minmax(280px,1fr))] gap-3.5">
          {sorted.map((project) => (
            <ProjectCard
              key={project.id}
              project={project}
              isCurrent={project.id === currentId}
              onOpen={onOpen}
              onDelete={onDelete}
            />
          ))}
        </div>
      )}
    </section>
  );
}

export default function Dashboard({ projects, currentId, onOpen, onDelete, onNew, onNavigate }) {
  const totals = projects.reduce(
    (acc, p) => {
      const c = projectCounts(p);
      acc.requirements += (p.requirements || []).length;
      acc.approved += c.approved;
      acc.pendingReview += c.pendingReview;
      acc.contradictory += c.contradictory;
      acc.questions += (p.questions || []).length;
      acc.answered += (p.questions || []).filter((q) => q.answer).length;
      acc.ledger += p.ledger?.length || 0;
      if (p.proposal) acc.proposals += 1;
      if (p.boardroom) acc.boardrooms += 1;
      if (p.quality) acc.quality += 1;
      if (p.discovery) acc.discovery += 1;
      return acc;
    },
    {
      requirements: 0, approved: 0, pendingReview: 0, contradictory: 0,
      questions: 0, answered: 0, ledger: 0, proposals: 0, boardrooms: 0,
      quality: 0, discovery: 0,
    }
  );
  const recent = [...projects]
    .sort((a, b) => b.updatedAt.localeCompare(a.updatedAt))
    .slice(0, 3);

  const tiles = [
    { label: "Saved projects", value: projects.length, view: "projects" },
    { label: "Requirements analysed", value: totals.requirements, view: "analysis" },
    { label: "Human-approved", value: totals.approved, view: "analysis" },
    { label: "Awaiting review", value: totals.pendingReview, view: "analysis" },
    { label: "Contradictions flagged", value: totals.contradictory, view: "analysis" },
    {
      label: "Questions answered",
      value: totals.questions ? `${totals.answered}/${totals.questions}` : "0",
      view: "discovery",
    },
    { label: "Proposals generated", value: totals.proposals, view: "proposal" },
    { label: "Boardroom reviews", value: totals.boardrooms, view: "boardroom" },
    { label: "Quality plans", value: totals.quality, view: "quality" },
    { label: "Discovery interviews", value: totals.discovery, view: "discovery" },
    { label: "Ledger entries", value: totals.ledger, view: "ledger" },
  ];

  return (
    <section aria-label="Dashboard">
      <PanelHeader
        title="Dashboard"
        description="Real counts from your saved projects in this browser — nothing here is estimated or placeholder data."
      >
        <Button onClick={onNew}><Plus /> Analyse a request</Button>
      </PanelHeader>

      {projects.length === 0 ? (
        <EmptyState
          title="Nothing analysed yet"
          description="Paste a client request in Analysis (guest mode is fine) and your dashboard will fill with real project counts."
          action={<Button size="sm" onClick={onNew}><Plus /> Start an analysis</Button>}
        />
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3.5 md:grid-cols-3 xl:grid-cols-4">
            {tiles.map((tile) => (
              <button
                key={tile.label}
                type="button"
                onClick={() => onNavigate(tile.view)}
                className="bento-cell text-left"
                aria-label={`${tile.label}: ${tile.value}. Open ${tile.view}.`}
              >
                <span className="block text-[1.9rem] font-extrabold leading-[1.1] tracking-[-0.03em] text-brand">
                  {tile.value}
                </span>
                <span className="text-[0.88rem] font-semibold text-muted-foreground">{tile.label}</span>
              </button>
            ))}
          </div>

          <h2 className="mb-4 mt-10 flex items-center gap-2 text-[1.25rem] font-bold tracking-[-0.02em]">
            <FolderOpen className="size-5 text-brand" aria-hidden="true" /> Recent projects
          </h2>
          <div className="grid grid-cols-[repeat(auto-fill,minmax(280px,1fr))] gap-3.5">
            {recent.map((project) => (
              <ProjectCard
                key={project.id}
                project={project}
                isCurrent={project.id === currentId}
                onOpen={onOpen}
                onDelete={onDelete}
              />
            ))}
          </div>
        </>
      )}
    </section>
  );
}
