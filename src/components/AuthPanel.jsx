/**
 * Optional sign-in / register. Guest mode is the default and the whole
 * core flow works without an account — this screen says so plainly and
 * never blocks analysis behind auth.
 */

import { useState } from "react";
import { Loader2, LogIn, UserPlus } from "lucide-react";

import { ErrorState, PanelHeader } from "@/components/shared";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { login, register } from "@/lib/auth";

export default function AuthPanel({ mode, setMode, onSignedIn, onContinueGuest }) {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const isRegister = mode === "register";

  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      const auth = isRegister
        ? await register({ name: name.trim(), email: email.trim(), password })
        : await login({ email: email.trim(), password });
      onSignedIn(auth.user || { email: email.trim(), name: name.trim() || undefined });
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-label={isRegister ? "Create account" : "Sign in"} className="mx-auto max-w-[520px]">
      <PanelHeader
        title={isRegister ? "Create account" : "Sign in"}
        description="Optional. BriefBuddy's full analysis flow works as a guest — an account only attaches your identity to requests."
      />

      <div className="mb-4 flex gap-2" role="group" aria-label="Auth mode">
        <Button
          variant={isRegister ? "ghost" : "default"}
          size="sm"
          aria-pressed={!isRegister}
          onClick={() => { setMode("login"); setError(null); }}
        >
          <LogIn /> Sign in
        </Button>
        <Button
          variant={isRegister ? "default" : "ghost"}
          size="sm"
          aria-pressed={isRegister}
          onClick={() => { setMode("register"); setError(null); }}
        >
          <UserPlus /> Register
        </Button>
      </div>

      {error && (
        <div className="mb-4">
          <ErrorState
            title={isRegister ? "Registration failed" : "Sign-in failed"}
            error={error}
            hint="You can keep using BriefBuddy as a guest — analysis does not need an account."
          />
        </div>
      )}

      <Card className="p-6">
        <form onSubmit={submit} className="grid gap-4">
          {isRegister && (
            <div>
              <label htmlFor="auth-name" className="mb-1.5 block text-sm font-semibold">Name</label>
              <Input
                id="auth-name"
                autoComplete="name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Your name"
              />
            </div>
          )}
          <div>
            <label htmlFor="auth-email" className="mb-1.5 block text-sm font-semibold">Email</label>
            <Input
              id="auth-email"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
            />
          </div>
          <div>
            <label htmlFor="auth-password" className="mb-1.5 block text-sm font-semibold">Password</label>
            <Input
              id="auth-password"
              type="password"
              required
              minLength={isRegister ? 8 : undefined}
              autoComplete={isRegister ? "new-password" : "current-password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={isRegister ? "At least 8 characters" : "Your password"}
            />
          </div>
          <Button type="submit" disabled={busy || !email.trim() || !password}>
            {busy ? <Loader2 className="animate-spin" /> : isRegister ? <UserPlus /> : <LogIn />}
            {busy ? "Please wait…" : isRegister ? "Create account" : "Sign in"}
          </Button>
        </form>
        <div className="mt-4 border-t border-white/[0.08] pt-4 text-center">
          <Button variant="ghost" size="sm" onClick={onContinueGuest}>
            Continue as guest — no account needed
          </Button>
        </div>
      </Card>
    </section>
  );
}
