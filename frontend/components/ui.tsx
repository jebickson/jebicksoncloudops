"use client";

import { CircleAlert, Layers3, X } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";
import { Button } from "./ui/button";

export { Button };

export function Badge({ children, tone }: { children: ReactNode; tone?: string }) {
  const key = (tone || String(children)).toLowerCase();
  const color = ["success", "running", "healthy", "active", "low", "read"].includes(key) ? "green" :
    ["failed", "error", "high"].includes(key) ? "red" :
    ["building", "warning", "medium", "review", "staging"].includes(key) ? "amber" :
    ["production", "demo", "simulation", "unread"].includes(key) ? "blue" : "muted";
  return <span className={"badge badge-" + color}><i />{children}</span>;
}

export function Empty({ title = "Nothing to show yet", description, children }: {
  title?: string; description?: string; children?: ReactNode;
}) {
  return <div className="empty"><span className="empty-icon"><Layers3 size={21} /></span><h3>{title}</h3>
    {description && <p>{description}</p>}{children}</div>;
}

export function Failure({ text, retry }: { text: string; retry?: () => void }) {
  return <div className="failure" role="alert"><CircleAlert size={17} /><span>{text}</span>{retry && <Button variant="secondary" onClick={retry}>Retry</Button>}</div>;
}

export function Skeleton() {
  return <div className="loading-grid" aria-label="Loading workspace" role="status">
    <div className="skeleton skeleton-title" /><div className="skeleton skeleton-block" /><div className="skeleton skeleton-block" />
  </div>;
}

export function Modal({ title, children, close }: { title: string; children: ReactNode; close: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  return <dialog ref={ref} className="modal" aria-label={title} onCancel={event => { event.preventDefault(); close(); }}
    onClick={event => {
      if (event.target !== event.currentTarget) return;
      const bounds = event.currentTarget.getBoundingClientRect();
      if (event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom) close();
    }}>
      <header><h2>{title}</h2><Button variant="ghost" aria-label="Close dialog" onClick={close}><X size={18} /></Button></header>
      {children}
    </dialog>;
}

export function Table({ headings, children }: { headings: string[]; children: ReactNode }) {
  return <div className="table-scroll"><table><thead><tr>{headings.map(heading => <th key={heading} scope="col">{heading}</th>)}</tr></thead>
    <tbody>{children}</tbody></table></div>;
}
