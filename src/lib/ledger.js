/**
 * Tamper-evident decision ledger.
 *
 * Every analysis, clarification answer, edit and approval is appended as an
 * entry whose SHA-256 hash covers the previous entry's hash, so changing any
 * past record breaks verification of the whole chain.
 *
 * Entry shape: { index, ts, action, detail, prevHash, hash }
 * Hash payload: [index, ts, action, detail, prevHash].join("|")
 */

export async function sha256Hex(message) {
  const data = new TextEncoder().encode(String(message));
  const buf = await crypto.subtle.digest("SHA-256", data);
  return Array.from(new Uint8Array(buf))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

function entryPayload(entry) {
  return [entry.index, entry.ts, entry.action, entry.detail, entry.prevHash].join("|");
}

/**
 * Append an entry to `ledger` (mutates the array) and return the entry.
 * Callers persist the project after this resolves.
 */
export async function addLedgerEntry(ledger, action, detail) {
  const prev = ledger.length ? ledger[ledger.length - 1] : null;
  const entry = {
    index: ledger.length,
    ts: new Date().toISOString(),
    action: String(action),
    detail: String(detail || ""),
    prevHash: prev ? prev.hash : "GENESIS",
    hash: "",
  };
  entry.hash = await sha256Hex(entryPayload(entry));
  ledger.push(entry);
  return entry;
}

/**
 * Recompute every hash and link.
 * Returns { valid, checked, brokenAt } where brokenAt is -1 when valid.
 */
export async function verifyLedger(ledger) {
  for (let i = 0; i < ledger.length; i += 1) {
    const entry = ledger[i];
    const expectedPrev = i === 0 ? "GENESIS" : ledger[i - 1].hash;
    if (entry.prevHash !== expectedPrev || entry.index !== i) {
      return { valid: false, checked: i, brokenAt: i };
    }
    const hash = await sha256Hex(entryPayload(entry));
    if (hash !== entry.hash) {
      return { valid: false, checked: i, brokenAt: i };
    }
  }
  return { valid: true, checked: ledger.length, brokenAt: -1 };
}
