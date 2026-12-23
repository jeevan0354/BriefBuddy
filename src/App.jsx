import { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowLeft,
  BadgeCheck,
  Check,
  CircleHelp,
  ClipboardList,
  Copy,
  Cpu,
  Download,
  FileText,
  Hash,
  Loader2,
  Network,
  Pencil,
  SearchX,
  ShieldCheck,
  Swords,
  Upload,
  Workflow,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import {
  REVIEW_STATUSES,
  analyzeRequest,
  askBrief,
  checkScopeCreep,
  downloadPdf,
  getHealth,
  ingestFile,
  reviewRequirement,
  runWhatIf,
  saveProjectRemote,
} from "@/lib/api";
import { logout as authLogout, restoreSession } from "@/lib/auth";
import { briefMarkdown } from "@/lib/exports";
import AppShell from "@/components/AppShell";
import AuthPanel from "@/components/AuthPanel";
import BoardroomPanel from "@/components/BoardroomPanel";
import ChangePanel from "@/components/ChangePanel";
import Dashboard, { ProjectsPanel } from "@/components/Dashboard";
import DiscoveryPanel from "@/components/DiscoveryPanel";
import LedgerPanel from "@/components/LedgerPanel";
import ProposalPanel from "@/components/ProposalPanel";
import QualityPanel from "@/components/QualityPanel";
import ReportsPanel from "@/components/ReportsPanel";
import SettingsPanel from "@/components/SettingsPanel";
import { OriginBadge, ProjectRequired, SourceBadge } from "@/components/shared";
import {
  CATEGORY_LABELS,
  WHAT_IF_OPTIONS,
  briefSections,
  buildDebate,
  buildDependencies,
  rippleDependents,
  riskAssessment,
} from "@/lib/intelligence";
import { addLedgerEntry } from "@/lib/ledger";
import { cn } from "@/lib/utils";

const STORE_KEY = "briefbuddy.projects.v1";

const AGENTS = [
  { name: "Supervisor", role: "Coordinates the analysis", icon: Network },
  { name: "Requirements", role: "Extracts confirmed scope", icon: ClipboardList },
  { name: "Ambiguity", role: "Flags vague wording", icon: CircleHelp },
  { name: "Missing Info", role: "Finds undecided items", icon: SearchX },
  { name: "Tech Advisor", role: "Matches stack to features", icon: Cpu },
  { name: "Evidence Auditor", role: "Quotes + hash-chained ledger", icon: ShieldCheck },
];

/** Map a backend progress agent label onto one of the six known agents. */
function matchAgent(label) {
  const text = String(label || "").toLowerCase();
  if (!text) return null;
  if (text.includes("supervis") || text.includes("coordinat")) return "Supervisor";
  if (text.includes("requirement") || text.includes("extract")) return "Requirements";
  if (text.includes("ambigu") || text.includes("unclear") || text.includes("clarif")) return "Ambiguity";
  if (text.includes("missing")) return "Missing Info";
  if (text.includes("tech") || text.includes("stack")) return "Tech Advisor";
  if (text.includes("evidence") || text.includes("audit") || text.includes("ledger")) return "Evidence Auditor";
  const exact = AGENTS.find((a) => a.name.toLowerCase() === text);
  return exact ? exact.name : null;
}

function loadProjects() {
  try {
    const raw = localStorage.getItem(STORE_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function persistProjects(projects) {
  try {
    localStorage.setItem(STORE_KEY, JSON.stringify(projects));
  } catch {
    /* storage full/blocked: app still works in-memory */
  }
}

function clone(value) {
  return JSON.parse(JSON.stringify(value));
}

function countBy(project) {
  const counts = {
    confirmed: 0, unclear: 0, missing: 0, assumed: 0, out_of_scope: 0,
    contradictory: 0, suggested: 0,
    approved: 0, rejected: 0,
  };
  for (const r of project.requirements) {
    if (counts[r.type] != null) counts[r.type] += 1;
    if (r.status === "approved") counts.approved += 1;
    if (r.status === "rejected") counts.rejected += 1;
  }
  return counts;
}

function answerFor(project, requirementId) {
  const q = project.questions.find((x) => x.requirementId === requirementId);
  return q && q.answer ? q.answer : "";
}

export default function App() {
  const [projects, setProjects] = useState(loadProjects);
  const [currentId, setCurrentId] = useState(null);
  const [requestText, setRequestText] = useState("");
  const [analysing, setAnalysing] = useState(false);
  const [progress, setProgress] = useState([]);
  const [inputError, setInputError] = useState("");
  const [filter, setFilter] = useState("all");
  const [tab, setTab] = useState("requirements");
  const [editingId, setEditingId] = useState(null);
  const [editText, setEditText] = useState("");
  const [customAnswers, setCustomAnswers] = useState({});
  const [verifyState, setVerifyState] = useState(null);
  const [briefHint, setBriefHint] = useState("");
  const [pdfBusy, setPdfBusy] = useState(false);
  // App-shell state. Default view is Analysis so the core guest flow
  // (paste request -> analyse) is exactly where it always was.
  const [view, setView] = useState("analysis");
  const [user, setUser] = useState(null);
  const [authMode, setAuthMode] = useState("login");
  const [health, setHealth] = useState(null);
  const [healthError, setHealthError] = useState(null);
  const [uploadState, setUploadState] = useState(null);

  const projectsRef = useRef(projects);
  const requestRef = useRef(null);
  const savedRef = useRef(null);

  useEffect(() => {
    projectsRef.current = projects;
  }, [projects]);

  const refreshHealth = async () => {
    try {
      const data = await getHealth();
      setHealth(data);
      setHealthError(null);
      return data;
    } catch (err) {
      setHealth(null);
      setHealthError(err);
      throw err;
    }
  };

  // Restore optional session + Gemini/backend status on load. Guest mode
  // needs neither; failures only change the labels shown.
  useEffect(() => {
    let cancelled = false;
    restoreSession().then((restored) => {
      if (!cancelled && restored) setUser(restored);
    });
    refreshHealth().catch(() => { /* status pill shows unreachable */ });
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const current = useMemo(
    () => projects.find((p) => p.id === currentId) || null,
    [projects, currentId]
  );

  const commitProjects = (next) => {
    projectsRef.current = next;
    setProjects(next);
    persistProjects(next);
  };

  /**
   * Apply a mutation to a project, append a ledger entry, persist locally
   * and best-effort sync to the backend (MongoDB via FastAPI).
   */
  async function mutateProject(id, apply, ledgerAction, ledgerDetail) {
    const existing = projectsRef.current.find((p) => p.id === id);
    if (!existing) return;
    const nextProject = clone(existing);
    apply(nextProject);
    if (ledgerAction) {
      const detail =
        typeof ledgerDetail === "function" ? ledgerDetail(nextProject) : ledgerDetail;
      try {
        await addLedgerEntry(nextProject.ledger, ledgerAction, detail);
      } catch {
        /* crypto.subtle needs a secure context; mutation still applies */
      }
    }
    nextProject.updatedAt = new Date().toISOString();
    commitProjects(
      projectsRef.current.map((p) => (p.id === id ? nextProject : p))
    );
    saveProjectRemote(nextProject);
  }

  function showHome() {
    setCurrentId(null);
    setView("analysis");
    window.scrollTo({ top: 0 });
  }

  function navigate(nextView) {
    setView(nextView);
    window.scrollTo({ top: 0 });
  }

  function openProject(id, targetView = "analysis") {
    setCurrentId(id);
    setFilter("all");
    setTab("requirements");
    setEditingId(null);
    setVerifyState(null);
    setBriefHint("");
    setView(targetView);
    window.scrollTo({ top: 0 });
  }

  function handleNewProject() {
    showHome();
    setTimeout(() => requestRef.current?.focus(), 50);
  }

  /** Persist a generated artifact (proposal/boardroom/quality/…) on the
   *  current project with a ledger entry. Panels call this. */
  async function saveArtifact(field, value, ledgerAction, ledgerDetail) {
    if (!currentId) return;
    await mutateProject(
      currentId,
      (p) => { p[field] = value; },
      ledgerAction,
      ledgerDetail
    );
  }

  function handleSignOut() {
    authLogout();
    setUser(null);
    navigate("analysis");
  }

  function deleteProject(project) {
    if (
      !window.confirm(
        `Delete project “${project.title}”? This cannot be undone.`
      )
    ) {
      return;
    }
    commitProjects(projectsRef.current.filter((p) => p.id !== project.id));
    if (currentId === project.id) setCurrentId(null);
  }

  async function handleAnalyse() {
    const text = requestText.trim();
    setInputError("");
    if (text.length < 20) {
      setInputError(
        "Please paste a fuller client request (at least a couple of sentences) so there is something real to analyse."
      );
      return;
    }
    setAnalysing(true);
    setProgress([]);
    try {
      const result = await analyzeRequest(text, (event) => {
        setProgress((prev) => [...prev, event]);
      });
      const now = new Date().toISOString();
      const project = {
        id: `p${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`,
        title: result.title,
        request: text,
        summary: result.summary,
        features: result.features,
        requirements: result.requirements,
        questions: result.questions,
        tech: result.tech,
        counts: result.counts,
        debate:
          result.debate ||
          buildDebate(result.requirements, result.questions, result.tech, result.features),
        dependencies: result.dependencies || buildDependencies(result.requirements),
        risk:
          result.risk ||
          riskAssessment(result.requirements, result.questions, result.features),
        source: result.source,
        ...(result.model ? { model: result.model } : {}),
        ledger: [],
        createdAt: now,
        updatedAt: now,
      };
      try {
        await addLedgerEntry(
          project.ledger,
          "Analysis completed",
          `${result.counts.confirmed} confirmed, ${result.counts.unclear} unclear, ` +
            `${result.counts.missing} missing, ${result.counts.assumed || 0} assumed/risky, ` +
            `${result.counts.out_of_scope || 0} out of scope, ${result.counts.contradictory || 0} contradictory, ` +
            `${result.counts.suggested || 0} suggested from the submitted client request. ` +
            `Analysed by ${result.source || "BriefBuddy agents"}.`
        );
        if (project.debate?.verdict) {
          await addLedgerEntry(
            project.ledger,
            "Agent debate",
            `Debate Arena outcome — ${project.debate.verdict}` +
              (project.debate.dissent?.length
                ? ` Dissent recorded: ${project.debate.dissent.join("; ")}`
                : "")
          );
        }
      } catch {
        /* secure-context only; project still saves */
      }
      commitProjects([...projectsRef.current, project]);
      saveProjectRemote(project);
      setRequestText("");
      openProject(project.id);
    } catch (err) {
      setInputError(
        err?.message || "Analysis failed. Please try again with a fuller request."
      );
    } finally {
      setAnalysing(false);
    }
  }

  const charCount = requestText.trim().length;
  const charHint =
    charCount === 0
      ? "Analysed by BriefBuddy's Gemini AI agents. Projects are saved in this browser."
      : `${charCount} characters${
          charCount < 20 ? " — add a bit more detail to analyse." : " — ready to analyse."
        }`;

  // Agent progress: last mentioned agent is running, earlier ones are done.
  const mentionedAgents = progress.map((e) => matchAgent(e.agent)).filter(Boolean);
  const runningAgent = analysing
    ? mentionedAgents[mentionedAgents.length - 1] || "Supervisor"
    : null;
  const doneAgents = new Set(mentionedAgents.filter((a) => a !== runningAgent));

  const sortedProjects = [...projects].sort((a, b) =>
    b.updatedAt.localeCompare(a.updatedAt)
  );

  return (
    <AppShell
      view={view}
      onNavigate={navigate}
      user={user}
      health={health}
      healthError={healthError}
      onSignIn={() => navigate("auth")}
      onSignOut={handleSignOut}
      currentProjectTitle={current?.title}
      currentProject={current}
    >
      {view === "dashboard" ? (
        <Dashboard
          projects={projects}
          currentId={currentId}
          onOpen={(id) => openProject(id)}
          onDelete={deleteProject}
          onNew={handleNewProject}
          onNavigate={navigate}
        />
      ) : view === "projects" ? (
        <ProjectsPanel
          projects={projects}
          currentId={currentId}
          onOpen={(id) => openProject(id)}
          onDelete={deleteProject}
          onNew={handleNewProject}
        />
      ) : view === "auth" ? (
        <AuthPanel
          mode={authMode}
          setMode={setAuthMode}
          onSignedIn={(signedInUser) => {
            setUser(signedInUser);
            navigate("dashboard");
          }}
          onContinueGuest={() => navigate("analysis")}
        />
      ) : view === "settings" ? (
        <SettingsPanel
          user={user}
          health={health}
          healthError={healthError}
          onRefreshHealth={refreshHealth}
          onSignIn={() => navigate("auth")}
          onSignOut={handleSignOut}
          projectCount={projects.length}
        />
      ) : view !== "analysis" && !current ? (
        <ProjectRequired
          feature={view}
          onAnalyse={handleNewProject}
          onProjects={() => navigate("projects")}
        />
      ) : view === "discovery" ? (
        <DiscoveryPanel key={current.id} project={current} onSaveArtifact={saveArtifact} />
      ) : view === "proposal" ? (
        <ProposalPanel key={current.id} project={current} onSaveArtifact={saveArtifact} />
      ) : view === "boardroom" ? (
        <BoardroomPanel key={current.id} project={current} onSaveArtifact={saveArtifact} />
      ) : view === "change" ? (
        <ChangePanel key={current.id} project={current} projects={projects} onSaveArtifact={saveArtifact} />
      ) : view === "quality" ? (
        <QualityPanel key={current.id} project={current} onSaveArtifact={saveArtifact} />
      ) : view === "ledger" ? (
        <LedgerPanel key={current.id} project={current} standalone />
      ) : view === "reports" ? (
        <ReportsPanel key={current.id} project={current} onNavigate={navigate} />
      ) : !current ? (
          <section className="animate-fade-up">
            <div className="max-w-[780px] pb-[34px] pt-14 max-sm:pt-9">
              <p className="mb-3.5 text-[0.78rem] font-bold uppercase tracking-[0.14em] text-brand">
                AI multi-agent requirement analysis
              </p>
              <h1 className="text-[clamp(2.1rem,5.4vw,3.4rem)] font-extrabold leading-[1.08] tracking-[-0.03em]">
                Vague client request in.
                <br />
                <span className="gradient-text">Structured project brief out.</span>
              </h1>
              <p className="mt-4 max-w-[680px] text-[1.08rem] text-muted-foreground">
                Paste a real client request. BriefBuddy’s agents split it into
                confirmed, unclear, missing, assumed/risky, out-of-scope,
                contradictory and suggested requirements — then debate the
                findings, map dependencies, score risk and produce a
                17-section brief with a tamper-evident decision ledger. No
                account needed: guest mode runs the full flow.
              </p>
            </div>

            <div className="grid grid-cols-1 gap-3.5 md:grid-cols-2 lg:grid-cols-4">
              <Card className="p-6 md:col-span-2 lg:col-span-4">
                <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
                  <label
                    htmlFor="requestInput"
                    className="block text-base font-bold tracking-[-0.01em]"
                  >
                    Client request
                  </label>
                  <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-white/20 bg-white/[0.03] px-3 py-1.5 text-[0.82rem] font-semibold text-muted-foreground transition-colors hover:text-foreground">
                    <Upload className="size-3.5" /> Upload .txt / .md / .pdf / .docx
                    <input
                      type="file"
                      accept=".txt,.md,.pdf,.docx,text/plain,text/markdown,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                      className="hidden"
                      disabled={analysing || uploadState?.status === "busy"}
                      onChange={async (e) => {
                        const file = e.target.files?.[0];
                        e.target.value = "";
                        if (!file) return;
                        setInputError("");
                        const isBinary = /\.(pdf|docx)$/i.test(file.name);
                        if (!isBinary) {
                          const reader = new FileReader();
                          reader.onload = () => {
                            setRequestText(String(reader.result || "").slice(0, 12000));
                            setUploadState({ status: "done", message: `Loaded “${file.name}” in this browser.` });
                          };
                          reader.onerror = () =>
                            setInputError("Could not read that file — paste the text instead.");
                          reader.readAsText(file);
                          return;
                        }
                        setUploadState({ status: "busy", message: `Extracting text from “${file.name}” via the ingest service…` });
                        try {
                          const result = await ingestFile(file);
                          setRequestText(result.text.slice(0, 12000));
                          setUploadState({
                            status: "done",
                            message: `Extracted ${result.text.trim().length} characters from “${file.name}”. Review it below before analysing.`,
                          });
                        } catch (err) {
                          setUploadState(null);
                          setInputError(
                            `Could not extract “${file.name}”: ${err.message} Paste the text instead, or upload a .txt/.md file which is read locally.`
                          );
                        }
                      }}
                    />
                  </label>
                </div>
                <p className="mb-2.5 text-[0.85rem] text-faint">
                  Paste a client message, chat export or voice-note transcript —
                  or upload a .txt/.md document (read locally) or .pdf/.docx
                  (text extracted by the ingest service).
                </p>
                <Textarea
                  id="requestInput"
                  ref={requestRef}
                  rows={9}
                  value={requestText}
                  onChange={(e) => setRequestText(e.target.value)}
                  onKeyDown={(e) => {
                    if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && !analysing) {
                      handleAnalyse();
                    }
                  }}
                  placeholder="Paste the client’s actual message here — for example what they want built, for whom, by when, and any features they mentioned…"
                  className="min-h-[150px] resize-y"
                  disabled={analysing}
                />
                <div className="mt-3.5 flex flex-wrap items-center justify-between gap-3.5">
                  <span className="text-[0.85rem] text-faint">{charHint}</span>
                  <Button
                    onClick={handleAnalyse}
                    disabled={analysing}
                    className="max-sm:w-full"
                  >
                    {analysing ? (
                      <>
                        <Loader2 className="animate-spin" /> Gemini agents analysing…
                      </>
                    ) : (
                      <>
                        <Sparkles /> Analyse request
                      </>
                    )}
                  </Button>
                </div>
                {uploadState && (
                  <p role="status" className="mt-3 flex items-center gap-2 text-[0.9rem] text-muted-foreground">
                    {uploadState.status === "busy" && (
                      <Loader2 className="size-4 animate-spin text-brand" aria-hidden="true" />
                    )}
                    {uploadState.message}
                  </p>
                )}
                {inputError && (
                  <p role="alert" className="mt-3 text-[0.95rem] text-missing">
                    {inputError}
                  </p>
                )}

                {analysing && (
                  <div className="mt-5 rounded-[14px] border border-white/[0.08] bg-black/25 p-4" aria-live="polite">
                    <p className="mb-3 text-sm font-bold">Agents at work</p>
                    <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                      {AGENTS.map((agent) => {
                        const isRunning = agent.name === runningAgent;
                        const isDone = doneAgents.has(agent.name);
                        const Icon = agent.icon;
                        return (
                          <li
                            key={agent.name}
                            className={cn(
                              "flex items-center gap-2.5 rounded-xl border px-3 py-2.5 text-sm transition-colors",
                              isRunning
                                ? "border-brand/60 bg-brand/10 text-foreground"
                                : isDone
                                  ? "border-confirmed/40 bg-confirmed/[0.06] text-foreground"
                                  : "border-white/[0.08] text-faint"
                            )}
                          >
                            {isRunning ? (
                              <Loader2 className="size-4 shrink-0 animate-spin text-brand" />
                            ) : isDone ? (
                              <Check className="size-4 shrink-0 text-confirmed" />
                            ) : (
                              <Icon className="size-4 shrink-0" />
                            )}
                            <span className="font-semibold">{agent.name}</span>
                            <span className="ml-auto text-xs text-muted-foreground">
                              {isRunning ? "working…" : isDone ? "done" : "waiting"}
                            </span>
                          </li>
                        );
                      })}
                    </ul>
                    {progress.length > 0 && (
                      <ul className="mt-3 space-y-1 text-[0.85rem] text-muted-foreground">
                        {progress.slice(-6).map((event, i) => (
                          <li key={`${event.agent}-${i}`}>
                            <span className="font-semibold text-foreground">
                              {event.agent || "Agent"}:
                            </span>{" "}
                            {event.message}
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}
              </Card>

              <Card className="p-[22px]">
                <span className="mb-2 block text-[1.25rem] font-extrabold tracking-[-0.02em] text-confirmed">
                  Confirmed
                </span>
                <p className="text-[0.95rem] text-muted-foreground">
                  Concrete requirements extracted sentence-by-sentence, each
                  backed by an evidence quote from the original text.
                </p>
              </Card>
              <Card className="p-[22px]">
                <span className="mb-2 block text-[1.25rem] font-extrabold tracking-[-0.02em] text-unclear">
                  Unclear
                </span>
                <p className="text-[0.95rem] text-muted-foreground">
                  Ambiguous wording like “modern”, “fast” or “soon” flagged,
                  with a clarification question and answer options.
                </p>
              </Card>
              <Card className="p-[22px]">
                <span className="mb-2 block text-[1.25rem] font-extrabold tracking-[-0.02em] text-missing">
                  Missing
                </span>
                <p className="text-[0.95rem] text-muted-foreground">
                  Decisions the client never mentioned — deadline, budget,
                  platform, payments, design — surfaced before they become
                  disputes.
                </p>
              </Card>

              <Card className="p-[22px]">
                <span className="mb-2 block text-[1.25rem] font-extrabold tracking-[-0.02em] text-assumed">
                  Assumed / Risky
                </span>
                <p className="text-[0.95rem] text-muted-foreground">
                  Implied but unverified needs — refunds behind payments,
                  roles behind admin. Never upgraded to confirmed without
                  your approval.
                </p>
              </Card>
              <Card className="p-[22px]">
                <span className="mb-2 block text-[1.25rem] font-extrabold tracking-[-0.02em] text-outofscope">
                  Out of Scope
                </span>
                <p className="text-[0.95rem] text-muted-foreground">
                  Explicit exclusions and deferrals (“later”, “phase 2”)
                  recorded so re-adding them is visible scope change.
                </p>
              </Card>

              <Card className="p-[22px]">
                <span className="mb-2 block text-[1.25rem] font-extrabold tracking-[-0.02em] text-contradictory">
                  Contradictory
                </span>
                <p className="text-[0.95rem] text-muted-foreground">
                  Statements that conflict with each other — “no login” beside
                  “users see their orders” — flagged for a human decision,
                  never silently resolved.
                </p>
              </Card>
              <Card className="p-[22px]">
                <span className="mb-2 block text-[1.25rem] font-extrabold tracking-[-0.02em] text-suggested">
                  Suggested
                </span>
                <p className="text-[0.95rem] text-muted-foreground">
                  AI-proposed additions the client never asked for, clearly
                  marked as suggestions until a human accepts them.
                </p>
              </Card>

              <Card className="p-[22px] md:col-span-2">
                <h2 className="mb-2.5 text-base font-bold tracking-[-0.01em]">
                  Six specialised Gemini agents
                </h2>
                <div className="grid grid-cols-2 gap-2.5 lg:grid-cols-3">
                  {AGENTS.map((agent) => (
                    <div
                      key={agent.name}
                      className="rounded-[14px] border border-white/[0.08] bg-white/[0.03] px-3.5 py-3"
                    >
                      <strong className="block text-[0.92rem]">{agent.name}</strong>
                      <span className="text-[0.82rem] text-muted-foreground">
                        {agent.role}
                      </span>
                    </div>
                  ))}
                </div>
              </Card>
              <Card className="p-[22px]">
                <h2 className="mb-2.5 flex items-center gap-2 text-base font-bold tracking-[-0.01em]">
                  <Hash className="size-4 text-brand" /> Tamper-evident ledger
                </h2>
                <p className="text-[0.95rem] text-muted-foreground">
                  Every analysis, answer and approval is recorded in a SHA-256
                  hash chain. Change any past entry and verification fails.
                </p>
              </Card>
              <Card className="p-[22px] md:col-span-2">
                <h2 className="mb-2.5 flex items-center gap-2 text-base font-bold tracking-[-0.01em]">
                  <FileText className="size-4 text-confirmed" /> 17-section brief + decision tools
                </h2>
                <p className="text-[0.95rem] text-muted-foreground">
                  Agent Debate Arena, dependency &amp; provenance graph,
                  conversational Q&amp;A, What-If Simulator, Scope Creep
                  Radar and Risk &amp; Readiness scoring — then copy or
                  download the 17-section brief as PDF.
                </p>
              </Card>
            </div>

            <section ref={savedRef} className="mt-12 scroll-mt-24">
              <h2 className="mb-4 text-[1.4rem] font-bold tracking-[-0.02em]">
                Saved projects
              </h2>
              {sortedProjects.length === 0 ? (
                <p className="py-[18px] text-faint">
                  No saved projects yet. Analyse a client request above and it
                  will be saved here in this browser.
                </p>
              ) : (
                <div className="grid grid-cols-[repeat(auto-fill,minmax(260px,1fr))] gap-3.5">
                  {sortedProjects.map((project) => {
                    const counts = countBy(project);
                    return (
                      <Card key={project.id} className="p-[22px]">
                        <h3 className="mb-1.5 text-[1.02rem] font-bold tracking-[-0.01em]">
                          {project.title}
                        </h3>
                        <p className="mb-2.5 text-[0.82rem] text-faint">
                          Updated {new Date(project.updatedAt).toLocaleString()}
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
                        <div className="mt-2">
                          <SourceBadge payload={project} />
                        </div>
                        <div className="mt-3.5 flex items-center justify-between">
                          <Button size="sm" onClick={() => openProject(project.id)}>
                            Open
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => deleteProject(project)}
                          >
                            <Trash2 /> Delete
                          </Button>
                        </div>
                      </Card>
                    );
                  })}
                </div>
              )}
            </section>
          </section>
        ) : (
          <Workspace
            project={current}
            filter={filter}
            setFilter={setFilter}
            tab={tab}
            setTab={(value) => {
              setTab(value);
              setVerifyState(null);
              setBriefHint("");
            }}
            onBack={showHome}
            editingId={editingId}
            setEditingId={setEditingId}
            editText={editText}
            setEditText={setEditText}
            customAnswers={customAnswers}
            setCustomAnswers={setCustomAnswers}
            verifyState={verifyState}
            setVerifyState={setVerifyState}
            briefHint={briefHint}
            setBriefHint={setBriefHint}
            pdfBusy={pdfBusy}
            setPdfBusy={setPdfBusy}
            mutateProject={mutateProject}
          />
        )}
    </AppShell>
  );
}

function Workspace({
  project,
  filter,
  setFilter,
  tab,
  setTab,
  onBack,
  editingId,
  setEditingId,
  editText,
  setEditText,
  customAnswers,
  setCustomAnswers,
  verifyState,
  setVerifyState,
  briefHint,
  setBriefHint,
  pdfBusy,
  setPdfBusy,
  mutateProject,
}) {
  const counts = countBy(project);
  const answered = project.questions.filter((q) => q.answer).length;
  const progressPct = project.questions.length
    ? Math.round((answered / project.questions.length) * 100)
    : 100;
  const remaining = project.questions.length - answered;

  const visibleRequirements = project.requirements.filter((r) => {
    if (filter === "all") return true;
    if (filter === "approved" || filter === "rejected") return r.status === filter;
    return r.type === filter;
  });

  const [reviewNotices, setReviewNotices] = useState({});

  const applyReviewLocally = (req, reviewStatus) => {
    const legacy =
      reviewStatus === "Approved" || reviewStatus === "Accepted"
        ? "approved"
        : reviewStatus === "Rejected"
          ? "rejected"
          : "pending";
    return mutateProject(
      project.id,
      (p) => {
        const target = p.requirements.find((r) => r.id === req.id);
        if (target) {
          target.reviewStatus = reviewStatus;
          target.status = legacy;
        }
      },
      `Requirement review: ${reviewStatus}`,
      req.title
    );
  };

  const setStatus = (req, status) =>
    applyReviewLocally(req, status === "approved" ? "Approved" : "Rejected");

  /** Review-status control: applies locally + records in the ledger, then
   *  reports to the API. A failed API call is shown, never hidden. */
  async function setReviewStatus(req, reviewStatus) {
    await applyReviewLocally(req, reviewStatus);
    setReviewNotices((prev) => ({ ...prev, [req.id]: "Saving review…" }));
    try {
      await reviewRequirement(project.id, req.id, reviewStatus);
      setReviewNotices((prev) => ({ ...prev, [req.id]: `Review saved: ${reviewStatus}.` }));
    } catch (err) {
      setReviewNotices((prev) => ({
        ...prev,
        [req.id]: `Saved in this browser + ledger; server review not recorded (${err.message})`,
      }));
    }
  }

  const saveEdit = (req) => {
    const value = editText.trim();
    if (!value) return;
    const oldTitle = req.title;
    setEditingId(null);
    mutateProject(
      project.id,
      (p) => {
        const target = p.requirements.find((r) => r.id === req.id);
        if (target) target.title = value;
      },
      "Requirement edited",
      `“${oldTitle}” → “${value}”`
    );
  };

  const saveAnswer = (question, answer) => {
    if (!answer.trim()) return;
    mutateProject(
      project.id,
      (p) => {
        const target = p.questions.find((q) => q.id === question.id);
        if (target) target.answer = answer;
        const req = p.requirements.find((r) => r.id === question.requirementId);
        if (req) {
          req.status = "approved";
          req.reviewStatus = "Approved";
        }
      },
      "Clarification answered",
      `${question.question} → ${answer}`
    );
  };

  async function handleCopyBrief() {
    const text = briefMarkdown(project);
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const ta = document.createElement("textarea");
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      try {
        document.execCommand("copy");
      } catch {
        /* clipboard unavailable */
      }
      ta.remove();
    }
    setBriefHint("Copied to clipboard.");
  }

  function handleDownloadMarkdown() {
    const blob = new Blob([briefMarkdown(project)], { type: "text/markdown" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${project.title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "")}-brief.md`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    setBriefHint("Markdown brief downloaded.");
  }

  async function handleDownloadPdf() {
    setPdfBusy(true);
    setBriefHint("");
    try {
      await downloadPdf(project);
      setBriefHint("PDF brief downloaded (ReportLab).");
    } catch {
      setBriefHint("PDF service unavailable — opening the print dialog instead…");
      setTimeout(() => window.print(), 150);
    } finally {
      setPdfBusy(false);
    }
  }

  const statTiles = [
    { key: "confirmed", label: "Confirmed", value: counts.confirmed, color: "text-confirmed" },
    { key: "unclear", label: "Unclear", value: counts.unclear, color: "text-unclear" },
    { key: "missing", label: "Missing", value: counts.missing, color: "text-missing" },
    { key: "assumed", label: "Assumed / Risky", value: counts.assumed, color: "text-assumed" },
    { key: "out_of_scope", label: "Out of Scope", value: counts.out_of_scope, color: "text-outofscope" },
    { key: "contradictory", label: "Contradictory", value: counts.contradictory, color: "text-contradictory" },
    { key: "suggested", label: "Suggested", value: counts.suggested, color: "text-suggested" },
    { key: "approved", label: "Approved", value: counts.approved, color: "text-approved" },
  ];

  const briefSectionList = briefSections(project);
  return (
    <section className="animate-fade-up">
      <div className="no-print pb-[22px] pt-9">
        <Button variant="ghost" size="sm" onClick={onBack}>
          <ArrowLeft /> All projects
        </Button>
        <h1 className="mt-3 text-[clamp(1.7rem,4vw,2.5rem)] font-extrabold tracking-[-0.03em]">
          {project.title}
        </h1>
        <p className="mt-4 max-w-[680px] text-[1.08rem] text-muted-foreground">
          {project.summary}
        </p>
        <p className="mt-2.5 flex flex-wrap items-center gap-2 text-[0.85rem] text-faint">
          <SourceBadge payload={project} />
          <span>
            {project.source
              ? `Analysed by ${project.source}${project.model ? ` (${project.model})` : ""}`
              : "Analysis source not reported by the API."}
          </span>
        </p>
        {project.features.length > 0 && (
          <div className="mt-3.5 flex flex-wrap gap-2">
            {project.features.map((feature) => (
              <span
                key={feature}
                className="rounded-full border border-white/20 bg-white/[0.03] px-[13px] py-[5px] text-[0.85rem] text-muted-foreground"
              >
                {feature}
              </span>
            ))}
          </div>
        )}
      </div>

      <div className="no-print mb-[22px] grid grid-cols-2 gap-3.5 sm:grid-cols-3 lg:grid-cols-5 xl:grid-cols-9">
        {statTiles.map((tile) => (
          <button
            key={tile.key}
            type="button"
            onClick={() => {
              setFilter(tile.key);
              setTab("requirements");
            }}
            className="bento-cell text-left"
            aria-label={`Show ${tile.label.toLowerCase()} requirements`}
          >
            <span className={cn("block text-[1.7rem] font-extrabold leading-[1.1] tracking-[-0.03em]", tile.color)}>
              {tile.value}
            </span>
            <span className="text-[0.88rem] font-semibold text-muted-foreground">
              {tile.label}
            </span>
          </button>
        ))}
        <div className="bento-cell">
          <span className="block text-[1.7rem] font-extrabold leading-[1.1] tracking-[-0.03em] text-brand">
            {progressPct}%
          </span>
          <span className="text-[0.88rem] font-semibold text-muted-foreground">
            Questions answered
          </span>
        </div>
      </div>

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList className="no-print">
          <TabsTrigger value="requirements">Requirements</TabsTrigger>
          <TabsTrigger value="clarify">
            Clarify
            {remaining > 0 && (
              <span className="ml-1 rounded-full bg-unclear px-2 py-px text-[0.75rem] font-extrabold text-[#14100a]">
                {remaining}
              </span>
            )}
          </TabsTrigger>
          <TabsTrigger value="debate">
            <Swords className="mr-1.5 size-4" /> Debate Arena
          </TabsTrigger>
          <TabsTrigger value="dependencies">
            <Workflow className="mr-1.5 size-4" /> Dependencies
          </TabsTrigger>
          <TabsTrigger value="tools">Decision Tools</TabsTrigger>
          <TabsTrigger value="ledger">Ledger</TabsTrigger>
          <TabsTrigger value="brief">Brief</TabsTrigger>
        </TabsList>

        <TabsContent value="requirements">
          <div className="mb-4 flex flex-wrap gap-2">
            {["all", "confirmed", "unclear", "missing", "assumed", "out_of_scope", "contradictory", "suggested", "approved", "rejected"].map(
              (value) => (
                <button
                  key={value}
                  type="button"
                  onClick={() => setFilter(value)}
                  aria-pressed={filter === value}
                  className={cn(
                    "rounded-full border px-[13px] py-[5px] text-[0.85rem] transition-all",
                    filter === value
                      ? "border-foreground bg-foreground font-semibold text-[#0a0a0f]"
                      : "border-white/20 bg-white/[0.03] text-muted-foreground hover:text-foreground"
                  )}
                >
                  {CATEGORY_LABELS[value] || value}
                </button>
              )
            )}
          </div>

          {visibleRequirements.length === 0 ? (
            <p className="py-[18px] text-faint">Nothing in this view.</p>
          ) : (
            <div className="grid gap-3">
              {visibleRequirements.map((req) => {
                const answer = answerFor(project, req.id);
                return (
                  <Card
                    key={req.id}
                    className={cn("p-5", req.status === "rejected" && "opacity-55")}
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <h3 className="min-w-0 text-base font-bold tracking-[-0.01em]">
                        {req.title}
                      </h3>
                      <div className="flex flex-wrap gap-1.5">
                        <Badge variant={req.type}>{CATEGORY_LABELS[req.type] || req.type}</Badge>
                        <OriginBadge
                          approved={
                            req.reviewStatus === "Approved" || req.reviewStatus === "Accepted" ||
                            req.status === "approved"
                          }
                        />
                        <SourceBadge payload={req.source || req.model ? req : project} />
                      </div>
                    </div>
                    {req.detail && (
                      <p className="mt-2 text-[0.94rem] text-muted-foreground">
                        {req.detail}
                      </p>
                    )}
                    {req.evidence && (
                      <blockquote className="mt-2.5 rounded-r-[10px] border-l-[3px] border-brand bg-brand/[0.07] px-3 py-1.5 text-[0.9rem] italic text-muted-foreground">
                        “{req.evidence}”
                      </blockquote>
                    )}
                    {answer && (
                      <p className="mt-2.5 text-[0.92rem] font-semibold text-confirmed">
                        Client answer: {answer}
                      </p>
                    )}

                    {editingId === req.id ? (
                      <div className="mt-3">
                        <Textarea
                          rows={3}
                          value={editText}
                          onChange={(e) => setEditText(e.target.value)}
                          className="rounded-xl px-3 py-2.5"
                          autoFocus
                        />
                        <div className="mt-3.5 flex flex-wrap gap-2">
                          <Button size="sm" onClick={() => saveEdit(req)}>
                            <Check /> Save
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => setEditingId(null)}
                          >
                            <X /> Cancel
                          </Button>
                        </div>
                      </div>
                    ) : (
                      <div className="mt-3.5 flex flex-wrap gap-2">
                        <Button
                          size="sm"
                          variant="approve"
                          onClick={() => setStatus(req, "approved")}
                        >
                          <BadgeCheck /> Approve
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => {
                            setEditingId(req.id);
                            setEditText(req.title);
                          }}
                        >
                          <Pencil /> Edit
                        </Button>
                        <Button
                          size="sm"
                          variant="reject"
                          onClick={() => setStatus(req, "rejected")}
                        >
                          <X /> Reject
                        </Button>
                        <span className="ml-auto flex items-center gap-2">
                          <label
                            htmlFor={`review-${req.id}`}
                            className="text-[0.85rem] font-semibold text-muted-foreground"
                          >
                            Review
                          </label>
                          <select
                            id={`review-${req.id}`}
                            className="bb-select"
                            value={
                              REVIEW_STATUSES.includes(req.reviewStatus)
                                ? req.reviewStatus
                                : req.status === "approved"
                                  ? "Approved"
                                  : req.status === "rejected"
                                    ? "Rejected"
                                    : "Pending"
                            }
                            onChange={(e) => setReviewStatus(req, e.target.value)}
                          >
                            {REVIEW_STATUSES.map((status) => (
                              <option key={status} value={status}>{status}</option>
                            ))}
                          </select>
                        </span>
                      </div>
                    )}
                    {reviewNotices[req.id] && (
                      <p role="status" className="mt-2 text-[0.85rem] text-faint">
                        {reviewNotices[req.id]}
                      </p>
                    )}
                  </Card>
                );
              })}
            </div>
          )}
        </TabsContent>

        <TabsContent value="clarify">
          <p className="mb-4 text-muted-foreground">
            Answer these with the client. Each answer is written into the brief
            and recorded in the ledger.
          </p>
          {project.questions.length === 0 ? (
            <p className="py-[18px] text-faint">
              No clarification questions — the request covered everything we
              check for.
            </p>
          ) : (
            <div className="grid gap-3">
              {project.questions.map((question) => {
                const req = project.requirements.find(
                  (r) => r.id === question.requirementId
                );
                const customValue =
                  customAnswers[question.id] ??
                  (question.options.includes(question.answer) ? "" : question.answer);
                return (
                  <Card key={question.id} className="p-5">
                    <div className="flex items-start justify-between gap-3">
                      <h3 className="text-base font-bold tracking-[-0.01em]">
                        {question.question}
                      </h3>
                      <Badge variant={question.kind}>{CATEGORY_LABELS[question.kind] || question.kind}</Badge>
                    </div>
                    {req && (
                      <p className="mt-2 text-[0.94rem] text-muted-foreground">
                        {req.title}
                      </p>
                    )}
                    {req?.evidence && (
                      <blockquote className="mt-2.5 rounded-r-[10px] border-l-[3px] border-brand bg-brand/[0.07] px-3 py-1.5 text-[0.9rem] italic text-muted-foreground">
                        “{req.evidence}”
                      </blockquote>
                    )}
                    <div className="mt-3 flex flex-wrap gap-2">
                      {question.options.map((option) => (
                        <button
                          key={option}
                          type="button"
                          onClick={() => saveAnswer(question, option)}
                          className={cn(
                            "rounded-full border px-[15px] py-2 text-[0.9rem] transition-all",
                            question.answer === option
                              ? "border-brand bg-brand font-semibold text-white"
                              : "border-white/20 bg-white/[0.03] hover:border-brand hover:text-white"
                          )}
                        >
                          {option}
                        </button>
                      ))}
                    </div>
                    <div className="mt-3 flex flex-wrap gap-2">
                      <Input
                        type="text"
                        placeholder="Or type the client’s exact answer…"
                        value={customValue}
                        onChange={(e) =>
                          setCustomAnswers((prev) => ({
                            ...prev,
                            [question.id]: e.target.value,
                          }))
                        }
                        onKeyDown={(e) => {
                          if (e.key === "Enter" && customValue.trim()) {
                            saveAnswer(question, customValue.trim());
                          }
                        }}
                        className="min-w-[200px] flex-1"
                      />
                      <Button
                        size="sm"
                        className="self-center"
                        onClick={() =>
                          customValue.trim() &&
                          saveAnswer(question, customValue.trim())
                        }
                      >
                        Save answer
                      </Button>
                    </div>
                    {question.answer && (
                      <p className="mt-2.5 text-[0.92rem] font-semibold text-confirmed">
                        Answered: {question.answer}
                      </p>
                    )}
                  </Card>
                );
              })}
            </div>
          )}
        </TabsContent>

        <TabsContent value="debate">
          <DebateTab project={project} />
        </TabsContent>

        <TabsContent value="dependencies">
          <DependenciesTab project={project} />
        </TabsContent>

        <TabsContent value="tools">
          <ToolsTab project={project} />
        </TabsContent>

        <TabsContent value="ledger">
          <LedgerPanel project={project} />
        </TabsContent>

        <TabsContent value="brief">
          <div className="no-print mb-4 flex flex-wrap items-center gap-2">
            <Button size="sm" onClick={handleCopyBrief}>
              <Copy /> Copy brief
            </Button>
            <Button size="sm" variant="ghost" onClick={handleDownloadMarkdown}>
              <Download /> Download (.md)
            </Button>
            <Button size="sm" variant="ghost" onClick={handleDownloadPdf} disabled={pdfBusy}>
              {pdfBusy ? <Loader2 className="animate-spin" /> : <FileText />}
              Download PDF
            </Button>
            {briefHint && (
              <span role="status" className="text-[0.85rem] text-faint">
                {briefHint}
              </span>
            )}
          </div>

          <article
            id="brief-article"
            className="max-w-[820px] rounded-bento bg-[#f7f7fa] p-9 text-[#14141c] max-sm:p-[22px]"
          >
            <h1 className="mb-1.5 text-[1.7rem] font-extrabold tracking-[-0.02em]">
              Project Brief — {project.title}
            </h1>
            <p className="text-[0.88rem] text-[#6e6e82]">
              Generated by BriefBuddy on {new Date().toLocaleDateString()} · 17 sections
            </p>
            {briefSectionList.map((section) => (
              <div key={section.number}>
                <h2 className="mb-2.5 mt-[26px] border-b-2 border-[#e3e3ec] pb-1.5 text-[1.12rem] font-bold">
                  {section.number}. {section.title}
                </h2>
                <ul className="grid list-disc gap-1.5 pl-5">
                  {section.lines.map((line, i) => (
                    <li
                      key={i}
                      className={
                        line.startsWith("  ")
                          ? "ml-4 list-none text-[0.9rem] italic text-[#55556a]"
                          : "break-words text-[0.97rem] text-[#33333f]"
                      }
                    >
                      {line.trim()}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </article>
        </TabsContent>
      </Tabs>
    </section>
  );
}

const STAGE_LABELS = {
  proposer: "Proposer findings",
  challenge: "Challenge round",
  rebuttal: "Rebuttal / revision",
  verdict: "Evidence Auditor verdict",
};

const STAGE_COLORS = {
  proposer: "border-confirmed/45 text-confirmed",
  challenge: "border-missing/45 text-missing",
  rebuttal: "border-unclear/45 text-unclear",
  verdict: "border-brand/60 text-brand",
};

function DebateTab({ project }) {
  const debate =
    project.debate && Array.isArray(project.debate.transcript)
      ? project.debate
      : buildDebate(project.requirements, project.questions, project.tech, project.features);
  const byId = Object.fromEntries(project.requirements.map((r) => [r.id, r]));
  return (
    <div>
      <p className="mb-4 text-muted-foreground">
        Agents do not merely agree — they challenge each other&apos;s findings
        before anything reaches you. Only evidence-backed items survive; the
        outcome and dissent are recorded in the SHA-256 ledger.
      </p>
      <p className="mb-4 flex flex-wrap gap-1.5">
        <SourceBadge payload={debate.source || debate.model ? debate : project} />
        <OriginBadge approved={false} />
      </p>
      <div className="grid gap-3">
        {debate.transcript.map((entry, i) => (
          <Card key={i} className="p-5">
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={cn(
                  "rounded-full border px-2.5 py-[3px] text-[0.72rem] font-extrabold uppercase tracking-[0.08em]",
                  STAGE_COLORS[entry.stage] || "border-white/20 text-muted-foreground"
                )}
              >
                {STAGE_LABELS[entry.stage] || entry.stage}
              </span>
              <strong className="text-[0.95rem]">{entry.agent}</strong>
            </div>
            <p className="mt-2 text-[0.95rem] text-muted-foreground">{entry.message}</p>
            {entry.requirementIds?.length > 0 && (
              <div className="mt-2.5 flex flex-wrap gap-1.5">
                {entry.requirementIds.map((id) =>
                  byId[id] ? (
                    <span
                      key={id}
                      className="rounded-full border border-white/15 bg-white/[0.03] px-2.5 py-1 text-[0.78rem] text-muted-foreground"
                    >
                      {id} · {byId[id].title}
                    </span>
                  ) : null
                )}
              </div>
            )}
          </Card>
        ))}
      </div>
      {debate.dissent?.length > 0 && (
        <Card className="mt-4 p-5">
          <h3 className="mb-2 text-base font-bold">Recorded dissent</h3>
          <ul className="grid list-disc gap-1 pl-5 text-[0.93rem] text-muted-foreground">
            {debate.dissent.map((item, i) => (
              <li key={i}>{item}</li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}

function DependenciesTab({ project }) {
  const dependencies =
    project.dependencies && Array.isArray(project.dependencies.edges)
      ? project.dependencies
      : buildDependencies(project.requirements);
  const byId = Object.fromEntries(project.requirements.map((r) => [r.id, r]));
  const [selectedId, setSelectedId] = useState(null);
  const ripple = selectedId ? rippleDependents(dependencies, selectedId) : [];
  const rippleSet = new Set(ripple);
  const orphans = dependencies.orphans || [];

  return (
    <div>
      <p className="mb-4 text-muted-foreground">
        Requirements as nodes; edges show <strong>depends-on</strong>,{" "}
        <strong>conflicts-with</strong> and <strong>derived-from</strong>{" "}
        relationships, each traceable to its source evidence. Select a
        requirement to highlight its ripple effect — everything that depends
        on it.
      </p>
      {orphans.length > 0 && (
        <p className="mb-4 rounded-2xl border border-missing/40 bg-missing/[0.06] px-4 py-3 text-[0.92rem] text-missing">
          Orphan requirements (no supporting evidence): {orphans.join(", ")} —
          verify or remove them before approving the brief.
        </p>
      )}
      <div className="mb-4 flex flex-wrap gap-2">
        {project.requirements.map((req) => (
          <button
            key={req.id}
            type="button"
            onClick={() => setSelectedId(selectedId === req.id ? null : req.id)}
            className={cn(
              "rounded-full border px-3 py-1.5 text-[0.82rem] transition-all",
              selectedId === req.id
                ? "border-brand bg-brand font-semibold text-white"
                : rippleSet.has(req.id)
                  ? "border-unclear/70 bg-unclear/10 text-unclear"
                  : "border-white/20 bg-white/[0.03] text-muted-foreground hover:text-foreground"
            )}
          >
            {req.id} · {CATEGORY_LABELS[req.type] || req.type}
            {rippleSet.has(req.id) ? " · ripple" : ""}
          </button>
        ))}
      </div>
      {selectedId && byId[selectedId] && (
        <Card className="mb-4 p-5">
          <h3 className="text-base font-bold">{byId[selectedId].title}</h3>
          {byId[selectedId].evidence && (
            <blockquote className="mt-2 rounded-r-[10px] border-l-[3px] border-brand bg-brand/[0.07] px-3 py-1.5 text-[0.9rem] italic text-muted-foreground">
              “{byId[selectedId].evidence}”
            </blockquote>
          )}
          <p className="mt-2.5 text-[0.93rem] text-muted-foreground">
            {ripple.length
              ? `Ripple effect — changing this affects ${ripple.length} dependent item(s): ${ripple
                  .map((id) => byId[id]?.title || id)
                  .join("; ")}`
              : "No other requirement depends on this one."}
          </p>
        </Card>
      )}
      {dependencies.edges.length === 0 ? (
        <p className="py-[18px] text-faint">No dependency edges detected for this brief yet.</p>
      ) : (
        <div className="grid gap-2.5">
          {dependencies.edges.map((edge, i) => (
            <div
              key={i}
              className={cn(
                "rounded-2xl border bg-cell px-[18px] py-3.5",
                selectedId && (edge.fromId === selectedId || edge.toId === selectedId)
                  ? "border-brand/60"
                  : "border-white/[0.08]"
              )}
            >
              <p className="text-[0.93rem]">
                <strong>{byId[edge.fromId]?.title || edge.fromId}</strong>{" "}
                <span
                  className={cn(
                    "mx-1 rounded-full border px-2 py-px text-[0.72rem] font-extrabold uppercase tracking-[0.06em]",
                    edge.kind === "conflicts-with"
                      ? "border-missing/50 text-missing"
                      : edge.kind === "derived-from"
                        ? "border-assumed/50 text-assumed"
                        : "border-approved/50 text-approved"
                  )}
                >
                  {edge.kind}
                </span>{" "}
                <strong>{byId[edge.toId]?.title || edge.toId}</strong>
              </p>
              <p className="mt-1 text-[0.88rem] text-muted-foreground">{edge.reason}</p>
              {byId[edge.fromId]?.evidence && (
                <p className="mt-1 text-[0.82rem] italic text-faint">
                  Provenance: “{byId[edge.fromId].evidence}”
                </p>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function ToolsTab({ project }) {
  const risk =
    project.risk && Array.isArray(project.risk.risks)
      ? project.risk
      : riskAssessment(project.requirements, project.questions, project.features);
  const [qaInput, setQaInput] = useState("");
  const [qaBusy, setQaBusy] = useState(false);
  const [qaHistory, setQaHistory] = useState([]);
  const [selectedWhatIf, setSelectedWhatIf] = useState([]);
  const [whatIfResult, setWhatIfResult] = useState(null);
  const [creepInput, setCreepInput] = useState("");
  const [creepBusy, setCreepBusy] = useState(false);
  const [creepResult, setCreepResult] = useState(null);

  async function handleAsk() {
    const question = qaInput.trim();
    if (!question || qaBusy) return;
    setQaBusy(true);
    try {
      const result = await askBrief(project, question);
      setQaHistory((prev) => [...prev, { question, ...result }]);
      setQaInput("");
    } finally {
      setQaBusy(false);
    }
  }

  async function toggleWhatIf(key) {
    const next = selectedWhatIf.includes(key)
      ? selectedWhatIf.filter((k) => k !== key)
      : [...selectedWhatIf, key];
    setSelectedWhatIf(next);
    setWhatIfResult(await runWhatIf(project, next));
  }

  async function handleCreep() {
    const message = creepInput.trim();
    if (message.length < 10 || creepBusy) return;
    setCreepBusy(true);
    try {
      setCreepResult(await checkScopeCreep(project, message));
    } finally {
      setCreepBusy(false);
    }
  }

  return (
    <div className="grid gap-3.5">
      <Card className="p-6">
        <h3 className="mb-3 text-base font-bold">Risk &amp; Readiness Intelligence</h3>
        <div className="flex flex-wrap items-end gap-x-8 gap-y-3">
          <div>
            <span
              className={cn(
                "block text-[2.2rem] font-extrabold leading-none",
                risk.readinessScore >= 70
                  ? "text-confirmed"
                  : risk.readinessScore >= 45
                    ? "text-unclear"
                    : "text-missing"
              )}
            >
              {risk.readinessScore}/100
            </span>
            <span className="text-[0.85rem] font-semibold text-muted-foreground">
              Readiness score
            </span>
          </div>
          <div>
            <span className="block text-[1.4rem] font-extrabold leading-none">
              {risk.complexity}
            </span>
            <span className="text-[0.85rem] font-semibold text-muted-foreground">
              Complexity estimate
            </span>
          </div>
        </div>
        <ul className="mt-4 grid gap-2">
          {risk.risks.map((item, i) => (
            <li key={i} className="text-[0.93rem] text-muted-foreground">
              <span
                className={cn(
                  "mr-2 rounded-full border px-2 py-px text-[0.72rem] font-extrabold uppercase tracking-[0.06em]",
                  item.level === "High"
                    ? "border-missing/50 text-missing"
                    : item.level === "Medium"
                      ? "border-unclear/50 text-unclear"
                      : "border-confirmed/50 text-confirmed"
                )}
              >
                {item.area} · {item.level}
              </span>
              {item.detail}
            </li>
          ))}
        </ul>
        <p className="mt-3 text-[0.82rem] italic text-faint">{risk.caveat}</p>
        <p className="mt-2"><SourceBadge payload={risk.source || risk.model ? risk : project} /></p>
      </Card>

      <Card className="p-6">
        <h3 className="mb-1.5 text-base font-bold">Ask the brief (Conversational Q&amp;A)</h3>
        <p className="mb-3 text-[0.9rem] text-muted-foreground">
          Answers are grounded in the analysed requirements, with evidence
          citations. Unclear/missing/assumed items are never presented as
          agreed scope.
        </p>
        <div className="flex flex-wrap gap-2">
          <Input
            type="text"
            placeholder="e.g. How will customers pay? What is still undecided?"
            value={qaInput}
            onChange={(e) => setQaInput(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && handleAsk()}
            className="min-w-[220px] flex-1"
          />
          <Button size="sm" className="self-center" onClick={handleAsk} disabled={qaBusy}>
            {qaBusy ? <Loader2 className="animate-spin" /> : null} Ask
          </Button>
        </div>
        <div className="mt-4 grid gap-3">
          {qaHistory.map((entry, i) => (
            <div key={i} className="rounded-2xl border border-white/[0.08] bg-black/25 p-4">
              <p className="text-[0.93rem] font-bold">{entry.question}</p>
              <p className="mt-1.5 whitespace-pre-wrap text-[0.93rem] text-muted-foreground">
                {entry.answer}
              </p>
              {entry.citations?.length > 0 && (
                <ul className="mt-2 grid gap-1 text-[0.82rem] text-faint">
                  {entry.citations.map((cite, j) => (
                    <li key={j}>
                      Citation [{cite.type}] {cite.title}
                      {cite.evidence ? ` — “${cite.evidence}”` : ""}
                    </li>
                  ))}
                </ul>
              )}
              <p className="mt-2 flex flex-wrap items-center gap-2">
                <SourceBadge payload={entry} />
                <OriginBadge approved={false} />
                {entry.source && (
                  <span className="text-[0.78rem] text-faint">{entry.source}</span>
                )}
              </p>
            </div>
          ))}
        </div>
      </Card>

      <Card className="p-6">
        <h3 className="mb-1.5 text-base font-bold">What-If Simulator</h3>
        <p className="mb-3 text-[0.9rem] text-muted-foreground">
          Toggle scope changes and see the projected effect on scope,
          dependencies, complexity and readiness.
        </p>
        <div className="flex flex-wrap gap-2">
          {WHAT_IF_OPTIONS.map((option) => (
            <button
              key={option.key}
              type="button"
              onClick={() => toggleWhatIf(option.key)}
              className={cn(
                "rounded-full border px-[13px] py-[6px] text-[0.85rem] transition-all",
                selectedWhatIf.includes(option.key)
                  ? "border-brand bg-brand font-semibold text-white"
                  : "border-white/20 bg-white/[0.03] text-muted-foreground hover:text-foreground"
              )}
            >
              {option.label}
            </button>
          ))}
        </div>
        {whatIfResult && (
          <div className="mt-4 text-[0.93rem] text-muted-foreground">
            <p>
              Scope items: <strong className="text-foreground">{whatIfResult.baseline.scopeItems}</strong>
              {" → "}
              <strong className="text-foreground">{whatIfResult.projected.scopeItems}</strong>
              {" · "}Complexity:{" "}
              <strong className="text-foreground">{whatIfResult.baseline.complexity}</strong>
              {" → "}
              <strong className="text-foreground">{whatIfResult.projected.complexity}</strong>
              {" · "}Readiness:{" "}
              <strong className="text-foreground">{whatIfResult.baseline.readinessScore}</strong>
              {" → "}
              <strong className="text-foreground">{whatIfResult.projected.readinessScore}</strong>
            </p>
            {whatIfResult.newDependencies.length > 0 && (
              <>
                <p className="mt-2 font-semibold text-foreground">New dependencies:</p>
                <ul className="grid list-disc gap-1 pl-5">
                  {whatIfResult.newDependencies.map((dep, i) => (
                    <li key={i}>{dep}</li>
                  ))}
                </ul>
              </>
            )}
            <p className="mt-2 text-[0.82rem] italic text-faint">{whatIfResult.caveat}</p>
            <p className="mt-2"><SourceBadge payload={whatIfResult} /></p>
          </div>
        )}
      </Card>

      <Card className="p-6">
        <h3 className="mb-1.5 text-base font-bold">Scope Creep Radar</h3>
        <p className="mb-3 text-[0.9rem] text-muted-foreground">
          Paste a new client message. It is compared against the
          approved/confirmed baseline — additions outside it are flagged
          before they become unpaid work.
        </p>
        <Textarea
          rows={4}
          placeholder="Paste the client's latest message here…"
          value={creepInput}
          onChange={(e) => setCreepInput(e.target.value)}
          className="min-h-[90px] resize-y"
        />
        <div className="mt-3">
          <Button size="sm" onClick={handleCreep} disabled={creepBusy || creepInput.trim().length < 10}>
            {creepBusy ? <Loader2 className="animate-spin" /> : null} Check against baseline
          </Button>
        </div>
        {creepResult && (
          <div className="mt-4 grid gap-2.5">
            <p className="flex flex-wrap items-center gap-2 text-[0.93rem] font-bold">
              {creepResult.summary}
              <SourceBadge payload={creepResult} />
            </p>
            {creepResult.flagged.map((item, i) => (
              <div key={`f${i}`} className="rounded-2xl border border-missing/40 bg-missing/[0.05] px-4 py-3">
                <p className="text-[0.92rem]">
                  <span className="mr-2 rounded-full border border-missing/50 px-2 py-px text-[0.72rem] font-extrabold uppercase tracking-[0.06em] text-missing">
                    {item.verdict}
                  </span>
                  {item.text}
                </p>
                <p className="mt-1 text-[0.85rem] text-muted-foreground">{item.reason}</p>
              </div>
            ))}
            {creepResult.covered.map((item, i) => (
              <div key={`c${i}`} className="rounded-2xl border border-confirmed/40 bg-confirmed/[0.05] px-4 py-3">
                <p className="text-[0.92rem]">
                  <span className="mr-2 rounded-full border border-confirmed/50 px-2 py-px text-[0.72rem] font-extrabold uppercase tracking-[0.06em] text-confirmed">
                    already covered
                  </span>
                  {item.text}
                </p>
                <p className="mt-1 text-[0.85rem] text-muted-foreground">{item.reason}</p>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
