"""Vercel entrypoint for the BriefBuddy Python backend.

Vercel's Python runtime serves the ASGI ``app`` exported here
(FastAPI). All routes live under ``/api`` (see ``backend/main.py``);
WebSocket progress streaming works on Fluid compute, and the
frontend falls back to ``POST /api/analyze`` when it cannot connect.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.main import app  # noqa: E402,F401
