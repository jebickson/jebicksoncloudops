"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowLeft, ArrowRight, Github } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { configured, message, redirectUrl, supabase } from "@/lib/api";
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

  useEffect(() => {
    if (action !== "callback" || !configured) return;
    let cancelled = false;
    async function verify() {
      try {
        const hash = query.get("token_hash");
        const type = query.get("type");
        if (hash && (type === "email" || type === "recovery")) {
          const { error } = await supabase().auth.verifyOtp({ token_hash: hash, type });
          if (error) throw error;
        } else {
          const { data, error } = await supabase().auth.getSession();
          if (error || !data.session) throw new Error("This verification link is invalid or has expired.");
        }
        if (!cancelled) router.replace(query.get("next") === "reset" || type === "recovery" ? "/auth/reset" : "/workspace/overview");
      } catch (issue) {
        if (!cancelled) setError(message(issue));
      }
    }
    void verify();
    return () => { cancelled = true; };
  }, [action, query, router]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    const data = new FormData(event.currentTarget);
    const email = String(data.get("email") || "");
    const password = String(data.get("password") || "");
    try {
      const auth = supabase().auth;
      if (action === "login") {
        const { error } = await auth.signInWithPassword({ email, password });
        if (error) throw error;
        router.replace("/workspace/overview");
      } else if (action === "register") {
        const { data, error } = await auth.signUp({ email, password, options: { emailRedirectTo: redirectUrl() } });
        if (error) throw error;
        if (data.session) router.replace("/workspace/overview");
        else setNotice("Check your email for a verification link.");
      } else if (action === "forgot") {
        const { error } = await auth.resetPasswordForEmail(email, { redirectTo: redirectUrl("reset") });
        if (error) throw error;
        setNotice("If this address has an account, a reset link will arrive shortly.");
      } else if (action === "reset") {
        const { error } = await auth.updateUser({ password });
        if (error) throw error;
        router.replace("/workspace/overview");
      }
    } catch (issue) {
      setError(message(issue));
    } finally {
      setBusy(false);
    }
  }

  async function github() {
    setBusy(true);
    try {
      const { error } = await supabase().auth.signInWithOAuth({ provider: "github", options: { redirectTo: redirectUrl() } });
      if (error) throw error;
    } catch (issue) {
      setError(message(issue));
      setBusy(false);
    }
  }

  return <main className="auth-screen">
    <Link href="/" className="back-link"><ArrowLeft size={16} /> Back to home</Link>
    <div className="auth-card"><Link href="/"><Brand /></Link><h1>{titles[action]}</h1>
      {!configured ? <><p>Account access is available when this installation is connected to Supabase. You can use the demo workspace now.</p>
        <Button asChild><Link href="/workspace/overview">Open demo workspace <ArrowRight size={17} /></Link></Button></> :
        <>
          {error && <Failure text={error} />}{notice && <p role="status" className="form-notice">{notice}</p>}
          {action !== "callback" && <form onSubmit={submit} className="form-stack">
            {action !== "reset" && <label>Email address<input name="email" type="email" autoComplete="email" required /></label>}
            {action !== "forgot" && <label>Password<input name="password" type="password" autoComplete={action === "login" ? "current-password" : "new-password"} minLength={action === "login" ? 1 : 12} maxLength={72} required /></label>}
            <Button type="submit" disabled={busy}>{titles[action]} <ArrowRight size={16} /></Button>
          </form>}
          {(action === "login" || action === "register") && <Button variant="secondary" className="full-width" disabled={busy} onClick={github}><Github size={17} /> Continue with GitHub</Button>}
          <div className="auth-links">{action === "login" ? <><Link href="/auth/forgot">Forgot password?</Link><Link href="/auth/register">Create an account</Link></> :
            <Link href="/auth/login">Return to sign in</Link>}</div>
        </>}
    </div>
  </main>;
}
