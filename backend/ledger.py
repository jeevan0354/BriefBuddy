"""SHA-256 hash-chained audit ledger.

Every project carries a ledger of entries. Each entry hashes its own
payload together with the previous entry's hash, so editing or
reordering any past entry breaks the chain and is detected by
:func:`verify_ledger`. The payload format matches the original
browser engine exactly::

    [index, ts, action, detail, prevHash].join("|")
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any, Optional

GENESIS = "GENESIS"


def sha256_hex(message: str) -> str:
    return hashlib.sha256(str(message).encode("utf-8")).hexdigest()


def entry_payload(entry: dict[str, Any]) -> str:
    """Canonical string that gets hashed for an entry."""
    return "|".join(
        [
            str(entry.get("index", "")),
            str(entry.get("ts", "")),
            str(entry.get("action", "")),
            str(entry.get("detail", "")),
            str(entry.get("prevHash", "")),
        ]
    )


def make_entry(
    ledger: list[dict[str, Any]],
    action: str,
    detail: str = "",
    ts: Optional[str] = None,
) -> dict[str, Any]:
    """Append a new hash-chained entry to ``ledger`` and return it."""
    prev = ledger[-1] if ledger else None
    entry: dict[str, Any] = {
        "index": len(ledger),
        "ts": ts or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "action": str(action),
        "detail": str(detail or ""),
        "prevHash": prev.get("hash", GENESIS) if prev else GENESIS,
        "hash": "",
    }
    entry["hash"] = sha256_hex(entry_payload(entry))
    ledger.append(entry)
    return entry


def verify_ledger(ledger: list[dict[str, Any]]) -> dict[str, Any]:
    """Recompute the whole chain.

    Returns ``{valid, checked, brokenAt}`` where ``brokenAt`` is the
    index of the first entry that fails (``-1`` when valid) and
    ``checked`` is how many entries verified cleanly before it.
    """
    if not isinstance(ledger, list):
        return {"valid": False, "checked": 0, "brokenAt": 0}
    for i, entry in enumerate(ledger):
        if not isinstance(entry, dict):
            return {"valid": False, "checked": i, "brokenAt": i}
        expected_prev = GENESIS if i == 0 else ledger[i - 1].get("hash")
        if entry.get("prevHash") != expected_prev or entry.get("index") != i:
            return {"valid": False, "checked": i, "brokenAt": i}
        if sha256_hex(entry_payload(entry)) != entry.get("hash"):
            return {"valid": False, "checked": i, "brokenAt": i}
    return {"valid": True, "checked": len(ledger), "brokenAt": -1}
