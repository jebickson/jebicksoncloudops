"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Box, ExternalLink, GitBranch, Github, Pencil, Plus, Rocket, Search, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { api, message } from "@/lib/api";
import type { Deployment, Integration, Project } from "@/lib/types";
import { useResource, useWorkspace } from "@/lib/workspace-context";
import { Badge, Button, Empty, Failure, Modal, Skeleton, Table } from "./ui";
import { capital, DeploymentTable, PageTitle, timestamp } from "./overview";

type Repository = { full_name: string; name: string; html_url: string; default_branch: string; description: string | null };
type RepositoryDetails = { branches: string[]; commits: { sha: string; message: string }[];
  runs: { name: string; status: string; conclusion: string | null; html_url: string }[] };

export function EnvironmentSelect({ value = "production", name = "environment" }: { value?: string; name?: string }) {
  return <select name={name} defaultValue={value}><option value="production">Production</option><option value="staging">Staging</option></select>;
}

export function ProjectPage() {
  const { base, write, admin, toast } = useWorkspace();
  const params = useSearchParams();
  const router = useRouter();
  const selected = params.get("project");
  const list = useResource<Project[]>(base + "/projects");
  const detail = useResource<Project>(selected ? base + "/projects/" + selected : null);
  const integrations = useResource<Integration>(base + "/integrations");
  const [edit, setEdit] = useState<Project>();
  const [editing, setEditing] = useState(false);
  const [importing, setImporting] = useState(false);
  const [repo, setRepo] = useState<Repository>();
  const [query, setQuery] = useState("");
  const [environment, setEnvironment] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [deleteItem, setDeleteItem] = useState<Project>();
  const [inspectRepo, setInspectRepo] = useState("");
  const repoList = useResource<Repository[]>(importing ? base + "/github/repositories" : null);
  const repoDetails = useResource<RepositoryDetails>(inspectRepo ? base + "/projects/" + inspectRepo + "/github" : null);
  const modalOpen = editing || params.get("new") === "1";

  function close() {
    setEditing(false); setEdit(undefined); setRepo(undefined); setError("");
    if (params.has("new")) router.replace("/workspace/projects" + (selected ? "?project=" + selected : ""));
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(""); setBusy(true);
    try {
      const payload = Object.fromEntries(new FormData(event.currentTarget));
      const project = await api<Project>(base + "/projects" + (edit ? "/" + edit.id : ""), edit ? "PUT" : "POST", payload);
      list.refresh(); detail.refresh(); close();
      router.replace("/workspace/projects?project=" + project.id);
      toast(edit ? "Project updated." : "Project created.");
    } catch (issue) { setError(message(issue)); }
    finally { setBusy(false); }
  }

  async function remove() {
    if (!deleteItem) return;
    setError(""); setBusy(true);
    try {
      await api(base + "/projects/" + deleteItem.id, "DELETE");
      setDeleteItem(undefined); list.refresh(); router.replace("/workspace/projects"); toast("Project deleted.");
    } catch (issue) { setError(message(issue)); }
    finally { setBusy(false); }
  }

  async function dispatch() {
    try {
      await api(base + "/projects/" + inspectRepo + "/github/dispatch", "POST");
      toast("GitHub workflow requested.");
    } catch (issue) { toast(message(issue)); }
  }

  const projects = list.data?.filter(project =>
    [project.name, project.description, project.framework].some(value => value.toLowerCase().includes(query.trim().toLowerCase()))
    && (!environment || project.environment === environment));
  const item = detail.data;
  return <>
    <PageTitle title="Projects" description="Manage repositories, build settings, and project environments.">
      {write && integrations.data?.github && <Button variant="secondary" onClick={() => setImporting(true)}><Github size={16} /> Import from GitHub</Button>}
      {write && <Button onClick={() => { setError(""); setEditing(true); }}><Plus size={16} /> New project</Button>}
    </PageTitle>
    {selected && <section className="panel detail-panel">
      {detail.error ? <Failure text={detail.error} retry={detail.refresh} /> : item ? <>
        <header className="panel-heading"><div><h2>{item.name}</h2><p>{item.description || "Project details"}</p></div><Link className="text-link" href="/workspace/projects">Close details</Link></header>
        <div className="detail-content"><div className="detail-fields"><span>Framework<strong>{item.framework}</strong></span><span>Branch<strong>{item.branch}</strong></span>
          <span>Environment<strong>{capital(item.environment)}</strong></span><span>Repository<strong>{item.repository_url ? <a href={item.repository_url} target="_blank" rel="noreferrer">View on GitHub <ExternalLink size={13} /></a> : "None"}</strong></span>
          <span>Build command<strong><code>{item.build_command || "Provider default"}</code></strong></span><span>Start command<strong><code>{item.start_command || "Provider default"}</code></strong></span></div>
          <div className="row-actions">
            {write && <Button asChild><Link href={"/workspace/deployments?project=" + item.id}><Rocket size={16} /> Deploy</Link></Button>}
            {write && <Button variant="secondary" onClick={() => { setEdit(item); setEditing(true); }}><Pencil size={15} /> Edit project</Button>}
            {item.repository_url && integrations.data?.github && <Button variant="secondary" onClick={() => setInspectRepo(item.id)}><Github size={16} /> Repository activity</Button>}
          </div>
          {!!item.activity?.length && <div className="project-activity"><h3>Project activity</h3><ul className="health-list">{item.activity.map(event =>
            <li key={event.id}><span>{event.action}</span><time>{timestamp(event.created_at)}</time></li>)}</ul></div>}
        </div>
      </> : <Skeleton />}
    </section>}
    <section className="panel">
      <div className="toolbar"><label className="search-field"><Search size={16} /><input value={query} onChange={event => setQuery(event.target.value)} placeholder="Search projects…" aria-label="Search projects" /></label>
        <select aria-label="Filter by environment" value={environment} onChange={event => setEnvironment(event.target.value)}><option value="">All environments</option><option value="production">Production</option><option value="staging">Staging</option></select></div>
      {list.error ? <Failure text={list.error} retry={list.refresh} /> : !projects ? <Skeleton /> : projects.length ?
        <Table headings={["Project", "Framework", "Branch", "Environment", "Actions"]}>{projects.map(project => <tr key={project.id}>
          <td><div className="entity"><span className="entity-icon"><Box size={17} /></span><div><Link href={"/workspace/projects?project=" + project.id}>{project.name}</Link><small>{project.description}</small></div></div></td>
          <td>{project.framework}</td><td><span className="inline"><GitBranch size={14} /> <code>{project.branch}</code></span></td>
          <td><Badge>{capital(project.environment)}</Badge></td><td><div className="row-actions">
            <Button asChild variant="ghost" aria-label={"Open " + project.name}><Link href={"/workspace/projects?project=" + project.id}><ExternalLink size={15} /></Link></Button>
            {write && <Button variant="ghost" aria-label={"Edit " + project.name} onClick={() => { setEdit(project); setEditing(true); }}><Pencil size={15} /></Button>}
            {admin && <Button variant="ghost" aria-label={"Delete " + project.name} onClick={() => { setError(""); setDeleteItem(project); }}><Trash2 size={15} /></Button>}
          </div></td>
        </tr>)}</Table> : <Empty title={query || environment ? "No matching projects" : "No projects yet"} description="Projects connected to this workspace appear here." />}
    </section>
    {modalOpen && write && <Modal title={edit ? "Edit project" : "Create project"} close={close}>
      {error && <Failure text={error} />}
      <form className="form-stack" onSubmit={save}>
        <label>Project name<input autoFocus name="name" required minLength={2} maxLength={100} defaultValue={edit?.name || repo?.name} /></label>
        <label>Description<textarea name="description" rows={2} maxLength={1000} defaultValue={edit?.description || repo?.description || ""} /></label>
        <label>GitHub repository URL<input name="repository_url" type="url" placeholder="https://github.com/owner/repository" maxLength={250} defaultValue={edit?.repository_url || repo?.html_url} /></label>
        <div className="form-columns"><label>Framework<select name="framework" defaultValue={edit?.framework || "Next.js"}>{["Next.js", "FastAPI", "Node.js", "React", "Other"].map(name => <option key={name}>{name}</option>)}</select></label>
          <label>Environment<EnvironmentSelect value={edit?.environment} /></label></div>
        <label>Branch{repoDetails.data && edit && inspectRepo === edit.id ?
          <select name="branch" defaultValue={edit.branch}>{[...new Set([edit.branch, ...repoDetails.data.branches])].map(branch => <option key={branch}>{branch}</option>)}</select> :
          <input name="branch" required defaultValue={edit?.branch || repo?.default_branch || "main"} maxLength={100} />}</label>
        <div className="form-columns"><label>Build command<input name="build_command" maxLength={250} defaultValue={edit?.build_command} placeholder="npm run build" /></label>
          <label>Start command<input name="start_command" maxLength={250} defaultValue={edit?.start_command} placeholder="npm start" /></label></div>
        <div className="modal-actions"><Button type="button" variant="secondary" onClick={close}>Cancel</Button><Button type="submit" disabled={busy}>{edit ? "Save project" : "Create project"}</Button></div>
      </form>
    </Modal>}
    {deleteItem && <Modal title="Delete project" close={() => setDeleteItem(undefined)}><p className="modal-description">Delete {deleteItem.name} and its deployment records and environment variables?</p>
      {error && <Failure text={error} />}<div className="modal-actions"><Button variant="secondary" onClick={() => setDeleteItem(undefined)}>Cancel</Button><Button variant="danger" disabled={busy} onClick={remove}>Delete project</Button></div>
    </Modal>}
    {importing && <Modal title="Import GitHub repository" close={() => setImporting(false)}>
      {repoList.error ? <Failure text={repoList.error} retry={repoList.refresh} /> : !repoList.data ? <Skeleton /> : repoList.data.length ?
        <div className="palette-results">{repoList.data.map(repository => <button key={repository.full_name}
          onClick={() => { setRepo(repository); setImporting(false); setEditing(true); }}><Github size={16} /> {repository.full_name}</button>)}</div> : <Empty title="No authorized repositories" />}
    </Modal>}
    {inspectRepo && !editing && <Modal title="GitHub repository activity" close={() => setInspectRepo("")}>
      {repoDetails.error ? <Failure text={repoDetails.error} retry={repoDetails.refresh} /> : !repoDetails.data ? <Skeleton /> : <>
        <div className="detail-content"><h3>Branches</h3><p>{repoDetails.data.branches.join(", ")}</p><h3>Recent commits</h3>
          <ul className="health-list">{repoDetails.data.commits.map(commit => <li key={commit.sha}><code>{commit.sha.slice(0, 7)}</code><span>{commit.message}</span></li>)}</ul>
          <h3>Workflow runs</h3><ul className="health-list">{repoDetails.data.runs.map(run => <li key={run.html_url}><span>{run.name}</span><Badge>{run.conclusion || run.status}</Badge></li>)}</ul></div>
        <div className="modal-actions">{write && item && <Button variant="secondary" onClick={() => { setEdit(item); setEditing(true); }}>Select branch</Button>}{admin && <Button onClick={dispatch}>Dispatch workflow</Button>}</div>
      </>}
    </Modal>}
  </>;
}

export function DeploymentPage() {
  const { base, write, admin, toast } = useWorkspace();
  const params = useSearchParams();
  const router = useRouter();
  const requested = params.get("project");
  const [created, setCreated] = useState(false);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [pending, setPending] = useState<{ item: Deployment; action: string }>();
  const list = useResource<Deployment[]>(base + "/deployments", 15000);
  const projects = useResource<Project[]>(base + "/projects");
  const integrations = useResource<Integration>(base + "/integrations");
  const showCreate = created || Boolean(requested);

  function close() { setCreated(false); setError(""); if (requested) router.replace("/workspace/deployments"); }

  async function deploy(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError("");
    const data = new FormData(event.currentTarget);
    try {
      const result = await api<Deployment>(base + "/projects/" + data.get("project") + "/deployments", "POST",
        { environment: data.get("environment"), use_provider: data.get("source") === "render" });
      list.refresh(); close(); toast(result.source === "demo" ? "Simulated deployment completed." : "Render deployment requested.");
    } catch (issue) { setError(message(issue)); }
    finally { setBusy(false); }
  }

  async function action(item: Deployment, action: string) {
    setBusy(true);
    try {
      await api(base + "/deployments/" + item.id + "/" + action, "POST");
      list.refresh(); setPending(undefined); toast(action === "refresh" ? "Provider status refreshed." : "Deployment action completed.");
    } catch (issue) { toast(message(issue)); }
    finally { setBusy(false); }
  }

  return <>
    <PageTitle title="Deployments" description="Track build status, release history, and environment activity.">
      {write && <Button onClick={() => setCreated(true)}><Plus size={16} /> New deployment</Button>}
    </PageTitle>
    <section className="panel"><div className="toolbar"><select aria-label="Deployment status" value={status} onChange={event => setStatus(event.target.value)}>
      <option value="">All statuses</option><option value="success">Successful</option><option value="building">Building</option><option value="failed">Failed</option></select></div>
      {list.error ? <Failure text={list.error} retry={list.refresh} /> : !list.data ? <Skeleton /> :
        <DeploymentTable data={list.data.filter(item => !status || item.status === status)} actions={item => <div className="row-actions">
          <Button asChild variant="ghost"><Link href={"/workspace/logs?deployment=" + item.id}>Logs</Link></Button>
          {write && (item.source === "demo" || admin) && <Button variant="ghost" disabled={busy} onClick={() => setPending({ item, action: "redeploy" })}>Redeploy</Button>}
          {write && (item.source === "demo" || admin) && item.status === "success" && <Button variant="ghost" disabled={busy} onClick={() => setPending({ item, action: "rollback" })}>Rollback</Button>}
          {admin && item.source === "render" && <Button variant="ghost" disabled={busy} onClick={() => action(item, "refresh")}>Refresh</Button>}
        </div>} />}
    </section>
    {showCreate && write && <Modal title="New deployment" close={close}>
      {error && <Failure text={error} />}
      {!projects.data ? projects.error ? <Failure text={projects.error} retry={projects.refresh} /> : <Skeleton /> : projects.data.length ?
        <form className="form-stack" onSubmit={deploy}>
          <label>Project<select name="project" defaultValue={requested || projects.data[0].id}>{projects.data.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label>
          <label>Environment<EnvironmentSelect value={projects.data.find(project => project.id === requested)?.environment} /></label>
          <label>Deployment source<select name="source"><option value="demo">Simulation</option>{admin && integrations.data?.render && <option value="render">Render (production)</option>}</select></label>
          <div className="modal-actions"><Button type="button" variant="secondary" onClick={close}>Cancel</Button><Button type="submit" disabled={busy}><Rocket size={16} /> Create deployment</Button></div>
        </form> : <Empty title="Create a project first"><Button asChild><Link href="/workspace/projects?new=1">New project</Link></Button></Empty>}
    </Modal>}
    {pending && <Modal title={capital(pending.action) + " deployment"} close={() => setPending(undefined)}>
      <p className="modal-description">{pending.item.name} · {capital(pending.item.environment)} · {pending.item.source === "demo" ? "Simulation" : "Render"}</p>
      <div className="modal-actions"><Button variant="secondary" onClick={() => setPending(undefined)}>Cancel</Button><Button disabled={busy} onClick={() => action(pending.item, pending.action)}>{capital(pending.action)}</Button></div>
    </Modal>}
  </>;
}
