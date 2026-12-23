/**
 * Proposal — 24-section document.
 * POST /api/proposal/generate {project} -> {sections:[{key,title,content}], version, approval_status, source}
 * PUT  /api/proposal ; POST /api/proposal/section/regenerate
 * POST /api/reports/proposal/pdf -> PDF blob (Markdown fallback, labelled).
 * Edits are human content; regenerated sections are AI suggestions until
 * the approval status says otherwise — both are badged as such.
 */

import { useState } from "react";
import { Download, FileText, Loader2, Pencil, RefreshCw, Save, Sparkles } from "lucide-react";

import {
  EmptyState, ErrorState, LoadingState, OriginBadge, PanelHeader, SourceBadge,
} from "@/components/shared";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import {
  downloadProposalPdf, generateProposal, regenerateProposalSection, saveProposal,
} from "@/lib/api";
import { proposalMarkdown } from "@/lib/exports";
import { downloadTextFile, slugify } from "@/lib/http";
import { cn } from "@/lib/utils";

const EXPECTED_SECTIONS = 24;

export default function ProposalPanel({ project, onSaveArtifact }) {
  const [proposal, setProposal] = useState(project.proposal || null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState("");
  const [editingKey, setEditingKey] = useState(null);
  const [editText, setEditText] = useState("");
  const [dirty, setDirty] = useState(false);
  const [approver, setApprover] = useState("");
  const [approvalChoice, setApprovalChoice] = useState("Approved");

  const sections = Array.isArray(proposal?.sections) ? proposal.sections : [];
  const approval = proposal?.approval_status || proposal?.approvalStatus || "";
  const humanApproved = /approved/i.test(approval);

  async function persist(next, action, detail) {
    setProposal(next);
    await onSaveArtifact("proposal", next, action, detail);
  }

  async function generate() {
    setBusy("generate");
    setError(null);
    setNotice("");
    try {
      const data = await generateProposal(project);
      const next = data?.proposal || data;
      if (!next || !Array.isArray(next.sections) || !next.sections.length) {
        throw new Error("The proposal service returned no sections.");
      }
      setDirty(false);
      await persist(next, "Proposal generated",
        `${next.sections.length} sections, version ${next.version ?? "—"}, approval ${next.approval_status ?? "not reported"}.`);
    } catch (err) {
      setError(err);
    } finally {
      setBusy("");
    }
  }

  async function save() {
    setBusy("save");
    setError(null);
    setNotice("");
    try {
      const data = await saveProposal(proposal, project);
      const next = data?.proposal || { ...proposal, ...(data || {}) };
      setDirty(false);
      await persist(next, "Proposal saved", `Version ${next.version ?? "—"}.`);
      setNotice("Proposal saved to the server.");
    } catch (err) {
      // Keep the local copy, but say plainly the server save failed.
      await onSaveArtifact("proposal", proposal, "Proposal edited (local only)",
        "Server save failed; edits kept in this browser.");
      setError(err);
      setNotice("Edits are kept in this browser only — the server save did not succeed.");
    } finally {
      setBusy("");
    }
  }

  async function regenerate(section) {
    const key = section.key || section.title;
    setBusy(`regen:${key}`);
    setError(null);
    try {
      const data = await regenerateProposalSection({
        project, proposal, section_key: section.key, section,
      });
      const replacement = data?.section || data;
      const content = replacement?.content ?? replacement?.body;
      if (typeof content !== "string" || !content.trim()) {
        throw new Error("The regeneration service returned no content for this section.");
      }
      const next = {
        ...proposal,
        sections: sections.map((s) =>
          (s.key || s.title) === key
            ? { ...s, content, source: replacement.source ?? data?.source, model: replacement.model ?? data?.model, fallback: replacement.fallback ?? data?.fallback, editedByHuman: false }
            : s
        ),
      };
      setDirty(true);
      await persist(next, "Proposal section regenerated", String(section.title || key));
    } catch (err) {
      setError(err);
    } finally {
      setBusy("");
    }
  }

  function applyEdit(section) {
    const key = section.key || section.title;
    const next = {
      ...proposal,
      sections: sections.map((s) =>
        (s.key || s.title) === key ? { ...s, content: editText, editedByHuman: true } : s
      ),
    };
    setEditingKey(null);
    setDirty(true);
    persist(next, "Proposal section edited", String(section.title || key));
  }

  /** Explicit human approval — the only path that can approve a proposal.
   *  Requires a named human; the API records who and when. */
  async function recordApproval() {
    if (!approver.trim()) return;
    setBusy("approve");
    setError(null);
    setNotice("");
    try {
      const data = await saveProposal(proposal, project, {
        status: approvalChoice,
        approved_by: approver.trim(),
      });
      const next = data?.proposal || proposal;
      setDirty(false);
      await persist(next, `Proposal ${approvalChoice.toLowerCase()}`,
        `Recorded by ${approver.trim()}.`);
      setNotice(`Approval recorded: ${approvalChoice} by ${approver.trim()}.`);
    } catch (err) {
      setError(err);
      setNotice("Approval was NOT recorded — the server rejected or could not be reached.");
    } finally {
      setBusy("");
    }
  }

  async function exportPdf() {
    setBusy("pdf");
    setNotice("");
    try {
      const filename = await downloadProposalPdf(project, proposal);
      setNotice(`Proposal PDF downloaded (${filename}).`);
    } catch (err) {
      downloadTextFile(`${slugify(project.title)}-proposal.md`, proposalMarkdown(project, proposal));
      setNotice(
        `PDF report unavailable (${err.message}) — downloaded a Markdown copy instead. It is not a PDF.`
      );
    } finally {
      setBusy("");
    }
  }

  return (
    <section aria-label="Proposal">
      <PanelHeader
        title="Proposal"
        description={`The ${EXPECTED_SECTIONS}-section proposal for “${project.title}”. Generated sections are AI suggestions until a human approves them; your edits are marked as human content.`}
      >
        <div className="flex flex-wrap gap-2">
          <Button onClick={generate} disabled={busy === "generate"}>
            {busy === "generate" ? <Loader2 className="animate-spin" /> : <Sparkles />}
            {proposal ? "Regenerate proposal" : "Generate proposal"}
          </Button>
          {proposal && (
            <>
              <Button variant="ghost" onClick={save} disabled={busy === "save" || !dirty}>
                {busy === "save" ? <Loader2 className="animate-spin" /> : <Save />}
                Save{dirty ? " (unsaved edits)" : ""}
              </Button>
              <Button variant="ghost" onClick={exportPdf} disabled={busy === "pdf"}>
                {busy === "pdf" ? <Loader2 className="animate-spin" /> : <FileText />}
                Export PDF
              </Button>
              <Button
                variant="ghost"
                onClick={() => {
                  downloadTextFile(`${slugify(project.title)}-proposal.md`, proposalMarkdown(project, proposal));
                  setNotice("Markdown proposal downloaded.");
                }}
              >
                <Download /> Markdown
              </Button>
            </>
          )}
        </div>
      </PanelHeader>

      {notice && <p role="status" className="mb-4 text-[0.92rem] text-muted-foreground">{notice}</p>}
      {error && (
        <div className="mb-4">
          <ErrorState title="Proposal service problem" error={error} onRetry={proposal ? save : generate} />
        </div>
      )}
      {busy === "generate" && !proposal && (
        <LoadingState label="Generating the proposal — Gemini writes, the fallback covers if it is unavailable; the result will be labelled either way…" />
      )}

      {!proposal && busy !== "generate" && !error && (
        <EmptyState
          title="No proposal yet"
          description="Generate the 24-section proposal from the analysed requirements, discovery answers and approvals. You can edit every section afterwards."
          action={<Button size="sm" onClick={generate}><Sparkles /> Generate proposal</Button>}
        />
      )}

      {proposal && (
        <>
          <Card className="mb-4 flex flex-wrap items-center gap-x-5 gap-y-2 p-5">
            <span className="text-[0.92rem] text-muted-foreground">
              Version <strong className="text-foreground">{proposal.version ?? "not reported"}</strong>
            </span>
            <span className="text-[0.92rem] text-muted-foreground">
              Sections <strong className="text-foreground">{sections.length}</strong>
              {sections.length !== EXPECTED_SECTIONS && (
                <span className="text-unclear"> (expected {EXPECTED_SECTIONS} — the API returned {sections.length})</span>
              )}
            </span>
            <span className="text-[0.92rem] text-muted-foreground">
              Approval <strong className="text-foreground">{approval || "not reported"}</strong>
            </span>
            <SourceBadge payload={proposal} />
            <OriginBadge approved={humanApproved} />
            {proposal.advisory && (
              <span className="w-full text-[0.85rem] text-faint">{proposal.advisory}</span>
            )}
            <form
              className="flex w-full flex-wrap items-center gap-2 border-t border-white/[0.08] pt-3"
              onSubmit={(e) => { e.preventDefault(); recordApproval(); }}
            >
              <label htmlFor="proposal-approver" className="text-sm font-semibold">
                Human approval
              </label>
              <Input
                id="proposal-approver"
                value={approver}
                onChange={(e) => setApprover(e.target.value)}
                placeholder="Approver's name (required)"
                className="min-w-[200px] flex-1"
              />
              <label htmlFor="proposal-approval-status" className="sr-only">Approval decision</label>
              <select
                id="proposal-approval-status"
                className="bb-select"
                value={approvalChoice}
                onChange={(e) => setApprovalChoice(e.target.value)}
              >
                {["Approved", "Approved with conditions", "Rejected", "Pending"].map((status) => (
                  <option key={status} value={status}>{status}</option>
                ))}
              </select>
              <Button type="submit" size="sm" disabled={busy === "approve" || !approver.trim()}>
                {busy === "approve" ? <Loader2 className="animate-spin" /> : null}
                Record decision
              </Button>
            </form>
          </Card>

          <div className="grid gap-3">
            {sections.map((section, i) => {
              const key = section.key || section.title || `section-${i}`;
              const isEditing = editingKey === key;
              const sectionSource = section.source || section.model ? section : proposal;
              return (
                <Card key={key} className="p-5">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <h2 className="text-base font-bold">
                      {i + 1}. {section.title || section.key || `Section ${i + 1}`}
                    </h2>
                    <div className="flex flex-wrap gap-1.5">
                      <SourceBadge payload={sectionSource} />
                      <OriginBadge approved={humanApproved || section.editedByHuman === true || section.source === "human_edit"} />
                    </div>
                  </div>
                  {isEditing ? (
                    <div className="mt-3">
                      <label htmlFor={`proposal-edit-${i}`} className="sr-only">
                        Edit section {section.title || i + 1}
                      </label>
                      <Textarea
                        id={`proposal-edit-${i}`}
                        rows={8}
                        value={editText}
                        onChange={(e) => setEditText(e.target.value)}
                        autoFocus
                      />
                      <div className="mt-3 flex flex-wrap gap-2">
                        <Button size="sm" onClick={() => applyEdit(section)}>
                          <Save /> Apply edit
                        </Button>
                        <Button size="sm" variant="ghost" onClick={() => setEditingKey(null)}>
                          Cancel
                        </Button>
                      </div>
                    </div>
                  ) : (
                    <>
                      <div className="mt-2 whitespace-pre-wrap break-words text-[0.95rem] text-muted-foreground">
                        {section.content || section.body || (
                          <span className="italic text-faint">No content returned for this section.</span>
                        )}
                      </div>
                      <div className="mt-3.5 flex flex-wrap gap-2">
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => { setEditingKey(key); setEditText(section.content || section.body || ""); }}
                        >
                          <Pencil /> Edit
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          disabled={busy === `regen:${key}`}
                          onClick={() => regenerate(section)}
                        >
                          {busy === `regen:${key}` ? <Loader2 className="animate-spin" /> : <RefreshCw />}
                          Regenerate section
                        </Button>
                      </div>
                    </>
                  )}
                </Card>
              );
            })}
          </div>
          <p className={cn("mt-4 text-[0.88rem] text-faint")}>
            Regenerated text replaces the section as an AI suggestion — review it before saving or approving.
          </p>
        </>
      )}
    </section>
  );
}
