"use client";

import Link from "next/link";
import { motion, useReducedMotion } from "framer-motion";
import { Activity, ArrowRight, ArrowUpRight, Box, CheckCircle2, Cloud, Code2, Database, GitBranch, GitCommitHorizontal, Layers3, Menu, Rocket, ShieldCheck, Terminal, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Brand } from "@/components/brand";
import { Badge, Button } from "@/components/ui";
import { getAuthConfig } from "@/lib/api";

const features = [
  { icon: Layers3, title: "Project management", detail: "Bring repositories, environments, and deployment settings into one workspace." },
  { icon: Rocket, title: "Deployments & pipelines", detail: "Follow builds, tests, and releases from commit to deployment." },
  { icon: Activity, title: "Infrastructure monitoring", detail: "Track resource usage and inspect logs from the same dashboard." },
  { icon: ShieldCheck, title: "Security & access", detail: "Manage team roles, encrypted variables, and workspace audit history." },
];

function ConsolePreview() {
  return <div className="console-preview" aria-label="Preview of the demo deployment dashboard">
    <div className="console-chrome"><div className="window-dots"><i /><i /><i /></div><span><ShieldCheck size={12} /> cloudops / overview</span><Terminal size={14} /></div>
    <div className="console-body">
      <aside className="preview-rail"><span><Layers3 size={16} /></span><Activity size={16} /><Box size={16} /><Rocket size={16} /><GitBranch size={16} /></aside>
      <div className="preview-content">
        <div className="preview-heading"><div><span>WORKSPACE / OVERVIEW</span><strong>Deployment activity</strong></div><Badge tone="demo">Demo data</Badge></div>
        <div className="preview-stats">
          <div><small>Total deployments</small><strong>28</strong></div>
          <div><small>Successful</small><strong>24</strong></div>
          <div><small>Success rate</small><strong>85.7%</strong></div>
        </div>
        <div className="preview-graph">
          <div className="preview-graph-label"><span><i /> Deployments</span><small>Last 7 days</small></div>
          <div className="preview-bars" aria-hidden="true">{[23, 49, 38, 68, 47, 58, 72, 54, 82, 66, 91, 77, 99, 83].map((height, index) =>
            <i key={index} style={{ height: height + "%", opacity: .34 + index * .043 }} />)}</div>
          <div className="preview-axis"><span>Mon</span><span>Tue</span><span>Wed</span><span>Thu</span><span>Fri</span><span>Sat</span><span>Sun</span></div>
        </div>
        <div className="preview-event"><span className="preview-check"><CheckCircle2 size={14} /></span><span><strong>web-platform</strong><small><GitCommitHorizontal size={12} /> a7f3c21 · main</small></span><Badge>Success</Badge></div>
      </div>
    </div>
  </div>;
}

export default function Home() {
  const [menu, setMenu] = useState(false);
  const [demo, setDemo] = useState(false);
  useEffect(() => {
    void getAuthConfig().then(settings => setDemo(settings.demo)).catch(() => {});
  }, []);
  const reduce = useReducedMotion();
  const start = demo ? "/workspace/overview" : "/auth/register";
  return <div className="marketing">
    <header className="marketing-header"><div className="site-width marketing-nav">
      <Link href="/" aria-label="JebiCloudOps home"><Brand /></Link>
      <Button variant="ghost" className="marketing-menu" aria-label={menu ? "Close navigation" : "Open navigation"} aria-expanded={menu} onClick={() => setMenu(!menu)}>{menu ? <X size={21} /> : <Menu size={21} />}</Button>
      <nav aria-label="Main navigation" className={menu ? "marketing-links is-open" : "marketing-links"}>
        <a href="#platform" onClick={() => setMenu(false)}>Platform</a><a href="#architecture" onClick={() => setMenu(false)}>Architecture</a>
        <Link href="/workspace/documentation">Docs <ArrowUpRight size={13} /></Link>
      </nav>
      <div className="marketing-actions"><Button asChild variant="ghost"><Link href="/auth/login">Sign in</Link></Button>
        <Button asChild><Link href={start}>Get started <ArrowRight size={15} /></Link></Button></div>
    </div></header>
    <main>
      <section className="hero-section"><div className="site-width hero-grid">
        <motion.div className="hero-copy" initial={reduce ? false : { opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .42 }}>
          <div className="hero-tag"><i /> CLOUD-NATIVE DEVELOPER PLATFORM</div>
          <h1>From commit<br />to production.</h1>
          <p>One workspace for projects, deployments, and infrastructure. See what’s running, what’s changing, and where to investigate.</p>
          <div className="hero-actions"><Button asChild><Link href={start}>{demo ? "Launch demo" : "Get started"} <ArrowRight size={17} /></Link></Button>
            <Button asChild variant="secondary"><Link href="/workspace/documentation"><Code2 size={17} /> Read the docs</Link></Button></div>
          {demo && <div className="hero-note"><span /> Self-contained demo workspace</div>}
        </motion.div>
        <motion.div initial={reduce ? false : { opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .45, delay: .1 }}><ConsolePreview /></motion.div>
      </div></section>
      <div className="stack-strip"><div className="site-width"><span>BUILT WITH</span>
        <div><strong><Code2 size={18} /> Next.js</strong><strong><Terminal size={18} /> FastAPI</strong><strong><Database size={18} /> Neon PostgreSQL</strong><strong><Box size={18} /> Kubernetes</strong><strong><Activity size={18} /> Prometheus</strong></div>
      </div></div>
      <section id="platform" className="site-width landing-section"><div className="section-caption">PLATFORM</div>
        <h2>A workspace for the whole release.</h2><p>Manage the software you ship and the systems that run it.</p>
        <div className="feature-grid">{features.map(({ icon: Icon, title, detail }) => <article key={title}><span><Icon size={20} /></span><h3>{title}</h3><p>{detail}</p></article>)}</div>
      </section>
      <section id="architecture" className="site-width landing-section architecture-section">
        <div><div className="section-caption">ARCHITECTURE</div><h2>Built around clear service boundaries.</h2><p>The dashboard talks to FastAPI for identity and workspace operations, with Neon PostgreSQL storing platform data.</p>
          <Button asChild variant="secondary"><Link href="/workspace/documentation">Explore documentation <ArrowUpRight size={15} /></Link></Button></div>
        <div className="architecture-nodes"><span><Layers3 size={19} /> Next.js dashboard</span><ArrowRight size={17} /><span><Cloud size={19} /> FastAPI</span><ArrowRight size={17} /><span><Database size={19} /> PostgreSQL</span></div>
      </section>
    </main>
    <footer className="marketing-footer"><div className="site-width"><Brand /><span>Built by Jebickson</span><Link href="/auth/register">Create an account <ArrowUpRight size={13} /></Link></div></footer>
  </div>;
}
