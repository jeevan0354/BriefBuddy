"""Shared auth/BOLA guard for the sibling routers.

Proposal / boardroom / change / quality / reports endpoints accept a
stateless project payload (guest flow: the project may exist only in
the browser). The guard rule, applied uniformly:

- If the payload (or an explicit ``project_id``) references a project
  that exists in the store, the caller must have access to that stored
  project (owner/editor/viewer, or the owning guest id). No access is
  a 404 — existence of another user's project is never confirmed.
- ``write=True`` additionally rejects viewers (read-only RBAC).
- If no stored project matches, the call is stateless guest work on
  caller-supplied data and proceeds; nothing of anyone else's is read.
- A present-but-invalid Bearer token is a 401, never a silent guest.

Raises ``HTTPException`` (not ``auth.AuthError``) so the routers also
behave correctly when mounted on a bare FastAPI app in tests.
"""

from __future__ import annotations

from typing import Any, Optional

from fastapi import HTTPException

from . import auth, store


def principal_from_headers(headers: Any) -> dict[str, Any]:
    try:
        return auth.resolve_principal(headers)
    except auth.AuthError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.message)


def _project_id_of(project: Any) -> Optional[str]:
    if isinstance(project, dict) and project.get("id"):
        return str(project["id"])
    return None


def guard_project(
    headers: Any,
    project: Any = None,
    project_id: Optional[str] = None,
    *,
    write: bool = False,
) -> tuple[dict[str, Any], Optional[dict[str, Any]], Optional[str]]:
    """Return (principal, stored_project_or_None, role_or_None).

    ``role`` is None for stateless guest work (no stored project).
    """
    principal = principal_from_headers(headers)
    ids = {pid for pid in (project_id, _project_id_of(project)) if pid}
    stored: Optional[dict[str, Any]] = None
    role: Optional[str] = None
    for pid in ids:
        candidate = store.get_project(str(pid))
        if candidate is None:
            continue
        candidate_role = auth.project_role(candidate, principal)
        if candidate_role is None:
            raise HTTPException(status_code=404, detail="Project not found")
        if write and candidate_role == "viewer":
            raise HTTPException(
                status_code=403, detail="Viewers have read-only access")
        stored, role = candidate, candidate_role
    return principal, stored, role


def guard_payloads(
    headers: Any,
    projects: list[Any],
    *,
    write: bool = False,
) -> dict[str, Any]:
    """Guard several payloads (e.g. change compare before/after)."""
    principal = principal_from_headers(headers)
    for project in projects:
        pid = _project_id_of(project)
        if not pid:
            continue
        candidate = store.get_project(pid)
        if candidate is None:
            continue
        role = auth.project_role(candidate, principal)
        if role is None:
            raise HTTPException(status_code=404, detail="Project not found")
        if write and role == "viewer":
            raise HTTPException(
                status_code=403, detail="Viewers have read-only access")
    return principal


def can_persist(role: Optional[str]) -> bool:
    """Viewers may compute but never mutate the stored project."""
    return role != "viewer"


def stamp_ownership(record: dict[str, Any],
                    principal: Optional[dict[str, Any]]) -> dict[str, Any]:
    """Set owner/guest from the principal, dropping payload-spoofed ACLs."""
    principal = principal or {"kind": "guest", "guest_id": None}
    record["owner_id"] = (
        principal.get("user_id") if principal.get("kind") == "user" else None)
    record["guest_id"] = (
        principal.get("guest_id") if principal.get("kind") == "guest" else None)
    record["members"] = []
    return record
