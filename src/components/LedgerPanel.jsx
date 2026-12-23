/**
 * Ledger — SHA-256 hash-chained decision record for one project.
 * Extracted from the workspace tab so the Ledger nav screen and the
 * workspace share exactly one implementation.
 */

import { useState } from "react";
import { ShieldCheck } from "lucide-react";

import { PanelHeader } from "@/components/shared";
import { Button } from "@/components/ui/button";
import { verifyLedger } from "@/lib/ledger";

export default function LedgerPanel({ project, standalone = false }) {
  const [verifyState, setVerifyState] = useState(null);
  const ledger = project.ledger || [];

  async function handleVerify() {
    setVerifyState({ status: "checking" });
    try {
      const result = await verifyLedger(ledger);
      setVerifyState({ status: "done", ...result, total: ledger.length });
    } catch {
      setVerifyState({ status: "unavailable" });
    }
  }

  const body = (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3.5">
        <p className="text-muted-foreground">
          SHA-256 hash-chained record of analysis, answers, approvals and
          generated artifacts for “{project.title}”. Changing any past entry
          breaks verification of the whole chain.
        </p>
        <Button size="sm" onClick={handleVerify}>
          <ShieldCheck /> Verify chain
        </Button>
      </div>
      <p role="status" className="my-2 min-h-[1.4em] font-bold">
        {verifyState?.status === "checking" && (
          <span className="text-muted-foreground">Verifying…</span>
        )}
        {verifyState?.status === "done" && verifyState.valid && (
          <span className="text-confirmed">
            ✓ Chain valid — {verifyState.checked} of {verifyState.total} entries
            verified. Nothing was altered.
          </span>
        )}
        {verifyState?.status === "done" && !verifyState.valid && (
          <span className="text-missing">
            ✗ Chain broken at entry #{verifyState.brokenAt} — a past record was modified.
          </span>
        )}
        {verifyState?.status === "unavailable" && (
          <span className="text-missing">
            Verification could not run in this browser (crypto.subtle unavailable — use HTTPS).
          </span>
        )}
      </p>
      {ledger.length === 0 ? (
        <p className="py-[18px] text-faint">No ledger entries yet.</p>
      ) : (
        <ol className="grid gap-2.5">
          {ledger.map((entry) => (
            <li
              key={entry.index}
              className="rounded-2xl border border-white/[0.08] bg-cell px-[18px] py-3.5"
            >
              <div className="flex flex-wrap justify-between gap-3">
                <strong className="text-[0.95rem]">
                  #{entry.index} · {entry.action}
                </strong>
                <time className="text-[0.82rem] text-faint">
                  {new Date(entry.ts).toLocaleString()}
                </time>
              </div>
              <p className="mt-1 break-words text-[0.9rem] text-muted-foreground">{entry.detail}</p>
              <p className="mt-2 break-all font-mono text-[0.72rem] text-faint">
                hash {entry.hash}
                <br />
                prev {entry.prevHash}
              </p>
            </li>
          ))}
        </ol>
      )}
    </>
  );

  if (!standalone) return body;
  return (
    <section aria-label="Ledger">
      <PanelHeader title="Ledger" />
      {body}
    </section>
  );
}
