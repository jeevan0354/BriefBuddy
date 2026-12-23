"""Project storage + analysis cache, with graceful fallbacks.

- **MongoDB** (``MONGODB_URI`` env, db ``briefbuddy``, collection
  ``projects``) stores projects when configured and reachable.
- **Redis** caches analyses by SHA-256 of the request text and
  publishes agent progress to the ``briefbuddy:progress`` pub/sub
  channel. Two transports: Upstash REST
  (``UPSTASH_REDIS_REST_URL`` + ``UPSTASH_REDIS_REST_TOKEN``, via
  httpx — preferred on serverless) or ``REDIS_URL`` (redis-py).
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


class UpstashRestRedis:
    """Minimal Upstash Redis REST client (httpx).

    Implements just the commands BriefBuddy uses — ``get``, ``setex``,
    ``publish``, ``ping``, ``incr``, ``expire`` — with the same call
    shapes as redis-py, so cache / pub/sub / rate-limit code works
    unchanged over either transport. The token is sent only in the
    Authorization header and is never logged or returned.
    """

    def __init__(self, rest_url: str, rest_token: str) -> None:
        self._url = rest_url.rstrip("/")
        self._token = rest_token

    def _command(self, *args: Any) -> Any:
        import httpx

        with httpx.Client(timeout=2.0) as client:
            response = client.post(
                self._url,
                json=[str(arg) for arg in args],
                headers={"Authorization": f"Bearer {self._token}"},
            )
        response.raise_for_status()
        payload = response.json()
        if isinstance(payload, dict) and payload.get("error"):
            raise RuntimeError("Upstash Redis command failed")
        return payload.get("result") if isinstance(payload, dict) else None

    def get(self, key: str) -> Optional[str]:
        result = self._command("GET", key)
        return result if isinstance(result, str) else None

    def setex(self, key: str, ttl_seconds: int, value: str) -> bool:
        return self._command("SET", key, value, "EX", int(ttl_seconds)) == "OK"

    def publish(self, channel: str, message: str) -> int:
        return int(self._command("PUBLISH", channel, message) or 0)

    def ping(self) -> bool:
        return self._command("PING") == "PONG"

    def incr(self, key: str) -> int:
        return int(self._command("INCR", key) or 0)

    def expire(self, key: str, ttl_seconds: int) -> bool:
        return bool(self._command("EXPIRE", key, int(ttl_seconds)))


def _upstash_config() -> tuple[str, str]:
    return (
        os.environ.get("UPSTASH_REDIS_REST_URL", "").strip(),
        os.environ.get("UPSTASH_REDIS_REST_TOKEN", "").strip(),
    )


def redis_transport() -> Optional[str]:
    """Which Redis transport is configured: upstash-rest / redis-url."""
    rest_url, rest_token = _upstash_config()
    if rest_url and rest_token:
        return "upstash-rest"
    if os.environ.get("REDIS_URL", "").strip():
        return "redis-url"
    return None


def _redis():
    """Return a Redis client (Upstash REST preferred), or None."""
    global _redis_client, _redis_url_seen
    rest_url, rest_token = _upstash_config()
    if rest_url and rest_token:
        cache_key = f"upstash-rest:{rest_url}"
        if _redis_client is None or _redis_url_seen != cache_key:
            _redis_client = UpstashRestRedis(rest_url, rest_token)
            _redis_url_seen = cache_key
        return _redis_client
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

    transport = redis_transport()
    redis_configured = transport is not None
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
        "redis": {
            "configured": redis_configured,
            "connected": redis_connected,
            "transport": transport,
        },
        "gemini": {"configured": gemini_client.is_configured()},
    }


# ------------------------------------------------------- generic documents
# Users, refresh-token records, ingested sources and discovery sessions
# share the project store's contract: MongoDB collection per kind when
# MONGODB_URI is configured/reachable, in-process dict otherwise (and as
# a mirror, so a Mongo outage never breaks the workflow). Documents are
# plain JSON dicts keyed by their "id" field.

_memory_docs: dict[str, dict[str, dict[str, Any]]] = {}


def _mongo_db():
    uri = os.environ.get("MONGODB_URI", "").strip()
    if not uri:
        return None
    collection = _mongo_collection()  # ensures client is initialised
    if collection is None:
        return None
    try:
        return collection.database
    except Exception:
        return None


def save_doc(kind: str, doc: dict[str, Any]) -> dict[str, Any]:
    """Upsert a document in collection ``kind`` (keyed by doc['id'])."""
    stored = copy.deepcopy(doc)
    doc_id = str(stored["id"])
    with _lock:
        _memory_docs.setdefault(kind, {})[doc_id] = copy.deepcopy(stored)
    db = _mongo_db()
    if db is not None:
        try:
            mongo_doc = copy.deepcopy(stored)
            mongo_doc["_id"] = doc_id
            db[kind].replace_one({"_id": doc_id}, mongo_doc, upsert=True)
        except Exception:
            pass
    return stored


def get_doc(kind: str, doc_id: str) -> Optional[dict[str, Any]]:
    db = _mongo_db()
    if db is not None:
        try:
            doc = db[kind].find_one({"_id": str(doc_id)})
            if doc:
                return _strip_mongo_id(doc)
        except Exception:
            pass
    with _lock:
        doc = _memory_docs.get(kind, {}).get(str(doc_id))
    return copy.deepcopy(doc) if doc else None


def list_docs(kind: str, limit: int = 500) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    db = _mongo_db()
    if db is not None:
        try:
            for doc in db[kind].find({}).limit(limit):
                clean = _strip_mongo_id(doc)
                merged[str(clean.get("id"))] = clean
        except Exception:
            pass
    with _lock:
        for doc_id, doc in _memory_docs.get(kind, {}).items():
            merged.setdefault(doc_id, copy.deepcopy(doc))
    return list(merged.values())[:limit]


def find_doc(kind: str, **fields: Any) -> Optional[dict[str, Any]]:
    """First document whose fields equal ``fields`` (exact match)."""
    db = _mongo_db()
    if db is not None:
        try:
            doc = db[kind].find_one(fields)
            if doc:
                return _strip_mongo_id(doc)
        except Exception:
            pass
    with _lock:
        docs = list(_memory_docs.get(kind, {}).values())
    for doc in docs:
        if all(doc.get(key) == value for key, value in fields.items()):
            return copy.deepcopy(doc)
    return None


def find_docs(kind: str, **fields: Any) -> list[dict[str, Any]]:
    return [
        doc for doc in list_docs(kind)
        if all(doc.get(key) == value for key, value in fields.items())
    ]


def delete_doc(kind: str, doc_id: str) -> bool:
    existed = False
    with _lock:
        existed = _memory_docs.get(kind, {}).pop(str(doc_id), None) is not None
    db = _mongo_db()
    if db is not None:
        try:
            result = db[kind].delete_one({"_id": str(doc_id)})
            existed = existed or result.deleted_count > 0
        except Exception:
            pass
    return existed


def redis_client():
    """Shared Redis client or None (rate limiting / jobs reuse this)."""
    return _redis()


def _reset_memory_for_tests() -> None:
    """Clear in-process state. Test helper only; never called by routes."""
    global _redis_client, _redis_url_seen
    with _lock:
        _memory_projects.clear()
        _memory_docs.clear()
    _redis_client = None
    _redis_url_seen = None
