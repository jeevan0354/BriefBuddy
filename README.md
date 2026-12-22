# BriefBuddy

BriefBuddy turns vague client project requests into structured, actionable project briefs.

Paste a client request and BriefBuddy's agents analyse it into **confirmed**, **unclear** and **missing** requirements — each confirmed item backed by an evidence quote from the original text. Answer clarification questions, approve or edit requirements, review technical recommendations, and generate a final brief you can copy, download, or print to PDF. Every step is recorded in a SHA-256 hash-chained activity ledger with a built-in verify check.

## Run it

Static site — no build step, no API keys. Serve this folder with any static host:

```sh
npx serve .
```

## Deploy on Vercel

Import this repository in Vercel with the root directory set to the repository root, no build command, and the default output. Or from this folder:

```sh
vercel deploy --prod
```

Saved projects are stored per-browser in `localStorage`.
