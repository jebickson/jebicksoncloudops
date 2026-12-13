"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Activity, CheckCircle2, Download, RefreshCw, Search, Terminal } from "lucide-react";
import { useState } from "react";
import { api, message } from "@/lib/api";
import type { DataRow, Integration } from "@/lib/types";
import { download, useResource, useWorkspace } from "@/lib/workspace-context";
import { Badge, Button, Empty, Failure, Modal, Skeleton, Table } from "./ui";
import { capital, MetricChart, PageTitle, timestamp } from "./overview";
import { AssistantPage, CostPage, DatabasesPage, NotificationsPage, SecurityPage, SettingsPage, TeamsPage, VariablesPage } from "./management";

const panels: Record<string, () => React.JSX.Element> = {
  containers: Containers, kubernetes: Kubernetes, pipelines: Pipelines, monitoring: Monitoring, logs: Logs,
  environment: VariablesPage, databases: DatabasesPage, assistant: AssistantPage, costs: CostPage,
  security: SecurityPage, teams: TeamsPage, notifications: NotificationsPage, settings: SettingsPage,
};

export function OperationsPage({ section }: { section: string }) {
  const Panel = panels[section];
  return Panel ? <Panel /> : <Empty title="Page unavailable" />;
}

function Containers() {
  const { base, admin, profile, toast } = useWorkspace();
  const list = useResource<DataRow[]>(base + "/data/containers");
  const integration = useResource<Integration>(base + "/integrations");
  const [generator, setGenerator] = useState(false);
  const [runtime, setRuntime] = useState("node");
  const [format, setFormat] = useState("Dockerfile");
  const [busy, setBusy] = useState("");
  const [logItem, setLogItem] = useState<DataRow>();
  const agentLogs = useResource<{ log: string }>(logItem ? base + "/containers/" + logItem.id + "/logs" : null, 10000);
  const dockerfile = runtime === "node" ? [
    "FROM node:22-bookworm-slim AS build", "WORKDIR /app", "COPY package*.json ./", "RUN npm ci",
    "COPY . .", "RUN npm run build && npm prune --omit=dev", "", "FROM node:22-bookworm-slim",
    "WORKDIR /app", "ENV NODE_ENV=production", "COPY --from=build --chown=node:node /app /app",
    "USER node", "EXPOSE 3000", 'CMD ["npm", "start"]',
  ].join("\n") : [
    "FROM python:3.12-slim", "WORKDIR /app", "COPY requirements.txt .",
    "RUN pip install --no-cache-dir -r requirements.txt && useradd --system --uid 10001 app",
    "COPY --chown=app:app . .", "USER app", "EXPOSE 8000",
    'CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]',
  ].join("\n");
  const port = runtime === "node" ? 3000 : 8000;
  const contents = format === "Dockerfile" ? dockerfile : "services:\n  app:\n    build: .\n    ports:\n      - \"127.0.0.1:" + port + ":" + port + "\"\n    restart: unless-stopped";

  async function act(row: DataRow, action: string) {
    setBusy(row.id);
    try {
      await api(base + "/containers/" + row.id + "/" + action, "POST");
      list.refresh(); toast("Container " + (action === "start" ? "started." : "stopped."));
    } catch (issue) { toast(message(issue)); }
    finally { setBusy(""); }
  }

  return <><PageTitle title="Containers" description="Inspect runtime status and generate portable container configuration.">
    <Button variant="secondary" onClick={() => setGenerator(true)}><Terminal size={16} /> Generate configuration</Button></PageTitle>
    <section className="panel"><header className="panel-heading"><div><h2>Container inventory</h2><p>Runtime and resource usage</p></div>{profile.demo && <Badge>Simulation</Badge>}</header>
      {list.error ? <Failure text={list.error} retry={list.refresh} /> : !list.data ? <Skeleton /> : !list.data.length ?
        <Empty title="No containers registered" description="Container control requires a configured, allowlisted local agent." /> :
        <Table headings={["Container", "Image", "Status", "CPU", "Memory", "Actions"]}>{list.data.map(row => <tr key={row.id}>
          <td>{row.name}</td><td><code>{row.data.image}</code></td><td><Badge>{row.data.status}</Badge></td><td>{row.data.cpu}</td><td>{row.data.memory}</td>
          <td><div className="row-actions">{profile.demo ? <Button asChild variant="ghost"><Link href={"/workspace/logs?q=" + encodeURIComponent(row.name)}>Logs</Link></Button> :
            admin && integration.data?.agent && <Button variant="ghost" onClick={() => setLogItem(row)}>Logs</Button>}
            {admin && (profile.demo || integration.data?.agent) && <Button variant="ghost" disabled={busy === row.id}
              onClick={() => act(row, row.data.status === "Running" ? "stop" : "start")}>{row.data.status === "Running" ? "Stop" : "Start"}</Button>}</div></td>
        </tr>)}</Table>}
    </section>
    {logItem && <Modal title={logItem.name + " logs"} close={() => setLogItem(undefined)}>
      {agentLogs.error ? <Failure text={agentLogs.error} retry={agentLogs.refresh} /> : !agentLogs.data ? <Skeleton /> :
        <pre className="code-block">{agentLogs.data.log || "No log entries available."}</pre>}
    </Modal>}
    {generator && <Modal title="Generate container configuration" close={() => setGenerator(false)}>
      <div className="form-stack"><div className="form-columns"><label>Runtime<select value={runtime} onChange={event => setRuntime(event.target.value)}>
        <option value="node">Node.js</option><option value="python">FastAPI</option></select></label><label>Format<select value={format} onChange={event => setFormat(event.target.value)}>
        <option>Dockerfile</option><option>Docker Compose</option></select></label></div>
        <pre className="code-block">{contents}</pre><div className="modal-actions"><Button onClick={() => download(format === "Dockerfile" ? "Dockerfile" : "compose.yaml", contents)}><Download size={16} /> Download</Button></div>
      </div>
    </Modal>}
  </>;
}

function Kubernetes() {
  const { base, profile } = useWorkspace();
  const list = useResource<DataRow[]>(base + "/data/clusters");
  const [kind, setKind] = useState("");
  const [selected, setSelected] = useState<DataRow>();
  const filtered = list.data?.filter(row => !kind || row.data.kind === kind);
  const yaml = selected ? [
    "apiVersion: " + (selected.data.kind === "Deployment" ? "apps/v1" : "v1"),
    "kind: " + selected.data.kind, "metadata:", "  name: " + selected.name,
    ...(selected.data.namespace !== "—" && selected.data.kind !== "Namespace" ? ["  namespace: " + selected.data.namespace] : []),
    "status:", "  phase: " + selected.data.status,
  ].join("\n") : "";
  return <><PageTitle title="Kubernetes" description="Inspect clusters, workloads, and replica health."><Badge>Read only</Badge>{profile.demo && <Badge>Simulation</Badge>}</PageTitle>
    <section className="panel"><div className="toolbar"><select aria-label="Resource kind" value={kind} onChange={event => setKind(event.target.value)}>
      <option value="">All resource kinds</option>{["Cluster", "Namespace", "Pod", "Deployment", "Service"].map(item => <option key={item}>{item}</option>)}</select></div>
      {list.error ? <Failure text={list.error} retry={list.refresh} /> : !filtered ? <Skeleton /> : !filtered.length ?
        <Empty title="No resources found" description="No cluster inventory is available for this workspace." /> :
        <Table headings={["Name", "Kind", "Namespace", "Status", "Replicas", "CPU / Memory", "Manifest"]}>{filtered.map(row =>
          <tr key={row.id}><td>{row.name}</td><td>{row.data.kind}</td><td>{row.data.namespace}</td><td><Badge>{row.data.status}</Badge></td>
            <td>{row.data.replicas}</td><td>{row.data.cpu ? row.data.cpu + " / " + row.data.memory : "—"}</td>
            <td>{row.data.kind !== "Cluster" && <Button variant="ghost" onClick={() => setSelected(row)}>View YAML</Button>}</td></tr>)}</Table>}
    </section>
    {selected && <Modal title={selected.name + " · observed YAML"} close={() => setSelected(undefined)}><pre className="code-block">{yaml}</pre>
      <div className="modal-actions"><Button variant="secondary" onClick={() => download(selected.name + ".yaml", yaml)}><Download size={16} /> Download</Button></div></Modal>}
  </>;
}

function Pipelines() {
  const { base, profile } = useWorkspace();
  const list = useResource<DataRow[]>(base + "/data/pipeline_runs");
  const [expanded, setExpanded] = useState("");
  return <><PageTitle title="Pipelines" description="Review build, test, scanning, and deployment stages.">{profile.demo && <Badge>Simulation</Badge>}</PageTitle>
    {list.error ? <Failure text={list.error} retry={list.refresh} /> : !list.data ? <Skeleton /> : !list.data.length ?
      <section className="panel"><Empty title="No pipeline history" description="View live GitHub Actions runs from a connected project." /></section> :
      <div className="panel-list">{list.data.map(row => <section className="panel" key={row.id}>
        <header className="panel-heading"><div><h2>{row.name}</h2><p>{row.data.branch} · {row.data.revision}</p></div><Badge>{capital(String(row.data.status))}</Badge></header>
        <div className="pipeline-stages">{(row.data.stages as string[]).map((stage, index) => {
          const status = row.data.status === "success" || index === 0 && row.data.status === "failed" ? "Success" :
            row.data.status === "failed" && index === 1 ? "Failed" : row.data.status === "building" && index === 0 ? "Building" : "Pending";
          return <div key={stage}><CheckCircle2 size={16} /><strong>{stage}</strong><Badge>{status}</Badge></div>;
        })}</div>
        <div className="panel-foot"><Button variant="ghost" onClick={() => setExpanded(expanded === row.id ? "" : row.id)}>{expanded === row.id ? "Hide run details" : "View run details"}</Button>
          {expanded === row.id && <p className="subtle">Recorded {timestamp(row.created_at)} · simulated revision {row.data.revision}</p>}</div>
      </section>)}</div>}
  </>;
}

function Monitoring() {
  const { base } = useWorkspace();
  const list = useResource<{ source: string; series: DataRow[] }>(base + "/monitoring", 15000);
  const [range, setRange] = useState("24");
  const simulated = list.data?.source === "simulation";
  const entries = [
    ["cpu", "CPU usage", "%"], ["memory", "Memory usage", "%"], ["network", "Network traffic", " MB/s"], ["disk", "Disk usage", "%"],
    ["requests", simulated ? "Request count" : "Requests per second", ""], ["error", "Error rate", "%"], ["latency", "Response time", " ms"], ["uptime", "Uptime", "%"],
  ];
  const series = list.data?.series || [];
  const latest = series.at(-1);
  const present = entries.filter(([key]) => latest?.data[key] !== undefined);
  return <><PageTitle title="Monitoring" description="Review resource utilization, traffic, and application health."><Button variant="secondary" onClick={list.refresh}><RefreshCw size={15} /> Refresh</Button></PageTitle>
    {list.error ? <Failure text={list.error} retry={list.refresh} /> : !list.data ? <Skeleton /> : !series.length ?
      <section className="panel"><Empty title="No telemetry available" description="Configure Prometheus for platform request, error, latency, and uptime telemetry." /></section> :
      <><div className="toolbar telemetry-tools"><Badge>{capital(list.data.source)}</Badge>
        {series.length > 1 && <select aria-label="Monitoring samples" value={range} onChange={event => setRange(event.target.value)}><option value="24">24 samples</option><option value="12">12 samples</option><option value="6">6 samples</option></select>}</div>
        <div className="metric-grid">{present.map(([key, label, unit]) => <div key={key} className="panel metric-card">
          <div className="metric-top">{label}<span className="metric-icon tone-blue"><Activity size={16} /></span></div><strong>{latest?.data[key]}{unit}</strong>
          <p>{simulated ? "Simulated sample" : "Current platform sample"}</p></div>)}</div>
        {series.length > 1 && <div className="two-columns">{present.map(([key, label, unit], index) => <section className="panel" key={key}>
          <header className="panel-heading"><h2>{label}</h2></header><div className="panel-chart"><MetricChart rows={series.slice(-Number(range))} keys={[{ name: key, label, color: index % 2 ? "#42c5b1" : "#5c8dff" }]} unit={unit} /></div>
        </section>)}</div>}</>}
  </>;
}

type Log = { id: string; created_at: string; message: string; source: string; severity: string };

function Logs() {
  const { base, profile } = useWorkspace();
  const params = useSearchParams();
  const [query, setQuery] = useState(params.get("q") || "");
  const [search, setSearch] = useState("");
  const [severity, setSeverity] = useState("");
  const [live, setLive] = useState(true);
  const selected = params.get("deployment");
  const list = useResource<Log[]>(base + "/logs?" + new URLSearchParams({ ...(search ? { q: search } : {}),
    ...(severity ? { severity } : {}), ...(selected ? { deployment: selected } : {}) }), live ? 5000 : 0);
  const visible = list.data?.filter(log => !query || (log.source + " " + log.message).toLowerCase().includes(query.toLowerCase()));
  return <><PageTitle title="Logs" description={selected ? "Deployment log entries and status events." : "Search workspace logs and deployment events."}>
    {selected && <Button asChild variant="secondary"><Link href="/workspace/logs">All logs</Link></Button>}
    <Button variant="secondary" disabled={!visible?.length} onClick={() => download("workspace-logs.txt",
      (visible || []).map(log => [log.created_at, log.severity.toUpperCase(), log.source, log.message].join(" ")).join("\n"))}><Download size={16} /> Download</Button>
  </PageTitle>
    <section className="panel"><div className="toolbar">
      <form className="inline" onSubmit={event => { event.preventDefault(); setSearch(query.trim()); }}>
        <label className="search-field"><Search size={16} /><input aria-label="Search logs" value={query} onChange={event => { setQuery(event.target.value); setSearch(""); }} placeholder="Search logs…" maxLength={100} /></label>
        <Button variant="secondary" type="submit">Search</Button>
      </form>
      <select aria-label="Log severity" value={severity} onChange={event => setSeverity(event.target.value)}><option value="">All severities</option>
        {["info", "warning", "error"].map(level => <option key={level} value={level}>{capital(level)}</option>)}</select>
      <label className="check-label"><input type="checkbox" checked={live} onChange={event => setLive(event.target.checked)} /> Live polling</label>
      {profile.demo && <Badge>Simulation</Badge>}
    </div>
      {list.error ? <Failure text={list.error} retry={list.refresh} /> : !visible ? <Skeleton /> : !visible.length ?
        <Empty title="No matching log entries" description="Try a different search or severity filter." /> :
        <Table headings={["Timestamp", "Severity", "Source", "Message"]}>{visible.map(row => <tr key={row.id}>
          <td className="subtle nowrap">{timestamp(row.created_at)}</td><td><Badge>{capital(row.severity)}</Badge></td><td>{row.source}</td><td className="log-message">{row.message}</td>
        </tr>)}</Table>}</section>
  </>;
}
