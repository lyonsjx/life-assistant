import { FormEvent, ReactNode, useState } from "react";
import { friendlyErrorMessage } from "./errorHandling";
import { KeyRound, LockKeyhole, Loader2, ShieldCheck } from "lucide-react";
import { useAuth } from "./AuthContext";
import { FormField } from "./components/forms";

function deviceName() {
  return navigator.userAgent.includes("Mobile") ? "Mobile browser" : "Desktop browser";
}

function AuthForm({ mode }: { mode: "setup" | "login" }) {
  const auth = useAuth();
  const [username, setUsername] = useState(auth.status?.username ?? "james");
  const [displayName, setDisplayName] = useState(auth.status?.display_name ?? "");
  const [password, setPassword] = useState("");
  const [resetCode, setResetCode] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [isResetOpen, setIsResetOpen] = useState(false);
  const [trustedDevice, setTrustedDevice] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [isResetting, setIsResetting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [resetError, setResetError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSaving(true);
    setError(null);
    try {
      if (mode === "setup") {
        await auth.setup({ username, password, display_name: displayName || null, device_name: deviceName() });
      } else {
        await auth.signIn({ username, password, device_name: deviceName(), trusted_device: trustedDevice });
      }
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Authentication failed"));
    } finally {
      setIsSaving(false);
    }
  }

  async function handlePasswordReset(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsResetting(true);
    setResetError(null);
    setError(null);
    try {
      await auth.resetPassword({
        username,
        reset_code: resetCode || null,
        new_password: newPassword,
        device_name: deviceName(),
        trusted_device: trustedDevice,
      });
    } catch (caught) {
      setResetError(friendlyErrorMessage(caught, "Password reset failed"));
    } finally {
      setIsResetting(false);
    }
  }

  return (
    <main className="min-h-screen bg-stone-950 px-4 py-8 text-stone-100">
      <div className="mx-auto flex min-h-[calc(100vh-4rem)] max-w-md flex-col justify-center gap-4">
        <form onSubmit={handleSubmit} className="w-full rounded-2xl border border-white/10 bg-stone-900 p-6 shadow-2xl">
          <div className="mb-6 flex items-center gap-3">
            <div className="rounded-2xl bg-cyan-500/15 p-3 text-cyan-200">
              {mode === "setup" ? <ShieldCheck className="h-6 w-6" /> : <LockKeyhole className="h-6 w-6" />}
            </div>
            <div>
              <h1 className="text-2xl font-semibold">{mode === "setup" ? "Secure Fitness Planner" : "Welcome back"}</h1>
              <p className="text-sm text-stone-400">
                {mode === "setup" ? "Set a local password before enabling phone or LAN access." : "Unlock your local-first workspace."}
              </p>
            </div>
          </div>
          {auth.sessionExpired && <div className="mb-4 rounded-xl border border-amber-400/30 bg-amber-400/10 px-3 py-2 text-sm text-amber-100">Your session expired. Sign in again to continue.</div>}
          {error && <div className="mb-4 rounded-xl border border-rose-400/30 bg-rose-400/10 px-3 py-2 text-sm text-rose-100">{error}</div>}
          <label className="mb-3 block text-sm font-medium text-stone-200">
            Username
            <input className="mt-1 w-full rounded-xl border border-white/10 bg-stone-950 px-3 py-3 text-stone-100 outline-none ring-cyan-400 focus:ring-2" value={username} onChange={(event) => setUsername(event.target.value)} />
          </label>
          {mode === "setup" && (
            <label className="mb-3 block text-sm font-medium text-stone-200">
              Display name
              <input className="mt-1 w-full rounded-xl border border-white/10 bg-stone-950 px-3 py-3 text-stone-100 outline-none ring-cyan-400 focus:ring-2" value={displayName} onChange={(event) => setDisplayName(event.target.value)} />
            </label>
          )}
          <label className="mb-3 block text-sm font-medium text-stone-200">
            Password
            <input className="mt-1 w-full rounded-xl border border-white/10 bg-stone-950 px-3 py-3 text-stone-100 outline-none ring-cyan-400 focus:ring-2" type="password" value={password} onChange={(event) => setPassword(event.target.value)} />
          </label>
          {mode === "login" && (
            <label className="mb-5 flex items-center gap-3 text-sm text-stone-300">
              <input className="h-5 w-5" type="checkbox" checked={trustedDevice} onChange={(event) => setTrustedDevice(event.target.checked)} />
              Trust this device for a longer local session
            </label>
          )}
          <button className="flex min-h-12 w-full items-center justify-center rounded-xl bg-cyan-500 px-4 py-3 font-semibold text-stone-950 hover:bg-cyan-400 disabled:opacity-60" disabled={isSaving || !username || !password}>
            {isSaving ? <Loader2 className="h-5 w-5 animate-spin" /> : mode === "setup" ? "Set Password" : "Log In"}
          </button>
          <p className="mt-4 text-xs leading-5 text-stone-500">
            This is single-user local authentication. Do not expose the backend to the public internet.
          </p>
        </form>
        {mode === "login" ? (
          <section className="w-full rounded-2xl border border-white/10 bg-stone-900 p-4 shadow-2xl">
            <button
              type="button"
              className="flex min-h-11 w-full items-center justify-between gap-3 rounded-xl border border-white/10 bg-stone-950 px-3 py-3 text-left text-sm font-semibold text-stone-100 hover:border-cyan-300/50"
              onClick={() => setIsResetOpen((current) => !current)}
            >
              <span className="inline-flex items-center gap-2">
                <KeyRound className="h-4 w-4 text-cyan-200" aria-hidden="true" />
                Reset password
              </span>
              <span className="text-xs text-stone-400">{isResetOpen ? "Close" : "Open"}</span>
            </button>
            {isResetOpen ? (
              <form onSubmit={handlePasswordReset} className="mt-4 grid gap-3">
                <p className="text-sm leading-6 text-stone-300">
                  Use the reset code from <span className="font-semibold text-stone-100">LOGIN_PASSWORD_RESET_CODE</span>, set a new password, and this browser will sign in immediately.
                </p>
                {!auth.status?.password_reset_available ? (
                  <div className="rounded-xl border border-amber-400/30 bg-amber-400/10 px-3 py-2 text-sm text-amber-100">
                    Password reset is not enabled yet. Set LOGIN_PASSWORD_RESET_CODE in Railway Variables, redeploy, then use that code here.
                  </div>
                ) : null}
                {resetError ? <div className="rounded-xl border border-rose-400/30 bg-rose-400/10 px-3 py-2 text-sm text-rose-100">{resetError}</div> : null}
                <label className="block text-sm font-medium text-stone-200">
                  Reset code
                  <input
                    className="mt-1 w-full rounded-xl border border-white/10 bg-stone-950 px-3 py-3 text-stone-100 outline-none ring-cyan-400 focus:ring-2"
                    type="password"
                    value={resetCode}
                    onChange={(event) => setResetCode(event.target.value)}
                    autoComplete="one-time-code"
                  />
                </label>
                <label className="block text-sm font-medium text-stone-200">
                  New password
                  <input
                    className="mt-1 w-full rounded-xl border border-white/10 bg-stone-950 px-3 py-3 text-stone-100 outline-none ring-cyan-400 focus:ring-2"
                    type="password"
                    value={newPassword}
                    onChange={(event) => setNewPassword(event.target.value)}
                    autoComplete="new-password"
                  />
                </label>
                <button
                  className="flex min-h-12 w-full items-center justify-center rounded-xl bg-cyan-500 px-4 py-3 font-semibold text-stone-950 hover:bg-cyan-400 disabled:opacity-60"
                  disabled={isResetting || !newPassword || newPassword.length < 8 || (auth.status?.password_reset_available && !resetCode)}
                >
                  {isResetting ? <Loader2 className="h-5 w-5 animate-spin" /> : "Reset and log in"}
                </button>
              </form>
            ) : null}
          </section>
        ) : null}
      </div>
    </main>
  );
}

export default function AuthGate({ children }: { children: ReactNode }) {
  const auth = useAuth();
  const [reauthPassword, setReauthPassword] = useState("");
  const [reauthError, setReauthError] = useState<string | null>(null);

  async function handleReauth(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setReauthError(null);
    try {
      await auth.reauthenticate(reauthPassword);
      setReauthPassword("");
    } catch (caught) {
      setReauthError(friendlyErrorMessage(caught, "Re-authentication failed"));
    }
  }

  if (auth.isLoading) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-stone-950 text-stone-100">
        <Loader2 className="h-6 w-6 animate-spin" />
      </main>
    );
  }
  if (auth.needsSetup) return <AuthForm mode="setup" />;
  if (!auth.isAuthenticated) return <AuthForm mode="login" />;
  return (
    <>
      {children}
      {auth.reauthRequired ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-stone-950/70 px-4">
          <form onSubmit={handleReauth} className="w-full max-w-sm rounded-2xl border border-stone-200 bg-white p-5 shadow-2xl">
            <h2 className="text-lg font-semibold text-slate-950">Confirm it’s you</h2>
            <p className="mt-1 text-sm text-stone-600">This action touches sensitive local data. Re-enter your password to continue.</p>
            {reauthError ? <p className="mt-3 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800">{reauthError}</p> : null}
            <FormField id="reauth-password" label="Password" required className="mt-4" helperText="Sensitive actions need a fresh password check.">
              <input id="reauth-password" className="w-full rounded-md border border-stone-300 px-3 py-3" type="password" value={reauthPassword} onChange={(event) => setReauthPassword(event.target.value)} />
            </FormField>
            <div className="mt-4 flex justify-end gap-2">
              <button type="button" className="rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700" onClick={auth.clearReauthRequired}>Cancel</button>
              <button className="rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white">Continue</button>
            </div>
          </form>
        </div>
      ) : null}
    </>
  );
}
