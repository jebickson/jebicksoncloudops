import { Layers3 } from "lucide-react";

export function Brand({ compact = false }: { compact?: boolean }) {
  return <span className="brand"><span className="brand-mark"><Layers3 size={19} strokeWidth={2.3} /></span>
    {!compact && <span>Jebi<span className="brand-accent">Cloud</span>Ops</span>}</span>;
}
