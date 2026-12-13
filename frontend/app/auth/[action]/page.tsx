import { Suspense } from "react";
import AuthForm from "@/components/auth-form";
import { notFound } from "next/navigation";

export default async function AuthPage({ params }: { params: Promise<{ action: string }> }) {
  const { action } = await params;
  if (!["login", "register", "forgot", "reset", "callback"].includes(action)) notFound();
  return <Suspense fallback={<main className="auth-screen">Loading authentication…</main>}><AuthForm key={action} action={action} /></Suspense>;
}
