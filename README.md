# BriefBuddy

BriefBuddy turns vague client project requests into structured, actionable project briefs.

Paste a client request and BriefBuddy's agents analyse it into **confirmed**, **unclear** and **missing** requirements — each confirmed item backed by an evidence quote from the original text. Answer clarification questions, approve or edit requirements, review technical recommendations, and generate a final brief you can copy, download, or print to PDF. Every step is recorded in a SHA-256 hash-chained activity ledger with a built-in verify check.

## AI agents

Analysis runs through a real Google Gemini agent: the six specialised agents
(Supervisor, Requirements, Ambiguity, Missing Info, Tech Advisor, Evidence
Auditor) are orchestrated in `api/analyze.js`, a Vercel serverless function
that calls the Gemini API with structured JSON output and verifies every
evidence quote against the original request before returning it.

The Gemini API key is read from the `GEMINI_API_KEY` environment variable.
**Never commit the key to GitHub.** If the key is not set, the site falls
back to a built-in browser analysis engine so the workflow still completes.

## Run it

```sh
GEMINI_API_KEY=your_key_here npx vercel dev
```

## Deploy on Vercel

1. Import this repository in Vercel (root directory = repository root, no build command).
2. In the Vercel project, go to **Settings → Environment Variables** and add
   `GEMINI_API_KEY` with a key from [Google AI Studio](https://aistudio.google.com/apikey).
   Optionally add `GEMINI_MODEL` to override the default model.
3. Deploy (or redeploy after adding the variable).

Saved projects are stored per-browser in `localStorage`.
