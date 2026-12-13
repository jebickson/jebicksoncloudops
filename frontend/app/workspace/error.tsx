"use client";

import { Button, Failure } from "@/components/ui";

export default function ErrorBoundary({ reset }: { error: Error; reset: () => void }) {
  return <main className="auth-screen"><div className="auth-card"><Failure text="The workspace could not be rendered." /><Button onClick={reset}>Try again</Button></div></main>;
}
