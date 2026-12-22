/* BriefBuddy UI. Saved projects live in this browser (localStorage).
   Analysis runs through the Gemini agent at /api/analyze when it is
   configured; otherwise it falls back to the built-in engine.js so
   the workflow always completes. */
(function () {
  "use strict";
  var E = window.BriefBuddyEngine;
  var STORE_KEY = "briefbuddy.projects.v1";

  var state = {
    projects: loadProjects(),
    currentId: null,
    filter: "all",
    tab: "requirements"
  };

  function $(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }
  function loadProjects() {
    try {
      var raw = localStorage.getItem(STORE_KEY);
      var parsed = raw ? JSON.parse(raw) : [];
      return Array.isArray(parsed) ? parsed : [];
    } catch (err) { return []; }
  }
  function saveProjects() {
    try { localStorage.setItem(STORE_KEY, JSON.stringify(state.projects)); } catch (err) { /* storage full/blocked: app still works in-memory */ }
  }
  function current() {
    return state.projects.filter(function (p) { return p.id === state.currentId; })[0] || null;
  }
  function touch(p) { p.updatedAt = new Date().toISOString(); saveProjects(); }

  /* ---------- Navigation ---------- */
  function showHome() {
    state.currentId = null;
    $("viewWorkspace").hidden = true;
    $("viewHome").hidden = false;
    renderSaved();
    window.scrollTo({ top: 0 });
  }
  function showWorkspace(id) {
    state.currentId = id;
    state.filter = "all";
    state.tab = "requirements";
    $("viewHome").hidden = true;
    $("viewWorkspace").hidden = false;
    renderWorkspace();
    window.scrollTo({ top: 0 });
  }

  /* ---------- Home ---------- */
  function renderSaved() {
    var list = $("savedList");
    list.innerHTML = "";
    $("savedEmpty").hidden = state.projects.length > 0;
    state.projects.slice().sort(function (a, b) { return b.updatedAt.localeCompare(a.updatedAt); })
      .forEach(function (p) {
        var counts = countBy(p);
        var card = document.createElement("div");
        card.className = "cell saved-card";
        card.innerHTML =
          "<h3>" + esc(p.title) + "</h3>" +
          "<p class='meta'>Updated " + esc(new Date(p.updatedAt).toLocaleString()) + "</p>" +
          "<div class='counts'>" +
            "<span style='color:var(--green)'>" + counts.confirmed + " confirmed</span>" +
            "<span style='color:var(--amber)'>" + counts.unclear + " unclear</span>" +
            "<span style='color:var(--red)'>" + counts.missing + " missing</span>" +
          "</div>" +
          "<div class='row'>" +
            "<button class='btn btn-primary btn-small' data-open='" + esc(p.id) + "'>Open</button>" +
            "<button class='btn btn-ghost btn-small' data-delete='" + esc(p.id) + "'>Delete</button>" +
          "</div>";
        list.appendChild(card);
      });
    list.querySelectorAll("[data-open]").forEach(function (b) {
      b.addEventListener("click", function () { showWorkspace(b.getAttribute("data-open")); });
    });
    list.querySelectorAll("[data-delete]").forEach(function (b) {
      b.addEventListener("click", function () {
        var id = b.getAttribute("data-delete");
        var p = state.projects.filter(function (x) { return x.id === id; })[0];
        if (p && window.confirm("Delete project “" + p.title + "”? This cannot be undone.")) {
          state.projects = state.projects.filter(function (x) { return x.id !== id; });
          saveProjects();
          renderSaved();
        }
      });
    });
  }

  function countBy(p) {
    var c = { confirmed: 0, unclear: 0, missing: 0, approved: 0, rejected: 0 };
    p.requirements.forEach(function (r) {
      if (c[r.type] != null) c[r.type] += 1;
      if (r.status === "approved") c.approved += 1;
      if (r.status === "rejected") c.rejected += 1;
    });
    return c;
  }

  function analyse() {
    var text = $("requestInput").value.trim();
    var err = $("inputError");
    err.hidden = true;
    if (text.length < 20) {
      err.textContent = "Please paste a fuller client request (at least a couple of sentences) so there is something real to analyse.";
      err.hidden = false;
      return;
    }
    var btn = $("analyseBtn");
    var btnLabel = btn.textContent;
    btn.disabled = true;
    btn.textContent = "Gemini agents analysing…";
    analyseWithGemini(text)
      .then(function (result) { finishAnalysis(text, result); })
      .catch(function () {
        // Gemini not configured or unavailable: built-in engine fallback.
        try {
          var result = E.analyzeRequest(text);
          result.source = "built-in engine (Gemini fallback)";
          finishAnalysis(text, result);
        } catch (e) {
          err.textContent = e.message;
          err.hidden = false;
        }
      })
      .then(function () {
        btn.disabled = false;
        btn.textContent = btnLabel;
      });
  }

  function analyseWithGemini(text) {
    var controller = window.AbortController ? new AbortController() : null;
    var timer = controller
      ? setTimeout(function () { controller.abort(); }, 45000) : null;
    return fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ request: text }),
      signal: controller ? controller.signal : undefined
    }).then(function (res) {
      if (timer) clearTimeout(timer);
      if (!res.ok) throw new Error("Gemini agent unavailable (" + res.status + ")");
      return res.json();
    }).then(function (result) {
      if (!result || !Array.isArray(result.requirements) || !result.requirements.length) {
        throw new Error("Gemini agent returned no requirements");
      }
      result.source = "Gemini AI agent" + (result.model ? " (" + result.model + ")" : "");
      return result;
    });
  }

  function finishAnalysis(text, result) {
    var project = {
      id: "p" + Date.now().toString(36) + Math.random().toString(36).slice(2, 8),
      title: result.title,
      request: text,
      summary: result.summary,
      features: result.features,
      requirements: result.requirements,
      questions: result.questions,
      tech: result.tech,
      ledger: [],
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString()
    };
    state.projects.push(project);
    E.addLedgerEntry(project.ledger, "Analysis completed",
      result.counts.confirmed + " confirmed, " + result.counts.unclear + " unclear, " +
      result.counts.missing + " missing from the submitted client request. Analysed by " +
      (result.source || "BriefBuddy agents") + ".")
      .then(function () { saveProjects(); });
    saveProjects();
    $("requestInput").value = "";
    updateCharHint();
    showWorkspace(project.id);
  }

  function updateCharHint() {
    var n = $("requestInput").value.trim().length;
    $("charHint").textContent = n === 0
      ? "Analysed by BriefBuddy's Gemini AI agents. Projects are saved in this browser."
      : n + " characters" + (n < 20 ? " — add a bit more detail to analyse." : " — ready to analyse.");
  }

  /* ---------- Workspace ---------- */
  function renderWorkspace() {
    var p = current();
    if (!p) { showHome(); return; }
    $("wsTitle").textContent = p.title;
    $("wsSummary").textContent = p.summary;
    $("wsFeatures").innerHTML = p.features.map(function (f) {
      return "<span class='chip'>" + esc(f) + "</span>";
    }).join("");

    var counts = countBy(p);
    $("countConfirmed").textContent = counts.confirmed;
    $("countUnclear").textContent = counts.unclear;
    $("countMissing").textContent = counts.missing;
    $("countApproved").textContent = counts.approved;
    var answered = p.questions.filter(function (q) { return q.answer; }).length;
    $("countProgress").textContent = p.questions.length
      ? Math.round((answered / p.questions.length) * 100) + "%" : "100%";
    var remaining = p.questions.length - answered;
    $("clarifyBadge").textContent = remaining > 0 ? String(remaining) : "";

    document.querySelectorAll(".tab").forEach(function (t) {
      t.classList.toggle("active", t.getAttribute("data-tab") === state.tab);
    });
    ["requirements", "clarify", "ledger", "brief"].forEach(function (name) {
      $("panel-" + name).hidden = state.tab !== name;
    });
    document.querySelectorAll("#filterRow .chip").forEach(function (c) {
      c.classList.toggle("active", c.getAttribute("data-filter") === state.filter);
    });

    renderRequirements(p);
    renderQuestions(p);
    renderLedger(p);
    renderBrief(p);
  }

  function answerFor(p, reqId) {
    var q = p.questions.filter(function (x) { return x.requirementId === reqId; })[0];
    return q && q.answer ? q.answer : "";
  }

  function renderRequirements(p) {
    var list = $("reqList");
    list.innerHTML = "";
    var items = p.requirements.filter(function (r) {
      if (state.filter === "all") return true;
      if (state.filter === "approved" || state.filter === "rejected") return r.status === state.filter;
      return r.type === state.filter;
    });
    $("reqEmpty").hidden = items.length > 0;
    items.forEach(function (r) {
      var answer = answerFor(p, r.id);
      var card = document.createElement("article");
      card.className = "req-card" + (r.status === "rejected" ? " rejected" : "");
      card.innerHTML =
        "<div class='req-top'><h3>" + esc(r.title) + "</h3>" +
          "<span class='badge badge-" + esc(r.status === "pending" ? r.type : r.status) + "'>" +
          esc(r.status === "pending" ? r.type : r.status) + "</span></div>" +
        "<p class='req-detail'>" + esc(r.detail) + "</p>" +
        (r.evidence ? "<blockquote class='evidence'>“" + esc(r.evidence) + "”</blockquote>" : "") +
        (answer ? "<p class='answer-note'>Client answer: " + esc(answer) + "</p>" : "") +
        "<div class='req-actions'>" +
          "<button class='btn btn-ghost btn-small btn-approve' data-act='approve'>Approve</button>" +
          "<button class='btn btn-ghost btn-small' data-act='edit'>Edit</button>" +
          "<button class='btn btn-ghost btn-small btn-reject' data-act='reject'>Reject</button>" +
        "</div>" +
        "<div class='edit-wrap' hidden>" +
          "<textarea class='edit-box' rows='3'>" + esc(r.title) + "</textarea>" +
          "<div class='req-actions'><button class='btn btn-primary btn-small' data-act='save-edit'>Save</button>" +
          "<button class='btn btn-ghost btn-small' data-act='cancel-edit'>Cancel</button></div>" +
        "</div>";
      card.querySelectorAll("[data-act]").forEach(function (btn) {
        btn.addEventListener("click", function () {
          var act = btn.getAttribute("data-act");
          if (act === "approve") setStatus(p, r, "approved");
          else if (act === "reject") setStatus(p, r, "rejected");
          else if (act === "edit") card.querySelector(".edit-wrap").hidden = false;
          else if (act === "cancel-edit") card.querySelector(".edit-wrap").hidden = true;
          else if (act === "save-edit") {
            var value = card.querySelector(".edit-box").value.trim();
            if (!value) return;
            var old = r.title;
            r.title = value;
            E.addLedgerEntry(p.ledger, "Requirement edited", "“" + old + "” → “" + value + "”")
              .then(function () { touch(p); renderWorkspace(); });
          }
        });
      });
      list.appendChild(card);
    });
  }

  function setStatus(p, r, status) {
    r.status = status;
    E.addLedgerEntry(p.ledger, "Requirement " + status, r.title)
      .then(function () { touch(p); renderWorkspace(); });
  }

  function renderQuestions(p) {
    var list = $("questionList");
    list.innerHTML = "";
    $("questionEmpty").hidden = p.questions.length > 0;
    p.questions.forEach(function (q) {
      var req = p.requirements.filter(function (r) { return r.id === q.requirementId; })[0];
      var card = document.createElement("article");
      card.className = "req-card";
      card.innerHTML =
        "<div class='req-top'><h3>" + esc(q.question) + "</h3>" +
          "<span class='badge badge-" + esc(q.kind) + "'>" + esc(q.kind) + "</span></div>" +
        (req ? "<p class='req-detail'>" + esc(req.title) + "</p>" : "") +
        (req && req.evidence ? "<blockquote class='evidence'>“" + esc(req.evidence) + "”</blockquote>" : "") +
        "<div class='options'>" + q.options.map(function (opt) {
          return "<button type='button' class='option" + (q.answer === opt ? " selected" : "") +
            "' data-option='" + esc(opt) + "'>" + esc(opt) + "</button>";
        }).join("") + "</div>" +
        "<div class='custom-answer'>" +
          "<input type='text' placeholder='Or type the client’s exact answer…' value='" +
            esc(q.options.indexOf(q.answer) === -1 ? q.answer : "") + "'>" +
          "<button type='button' class='btn btn-primary btn-small'>Save answer</button>" +
        "</div>" +
        (q.answer ? "<p class='answer-note'>Answered: " + esc(q.answer) + "</p>" : "");
      card.querySelectorAll("[data-option]").forEach(function (btn) {
        btn.addEventListener("click", function () { saveAnswer(p, q, btn.getAttribute("data-option")); });
      });
      var input = card.querySelector("input");
      card.querySelector(".custom-answer .btn").addEventListener("click", function () {
        if (input.value.trim()) saveAnswer(p, q, input.value.trim());
      });
      input.addEventListener("keydown", function (ev) {
        if (ev.key === "Enter" && input.value.trim()) saveAnswer(p, q, input.value.trim());
      });
      list.appendChild(card);
    });
  }

  function saveAnswer(p, q, answer) {
    q.answer = answer;
    var req = p.requirements.filter(function (r) { return r.id === q.requirementId; })[0];
    if (req && req.status === "pending") req.status = "approved";
    E.addLedgerEntry(p.ledger, "Clarification answered", q.question + " → " + answer)
      .then(function () { touch(p); renderWorkspace(); });
  }

  function renderLedger(p) {
    var list = $("ledgerList");
    list.innerHTML = p.ledger.map(function (e) {
      return "<div class='ledger-entry'>" +
        "<div class='l-top'><strong>#" + e.index + " · " + esc(e.action) + "</strong>" +
        "<time>" + esc(new Date(e.ts).toLocaleString()) + "</time></div>" +
        "<p class='l-detail'>" + esc(e.detail) + "</p>" +
        "<p class='hash'>hash " + esc(e.hash) + "<br>prev " + esc(e.prevHash) + "</p></div>";
    }).join("") || "<p class='empty'>No ledger entries yet.</p>";
  }

  function verify() {
    var p = current();
    if (!p) return;
    var out = $("verifyResult");
    out.textContent = "Verifying…";
    out.className = "verify-result";
    E.verifyLedger(p.ledger).then(function (result) {
      if (result.valid) {
        out.textContent = "✓ Chain valid — " + result.checked + " of " + p.ledger.length + " entries verified. Nothing was altered.";
        out.className = "verify-result ok";
      } else {
        out.textContent = "✗ Chain broken at entry #" + result.brokenAt + " — a past record was modified.";
        out.className = "verify-result bad";
      }
    }).catch(function () {
      out.textContent = "Verification could not run in this browser (crypto.subtle unavailable — use HTTPS).";
      out.className = "verify-result bad";
    });
  }

  /* ---------- Brief ---------- */
  function briefMarkdown(p) {
    var lines = [];
    lines.push("# Project Brief — " + p.title, "");
    lines.push("Generated by BriefBuddy on " + new Date().toLocaleDateString() + ".", "");
    lines.push("## Summary", p.summary, "");
    if (p.features.length) lines.push("**Detected scope:** " + p.features.join(", "), "");
    lines.push("## Original client request", "> " + p.request.replace(/\n/g, "\n> "), "");

    function section(title, items) {
      lines.push("## " + title);
      if (!items.length) { lines.push("- None.", ""); return; }
      items.forEach(function (r) {
        var answer = answerFor(p, r.id);
        lines.push("- **" + r.title + "**" + (r.status !== "pending" ? " _(" + r.status + ")_" : ""));
        if (answer) lines.push("  - Client answer: " + answer);
        if (r.evidence && r.type === "confirmed") lines.push("  - Evidence: “" + r.evidence + "”");
      });
      lines.push("");
    }
    section("Confirmed requirements", p.requirements.filter(function (r) { return r.type === "confirmed" && r.status !== "rejected"; }));
    section("Clarified decisions", p.requirements.filter(function (r) { return r.type !== "confirmed" && answerFor(p, r.id); }));
    section("Still to decide", p.requirements.filter(function (r) { return r.type !== "confirmed" && !answerFor(p, r.id) && r.status !== "rejected"; }));

    lines.push("## Recommended tech stack", "", "| Area | Choice | Why |", "|---|---|---|");
    p.tech.forEach(function (t) { lines.push("| " + t.area + " | " + t.choice + " | " + t.reason + " |"); });
    lines.push("", "## Decision ledger", "",
      p.ledger.length + " hash-chained entries (SHA-256). Latest hash: " +
      (p.ledger.length ? p.ledger[p.ledger.length - 1].hash : "—"), "");
    return lines.join("\n");
  }

  function renderBrief(p) {
    function items(list) {
      if (!list.length) return "<p>None.</p>";
      return "<ul>" + list.map(function (r) {
        var answer = answerFor(p, r.id);
        return "<li><strong>" + esc(r.title) + "</strong>" +
          (r.status !== "pending" ? " <em>(" + esc(r.status) + ")</em>" : "") +
          (answer ? "<br>Client answer: " + esc(answer) : "") +
          (r.evidence && r.type === "confirmed" ? "<blockquote>“" + esc(r.evidence) + "”</blockquote>" : "") +
          "</li>";
      }).join("") + "</ul>";
    }
    $("briefContent").innerHTML =
      "<h1>Project Brief — " + esc(p.title) + "</h1>" +
      "<p class='b-meta'>Generated by BriefBuddy on " + esc(new Date().toLocaleDateString()) + "</p>" +
      "<h2>Summary</h2><p>" + esc(p.summary) + "</p>" +
      (p.features.length ? "<p><strong>Detected scope:</strong> " + esc(p.features.join(", ")) + "</p>" : "") +
      "<h2>Original client request</h2><blockquote>" + esc(p.request) + "</blockquote>" +
      "<h2>Confirmed requirements</h2>" + items(p.requirements.filter(function (r) { return r.type === "confirmed" && r.status !== "rejected"; })) +
      "<h2>Clarified decisions</h2>" + items(p.requirements.filter(function (r) { return r.type !== "confirmed" && answerFor(p, r.id); })) +
      "<h2>Still to decide</h2>" + items(p.requirements.filter(function (r) { return r.type !== "confirmed" && !answerFor(p, r.id) && r.status !== "rejected"; })) +
      "<h2>Recommended tech stack</h2><table><thead><tr><th>Area</th><th>Choice</th><th>Why</th></tr></thead><tbody>" +
      p.tech.map(function (t) {
        return "<tr><td>" + esc(t.area) + "</td><td>" + esc(t.choice) + "</td><td>" + esc(t.reason) + "</td></tr>";
      }).join("") + "</tbody></table>" +
      "<h2>Decision ledger</h2><p>" + p.ledger.length + " hash-chained entries (SHA-256). Latest hash: " +
      esc(p.ledger.length ? p.ledger[p.ledger.length - 1].hash : "—") + "</p>";
  }

  /* ---------- Wire up ---------- */
  $("analyseBtn").addEventListener("click", analyse);
  $("requestInput").addEventListener("input", updateCharHint);
  $("requestInput").addEventListener("keydown", function (ev) {
    if ((ev.metaKey || ev.ctrlKey) && ev.key === "Enter") analyse();
  });
  $("backBtn").addEventListener("click", showHome);
  $("brandHome").addEventListener("click", function (ev) { ev.preventDefault(); showHome(); });
  $("navNew").addEventListener("click", function () {
    showHome();
    $("requestInput").focus();
  });
  $("navSaved").addEventListener("click", function () {
    showHome();
    $("savedSection").scrollIntoView({ behavior: "smooth" });
  });
  document.querySelectorAll(".tab").forEach(function (t) {
    t.addEventListener("click", function () {
      state.tab = t.getAttribute("data-tab");
      $("verifyResult").textContent = "";
      renderWorkspace();
    });
  });
  document.querySelectorAll("#filterRow .chip").forEach(function (c) {
    c.addEventListener("click", function () {
      state.filter = c.getAttribute("data-filter");
      renderWorkspace();
    });
  });
  document.querySelectorAll(".stat-tile[data-filter]").forEach(function (tile) {
    tile.addEventListener("click", function () {
      state.filter = tile.getAttribute("data-filter");
      state.tab = "requirements";
      renderWorkspace();
    });
  });
  $("verifyBtn").addEventListener("click", verify);
  $("copyBriefBtn").addEventListener("click", function () {
    var p = current();
    if (!p) return;
    var text = briefMarkdown(p);
    function done() { $("copyHint").textContent = "Copied to clipboard."; }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, function () { fallbackCopy(text); done(); });
    } else { fallbackCopy(text); done(); }
  });
  function fallbackCopy(text) {
    var ta = document.createElement("textarea");
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand("copy"); } catch (err) { /* clipboard unavailable */ }
    document.body.removeChild(ta);
  }
  $("downloadBriefBtn").addEventListener("click", function () {
    var p = current();
    if (!p) return;
    var blob = new Blob([briefMarkdown(p)], { type: "text/markdown" });
    var a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = p.title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") + "-brief.md";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
  });
  $("printBriefBtn").addEventListener("click", function () { window.print(); });

  renderSaved();
  updateCharHint();
})();
