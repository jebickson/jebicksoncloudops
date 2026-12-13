import { Suspense } from "react";
import { notFound } from "next/navigation";
import WorkspaceApp from "@/components/workspace";
import { pages } from "@/lib/navigation";
import { Skeleton } from "@/components/ui";

export function generateStaticParams() { return pages.map(page => ({ section: page.key })); }

export default async function WorkspacePage({ params }: { params: Promise<{ section: string }> }) {
  const { section } = await params;
  if (!pages.some(page => page.key === section)) notFound();
  return <Suspense fallback={<Skeleton />}><WorkspaceApp section={section} /></Suspense>;
}
