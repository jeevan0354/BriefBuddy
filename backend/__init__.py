"""BriefBuddy backend package.

FastAPI + LangGraph multi-agent analysis of vague client requests,
with Gemini as the LLM, MongoDB for project storage, Redis for
caching / progress pub-sub, a SHA-256 hash-chained audit ledger and
ReportLab PDF briefs. Every integration degrades gracefully when its
environment variable is not set, so the workflow never breaks.
"""

__all__ = ["__version__"]

__version__ = "1.0.0"
