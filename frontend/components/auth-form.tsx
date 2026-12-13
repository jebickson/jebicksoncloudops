"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowLeft, ArrowRight, Github } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { api, getAuthConfig, message, type AuthConfig } from "@/lib/api";
import { Brand } from "./brand";
import { Button, Failure } from "./ui";

const titles: Record<string, string> = {
  login: "Sign in", register: "Create your account", forgot: "Reset your password",
  reset: "Choose a new password", callback: "Verifying your session",
};

export default function AuthForm({ action }: { action: string }) {
  const router = useRouter();
  const query = useSearchParams();
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [config, setConfig] = useState<AuthConfig>();
  const [link, setLink] = useState<{ token: string; verify: boolean }>();
  const [email, setEmail] = useState("");

  useEffect(() => {
    let cancelled = false;
    getAuthConfig().then(value => {
      if (cancelled) return;
      setConfig(value);
      if (action === "reset") {
        const fragment = new URLSearchParams(window.location.hash.slice(1));
        const token = fragment.get("token");
        if (token) setLink({ token, verify: fragment.get("purpose") === "verify" });
        else setError("Open the link from your email to continue.");
      }
      if (action === "callback") setError("This link has expired. Request a new link to continue.");
    }).catch(issue => { if (!cancelled) setError(message(issue)); });
    return () => { cancelled = true; };
  }, [action]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    const data = new FormData(event.currentTarget);
    const password = String(data.get("password") || "");
    try {
      if (action === "login") {
        await api("/auth/login", "POST", { email, password });
        window.location.replace(new URL("/workspace/overview", window.location.origin));
      } else if (action === "register") {
        const result = await api<{ verification_required: boolean }>("/auth/register", "POST", { email, password });
        if (!result.verification_required) window.location.replace(new URL("/workspace/overview", window.location.origin));
        else setNotice("Check your email for a verification link.");
      } else if (action === "forgot") {
        await api("/auth/forgot-password", "POST", { email });
        setNotice("If this address has an account, a reset link will arrive shortly.");
      } else if (action === "reset" && link) {
        await api(link.verify ? "/auth/verify-email" : "/auth/reset-password", "POST", { token: link.token, password });
        router.replace("/auth/login?updated=1");
      }
    } catch (issue) {
      setError(message(issue));
    } finally {
      setBusy(false);
    }
  }

  const title = link?.verify ? "Verify email and set password" : titles[action];
  return <main className="auth-screen">
    <Link href="/" className="back-link"><ArrowLeft size={16} /> Back to home</Link>
    <div className="auth-card"><Link href="/"><Brand /></Link><h1>{title}</h1>
      {!config ? error ? <Failure text={error} retry={() => window.location.reload()} /> : <p role="status">Loading account settings…</p> :
        config.demo ? <><p>This installation is running in demo mode. You can use the demo workspace now.</p>
        <Button asChild><Link href="/workspace/overview">Open demo workspace <ArrowRight size={17} /></Link></Button></> :
        <>
          {error && <Failure text={error} />}{notice && <p role="status" className="form-notice">{notice}</p>}
          {query.get("error") === "github" && <Failure text="GitHub sign-in could not be completed. Use your existing account if the email is already registered." />}
          {query.get("updated") === "1" && <p role="status" className="form-notice">Password saved. Sign in to continue.</p>}
          {action === "forgot" && !config.email && <p>Password recovery requires an email service on this installation.</p>}
          {action !== "callback" && (action !== "forgot" || config.email) && (action !== "reset" || link) && <form onSubmit={submit} className="form-stack">
            {action !== "reset" && <label>Email address<input name="email" type="email" autoComplete="email" value={email} onChange={event => setEmail(event.target.value)} required /></label>}
            {action !== "forgot" && <label>Password<input name="password" type="password" autoComplete={action === "login" ? "current-password" : "new-password"} minLength={action === "login" ? 1 : 12} maxLength={128} required /></label>}
            <Button type="submit" disabled={busy}>{title} <ArrowRight size={16} /></Button>
          </form>}
          {config.github && (action === "login" || action === "register") && <Button variant="secondary" className="full-width" onClick={() => window.location.assign(new URL("/api/auth/github", window.location.origin))}><Github size={17} /> Continue with GitHub</Button>}
          <div className="auth-links">{action === "login" ? <><Link prefetch={false} href="/auth/forgot">Forgot password?</Link><Link prefetch={false} href="/auth/register">Create an account</Link></> :
            <Link prefetch={false} href="/auth/login">Return to sign in</Link>}</div>
        </>}
    </div>
  </main>;
}
