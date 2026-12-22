"""Project storage + analysis cache, with graceful fallbacks.

- **MongoDB** (``MONGODB_URI`` env, db ``briefbuddy``, collection
  ``projects``) stores projects when configured and reachable.
- **Redis** (``REDIS_URL`` env) caches analyses by SHA-256 of the
  request text and publishes agent progress to the
  ``briefbuddy:progress`` pub/sub channel.
- Without either env var — or on any connection error — everything
  degrades to an in-process dict / no-op, so the workflow never
  breaks. (In-memory state is per-instance and ephemeral on
  serverless; configure MongoDB/Redis for durable storage.)

No connection string or secret is ever returned or logged.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import threading
from typing import Any, Optional

from . import gemini_client

PROGRESS_CHANNEL = "briefbuddy:progress"
CACHE_TTL_SECONDS = 3600

_lock = threading.Lock()
_memory_projects: dict[str, dict[str, Any]] = {}
_mongo_client: Any = None
_mongo_uri_seen: Optional[str] = None
_redis_client: Any = None
_redis_url_seen: Optional[str] = None


# ------------------------------------------------------------------- MongoDB


def _mongo_collection():
    """Return the projects collection, or None when unavailable."""
    global _mongo_client, _mongo_uri_seen
    uri = os.environ.get("MONGODB_URI", "").strip()
    if not uri:
        return None
    try:
        if _mongo_client is None or _mongo_uri_seen != uri:
            from pymongo import MongoClient

            _mongo_client = MongoClient(uri, serverSelectionTimeoutMS=2000)
            _mongo_uri_seen = uri
        return _mongo_client["briefbuddy"]["projects"]
    except Exception:
        return None


def _strip_mongo_id(doc: dict[str, Any]) -> dict[str, Any]:
    project = dict(doc)
    project.pop("_id", None)
    return project


# --------------------------------------------------------------------- Redis


def _redis():
    """Return a Redis client, or None when unavailable."""
    global _redis_client, _redis_url_seen
    url = os.environ.get("REDIS_URL", "").strip()
    if not url:
        return None
    try:
        if _redis_client is None or _redis_url_seen != url:
            import redis

            _redis_client = redis.Redis.from_url(
                url,
                decode_responses=True,
                socket_connect_timeout=2,
                socket_timeout=2,
            )
            _redis_url_seen = url
        return _redis_client
    except Exception:
        return None


def _cache_key(request_text: str) -> str:
    digest = hashlib.sha256(request_text.strip().encode("utf-8")).hexdigest()
    return f"briefbuddy:analysis:{digest}"


def get_cached_analysis(request_text: str) -> Optional[dict[str, Any]]:
    """Return a cached analysis for this exact request, or None."""
    client = _redis()
    if client is None:
        return None
    try:
        raw = client.get(_cache_key(request_text))
        if raw:
            parsed = json.loads(raw)
            if isinstance(parsed, dict) and parsed.get("requirements"):
                return parsed
    except Exception:
        pass
    return None


def cache_analysis(request_text: str, analysis: dict[str, Any]) -> None:
    client = _redis()
    if client is None:
        return
    try:
        client.setex(
            _cache_key(request_text), CACHE_TTL_SECONDS, json.dumps(analysis)
        )
    except Exception:
        pass


def publish_progress(payload: dict[str, Any]) -> None:
    """Publish an agent-progress event to Redis pub/sub (best effort)."""
    client = _redis()
    if client is None:
        return
    try:
        client.publish(PROGRESS_CHANNEL, json.dumps(payload))
    except Exception:
        pass


# ------------------------------------------------------------------ projects


def save_project(project: dict[str, Any]) -> dict[str, Any]:
    """Upsert a project (MongoDB when available, else in-memory)."""
    stored = copy.deepcopy(project)
    with _lock:
        _memory_projects[str(stored["id"])] = copy.deepcopy(stored)
    collection = _mongo_collection()
    if collection is not None:
        try:
            doc = copy.deepcopy(stored)
            doc["_id"] = str(stored["id"])
            collection.replace_one({"_id": doc["_id"]}, doc, upsert=True)
        except Exception:
            pass  # in-memory copy above keeps the workflow alive
    return stored


def get_project(project_id: str) -> Optional[dict[str, Any]]:
    collection = _mongo_collection()
    if collection is not None:
        try:
            doc = collection.find_one({"_id": str(project_id)})
            if doc:
                return _strip_mongo_id(doc)
        except Exception:
            pass
    with _lock:
        project = _memory_projects.get(str(project_id))
    return copy.deepcopy(project) if project else None


def list_projects() -> list[dict[str, Any]]:
    """All projects, newest first (MongoDB merged with in-memory)."""
    merged: dict[str, dict[str, Any]] = {}
    collection = _mongo_collection()
    if collection is not None:
        try:
            for doc in collection.find({}).sort("createdAt", -1).limit(200):
                project = _strip_mongo_id(doc)
                merged[str(project.get("id"))] = project
        except Exception:
            pass
    with _lock:
        for project_id, project in _memory_projects.items():
            merged.setdefault(project_id, copy.deepcopy(project))
    projects = list(merged.values())
    projects.sort(key=lambda p: str(p.get("createdAt", "")), reverse=True)
    return projects


def delete_project(project_id: str) -> bool:
    existed = False
    with _lock:
        existed = _memory_projects.pop(str(project_id), None) is not None
    collection = _mongo_collection()
    if collection is not None:
        try:
            result = collection.delete_one({"_id": str(project_id)})
            existed = existed or result.deleted_count > 0
        except Exception:
            pass
    return existed


# -------------------------------------------------------------------- status


def status() -> dict[str, Any]:
    """Integration status for /api/health — booleans only, no secrets."""
    mongo_configured = bool(os.environ.get("MONGODB_URI", "").strip())
    mongo_connected = False
    if mongo_configured:
        collection = _mongo_collection()
        if collection is not None:
            try:
                collection.database.client.admin.command("ping")
                mongo_connected = True
            except Exception:
                mongo_connected = False

    redis_configured = bool(os.environ.get("REDIS_URL", "").strip())
    redis_connected = False
    if redis_configured:
        client = _redis()
        if client is not None:
            try:
                redis_connected = bool(client.ping())
            except Exception:
                redis_connected = False

    return {
        "mongodb": {"configured": mongo_configured, "connected": mongo_connected},
        "redis": {"configured": redis_configured, "connected": redis_connected},
        "gemini": {"configured": gemini_client.is_configured()},
    }
