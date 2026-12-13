"use client";

import Link from "next/link";
import { Activity, ArrowRight, Box, CalendarDays, Check, CircleAlert, Cloud, GitBranch, Plus, Rocket, Server } from "lucide-react";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useState } from "react";
import type { DataRow, Deployment, Overview } from "@/lib/types";
import { useResource, useWorkspace } from "@/lib/workspace-context";
import { Badge, Button, Empty, Failure, Skeleton, Table } from "./ui";

export const titles: Record<string, string> = { success: "Successful", failed: "Failed", building: "Building" };
export const capital = (value: string) => value ? value[0].toUpperCase() + value.slice(1) : value;
export const timestamp = (value: string) => new Date(value.endsWith("Z") || /[+-]\d\d:\d\d$/.test(value) ? value : value + "Z").toLocaleString(undefined,
  { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });

export function PageTitle({ title, description, children }: { title: string; description: string; children?: React.ReactNode }) {
  return <div className="page-title"><div><h1>{title}</h1><p>{description}</p></div>{children && <div className="page-actions">{children}</div>}</div>;
}

export function MetricChart({ rows, keys, unit = "" }: { rows: DataRow[]; keys: { name: string; color: string; label: string }[]; unit?: string }) {
  if (!rows.length) return <Empty title="No metrics yet" description="Connect a metrics source to see usage here." />;
  return <div className="chart" aria-label={keys.map(key => key.label).join(" and ") + " chart"}>
    <ResponsiveContainer width="100%" height="100%" minWidth={0} minHeight={0}>
      <AreaChart data={rows.map(row => ({ name: row.name, ...row.data }))} margin={{ top: 8, right: 10, bottom: 0, left: -19 }}>
        <defs>{keys.map(key => <linearGradient key={key.name} id={"fill-" + key.name} x1="0" y1="0" x2="0" y2="1">
          <stop offset="5%" stopColor={key.color} stopOpacity={.2} /><stop offset="100%" stopColor={key.color} stopOpacity={.01} />
        </linearGradient>)}</defs>
        <CartesianGrid stroke="var(--border)" vertical={false} strokeDasharray="4 4" />
        <XAxis dataKey="name" tick={{ fill: "var(--muted)", fontSize: 11 }} axisLine={false} tickLine={false} minTickGap={38} />
        <YAxis tick={{ fill: "var(--muted)", fontSize: 11 }} axisLine={false} tickLine={false} tickFormatter={value => value + unit} width={63} />
        <Tooltip contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)", borderRadius: 8, color: "var(--text)" }} />
        {keys.map(key => <Area key={key.name} type="monotone" dataKey={key.name} name={key.label} stroke={key.color}
          fill={"url(#fill-" + key.name + ")"} strokeWidth={2} isAnimationActive={false} />)}
      </AreaChart>
    </ResponsiveContainer>
  </div>;
}

export function DeploymentTable({ data, compact = false, actions }: {
  data: Deployment[]; compact?: boolean; actions?: (item: Deployment) => React.ReactNode;
}) {
  if (!data.length) return <Empty title="No deployments yet" description="Create a deployment from one of your projects." />;
  return <Table headings={["Project", "Environment", "Status", ...(compact ? ["Deployed"] : ["Source", "Revision", "Duration", "Deployed"]), ...(actions ? ["Actions"] : [])]}>
    {data.map(item => <tr key={item.id}><td><div className="entity"><span className="entity-icon"><Box size={16} /></span>
      <div><Link href={"/workspace/projects?project=" + item.project_id}>{item.name}</Link>{compact && <small><GitBranch size={12} /> {item.revision} · {item.source === "demo" ? "Simulation" : "Render"}</small>}</div></div></td>
      <td><Badge>{capital(item.environment)}</Badge></td><td><Badge tone={item.status}>{titles[item.status] || capital(item.status)}</Badge></td>
      {!compact && <><td>{item.url ? <a href={item.url} target="_blank" rel="noreferrer">Render ↗</a> : item.source === "demo" ? "Simulation" : "Render"}</td><td><code>{item.revision}</code></td><td>{item.duration_seconds ? item.duration_seconds + "s" : "—"}</td></>}
      <td className="subtle">{timestamp(item.created_at)}</td>{actions && <td>{actions(item)}</td>}</tr>)}
  </Table>;
}

export function OverviewPage() {
  const { base, profile, write } = useWorkspace();
  const { data, error, refresh } = useResource<Overview>(base + "/overview", 20000);
  const [range, setRange] = useState("24");
  if (error) return <Failure text={error} retry={refresh} />;
  if (!data) return <Skeleton />;
  const tiles = [
    { label: "Total projects", value: data.projects, icon: Box, color: "blue", description: "In this workspace" },
    { label: "Active deployments", value: data.status.building || 0, icon: Rocket, color: "violet", description: "Currently building" },
    { label: "Successful deployments", value: data.status.success || 0, icon: Check, color: "green", description: "Across all environments" },
    { label: "Failed deployments", value: data.status.failed || 0, icon: CircleAlert, color: "red", description: "Across all environments" },
  ];
  const keys = [{ name: "cpu", label: "CPU", color: "#5c8dff" }, { name: "memory", label: "Memory", color: "#42c5b1" }];
  return <>
    <PageTitle title="Overview" description={"Welcome back, " + profile.display_name + ". Here’s what’s happening in your workspace."}>
      {profile.demo && <Badge tone="demo">Demo workspace</Badge>}
      {write && <Button asChild><Link href="/workspace/projects?new=1"><Plus size={16} /> New project</Link></Button>}
    </PageTitle>
    {profile.demo && <div className="demo-banner"><span><Cloud size={17} /></span><div><strong>Demo environment</strong><p>Deployments, metrics, and infrastructure shown here are simulated.</p></div>
      <Link href="/workspace/documentation#demo">Learn more <ArrowRight size={14} /></Link></div>}
    <div className="metric-grid">
      {tiles.map(({ label, value, icon: Icon, color, description }) => <article className="panel metric-card" key={label}>
        <div className="metric-top"><span>{label}</span><span className={"metric-icon tone-" + color}><Icon size={17} /></span></div>
        <strong>{value}</strong><p>{description}</p></article>)}
    </div>
    <div className="dashboard-grid">
      <section className="panel"><header className="panel-heading"><div><h2>Resource utilization</h2><p>CPU and memory usage {profile.demo ? "· Simulated" : ""}</p></div>
        <label className="range-select"><CalendarDays size={14} /><select aria-label="Metric samples" value={range} onChange={event => setRange(event.target.value)}><option value="24">24 samples</option><option value="12">12 samples</option><option value="6">6 samples</option></select></label>
      </header><div className="panel-chart"><div className="chart-legend">{keys.map(key => <span key={key.name}><i style={{ background: key.color }} />{key.label}</span>)}</div>
        <MetricChart rows={data.metrics.slice(-Number(range))} keys={keys} unit="%" /></div></section>
      <section className="panel"><header className="panel-heading"><div><h2>Deployment frequency</h2><p>Deployments over the last 7 days</p></div><Activity size={17} className="subtle" /></header>
        <div className="panel-chart frequency-chart"><div className="chart" aria-label="Deployment frequency bar chart">
          <ResponsiveContainer width="100%" height="100%" minWidth={0} minHeight={0}>
            <BarChart data={data.frequency} margin={{ top: 12, right: 0, bottom: 6, left: -25 }}>
              <CartesianGrid stroke="var(--border)" vertical={false} strokeDasharray="4 4" />
              <XAxis dataKey="name" tick={{ fill: "var(--muted)", fontSize: 11 }} axisLine={false} tickLine={false} />
              <YAxis allowDecimals={false} tick={{ fill: "var(--muted)", fontSize: 11 }} axisLine={false} tickLine={false} />
              <Tooltip cursor={{ fill: "var(--raised)" }} contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)", borderRadius: 8 }} />
              <Bar dataKey="count" name="Deployments" fill="#5685f7" radius={[4, 4, 0, 0]} maxBarSize={30} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </div></div></section>
    </div>
    <div className="dashboard-grid dashboard-bottom">
      <section className="panel"><header className="panel-heading"><div><h2>Recent deployments</h2><p>Latest releases across your projects</p></div><Link className="text-link" href="/workspace/deployments">View all <ArrowRight size={14} /></Link></header>
        <DeploymentTable data={data.recent.slice(0, 4)} compact /></section>
      <section className="panel"><header className="panel-heading"><div><h2>Infrastructure status</h2><p>{profile.demo ? "Simulated service health" : "Workspace infrastructure"}</p></div><Server size={17} className="subtle" /></header>
        {profile.demo ? <ul className="health-list">{["Application services", "PostgreSQL", "Kubernetes cluster", "CI/CD runners"].map(name =>
          <li key={name}><span>{name}</span><Badge tone="healthy">Operational</Badge></li>)}</ul> : <Empty title="Infrastructure status unavailable" description="Connect a monitoring integration to view service telemetry." />}
        <div className="panel-foot"><Link className="text-link" href="/workspace/monitoring">Open monitoring <ArrowRight size={14} /></Link></div>
      </section>
    </div>
    {data.activity.length > 0 && <section className="panel activity-strip"><header className="panel-heading"><h2>Recent activity</h2></header>
      <ul className="health-list">{data.activity.map(item => <li key={item.id}><span>{item.action}</span><time>{timestamp(item.created_at)}</time></li>)}</ul></section>}
  </>;
}
