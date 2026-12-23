/**
 * Settings — account/guest identity and live integration status from
 * GET /api/health, including whether Gemini (the intelligence layer) is
 * actually configured. Unknown/unreachable states are labelled, never
 * dressed up as healthy.
 */

import { useState } from "react";
import { Loader2, LogIn, LogOut, RefreshCw } from "lucide-react";

import { ErrorState, PanelHeader } from "@/components/shared";
import { GeminiPill } from "@/components/AppShell";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { getGuestId } from "@/lib/auth";
import { cn } from "@/lib/utils";

function flatten(value, prefix = "", rows = []) {
  if (value == null) return rows;
  if (typeof value !== "object") {
    rows.push([prefix, value]);
    return rows;
  }
  for (const [key, v] of Object.entries(value)) {
    flatten(v, prefix ? `${prefix} · ${key}` : key, rows);
  }
  return rows;
}

function statusTone(value) {
  if (value === true) return "text-confirmed";
  if (value === false) return "text-missing";
  if (typeof value === "string") {
    if (/^(ok|live|active|configured|connected|ready|enabled|available|true)$/i.test(value.trim())) return "text-confirmed";
    if (/^(off|disabled|missing|unconfigured|disconnected|false|error|down)$/i.test(value.trim())) return "text-missing";
  }
  return "text-muted-foreground";
}

export default function SettingsPanel({
  user, health, healthError, onRefreshHealth, onSignIn, onSignOut, projectCount,
}) {
  const [refreshing, setRefreshing] = useState(false);
  const integrations = health?.integrations;
  const rows = integrations ? flatten(integrations) : [];

  async function refresh() {
    setRefreshing(true);
    try {
      await onRefreshHealth();
    } finally {
      setRefreshing(false);
    }
  }

  return (
    <section aria-label="Settings">
      <PanelHeader
        title="Settings"
        description="Your identity in this browser and the backend's live integration status."
      />

      <div className="grid gap-4">
        <Card className="p-6">
          <h2 className="mb-3 text-base font-bold">Account</h2>
          {user ? (
            <>
              <dl className="grid gap-1.5 text-[0.95rem]">
                {user.name && (
                  <div className="flex gap-3"><dt className="font-bold">Name:</dt><dd className="text-muted-foreground">{user.name}</dd></div>
                )}
                {user.email && (
                  <div className="flex gap-3"><dt className="font-bold">Email:</dt><dd className="text-muted-foreground">{user.email}</dd></div>
                )}
                <div className="flex gap-3">
                  <dt className="font-bold">Session:</dt>
                  <dd className="text-muted-foreground">
                    {user._unverified
                      ? "Stored locally, but the auth API could not verify it just now."
                      : "Signed in. Tokens are kept in this browser and refreshed automatically."}
                  </dd>
                </div>
              </dl>
              <div className="mt-4">
                <Button variant="ghost" size="sm" onClick={onSignOut}>
                  <LogOut /> Sign out
                </Button>
              </div>
            </>
          ) : (
            <>
              <p className="text-[0.95rem] text-muted-foreground">
                You are in <strong className="text-foreground">guest mode</strong> — the full
                analysis, discovery, proposal, boardroom, change, quality and reports flow
                works without an account. Signing in is optional.
              </p>
              <p className="mt-2 break-all text-[0.85rem] text-faint">
                Guest id sent with requests (X-Guest-Id): {getGuestId()}
              </p>
              <div className="mt-4">
                <Button variant="ghost" size="sm" onClick={onSignIn}>
                  <LogIn /> Sign in / register
                </Button>
              </div>
            </>
          )}
          <p className="mt-4 text-[0.9rem] text-muted-foreground">
            Saved projects in this browser: <strong className="text-foreground">{projectCount}</strong>
          </p>
        </Card>

        <Card className="p-6">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-base font-bold">Integrations &amp; Gemini status</h2>
            <div className="flex items-center gap-2">
              <GeminiPill health={health} healthError={healthError} />
              <Button variant="ghost" size="sm" onClick={refresh} disabled={refreshing}>
                {refreshing ? <Loader2 className="animate-spin" /> : <RefreshCw />} Recheck
              </Button>
            </div>
          </div>

          {healthError ? (
            <ErrorState
              title="Backend health check failed"
              error={healthError}
              onRetry={refresh}
              hint="Analysis still works via the built-in deterministic engine, and its output is labelled as fallback — never as Gemini."
            />
          ) : !health ? (
            <p className="flex items-center gap-2 text-muted-foreground" role="status">
              <Loader2 className="size-4 animate-spin" aria-hidden="true" /> Checking /api/health…
            </p>
          ) : (
            <>
              <dl className="mb-4 grid gap-1.5 text-[0.95rem]">
                {health.service && (
                  <div className="flex gap-3"><dt className="font-bold">Service:</dt><dd className="text-muted-foreground">{String(health.service)}</dd></div>
                )}
                {health.version && (
                  <div className="flex gap-3"><dt className="font-bold">Version:</dt><dd className="text-muted-foreground">{String(health.version)}</dd></div>
                )}
                {"ok" in health && (
                  <div className="flex gap-3">
                    <dt className="font-bold">API:</dt>
                    <dd className={health.ok ? "text-confirmed" : "text-missing"}>
                      {health.ok ? "Responding" : "Reporting a problem"}
                    </dd>
                  </div>
                )}
              </dl>
              {rows.length ? (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[420px] border-collapse text-left text-[0.92rem]">
                    <caption className="sr-only">Integration status reported by the API</caption>
                    <thead>
                      <tr className="border-b border-white/[0.12] text-muted-foreground">
                        <th scope="col" className="py-2 pr-3 font-bold">Integration</th>
                        <th scope="col" className="py-2 font-bold">Status (as reported)</th>
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map(([key, value]) => (
                        <tr key={key} className="border-b border-white/[0.06]">
                          <td className="py-2.5 pr-3 font-semibold">{key}</td>
                          <td className={cn("py-2.5 font-semibold", statusTone(value))}>
                            {typeof value === "boolean" ? (value ? "Configured / on" : "Not configured / off") : String(value)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="text-[0.93rem] text-faint">
                  The health endpoint responded but reported no integration details, so
                  Gemini availability is unconfirmed. AI outputs remain source-labelled.
                </p>
              )}
              <p className="mt-4 text-[0.88rem] text-faint">
                Gemini is the intelligence layer across analysis, discovery, proposal,
                boardroom, change, quality, Q&amp;A and debate. When it is not configured,
                deterministic fallback engines answer instead — and every output says which
                one produced it.
              </p>
            </>
          )}
        </Card>
      </div>
    </section>
  );
}
