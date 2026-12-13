"use client";

import Link from "next/link";
import { Bell, Check, Github, Plus, Sparkles } from "lucide-react";
import { useState, type FormEvent } from "react";
import { api, message } from "@/lib/api";
import type { Activity, DataRow, Integration, Notice, Profile, Project } from "@/lib/types";
import { useResource, useWorkspace } from "@/lib/workspace-context";
import { capital, PageTitle, timestamp } from "./overview";
import { EnvironmentSelect } from "./projects";
import { Badge, Button, Empty, Failure, Modal, Skeleton, Table } from "./ui";

function formData(event: FormEvent<HTMLFormElement>) {
  event.preventDefault();
  return Object.fromEntries(new FormData(event.currentTarget));
}

function useMutation() {
  const { toast } = useWorkspace();
  const [busy, setBusy] = useState(false);
  async function run(action: () => Promise<unknown>, success = "") {
    if (busy) return;
    setBusy(true);
    try { await action(); if (success) toast(success); }
    catch (issue) { toast(message(issue)); }
    finally { setBusy(false); }
  }
  return { run, busy };
}

type Variable = { id: string; project_id: string; name: string; environment: string };

export function VariablesPage() {
  const { base, admin } = useWorkspace();
  const list = useResource<Variable[]>(base + "/variables");
  const projects = useResource<Project[]>(base + "/projects");
  const [modal, setModal] = useState<"add" | Variable>();
  const [remove, setRemove] = useState<Variable>();
  const [filter, setFilter] = useState("");
  const { run, busy } = useMutation();
  const items = list.data?.filter(item => !filter || item.environment === filter);
  return <><PageTitle title="Environment Variables" description="Manage encrypted values separately for staging and production.">
    {admin && <Button onClick={() => setModal("add")}><Plus size={16} /> Add variable</Button>}</PageTitle>
    <section className="panel">
      <div className="toolbar"><select aria-label="Variable environment" value={filter} onChange={event => setFilter(event.target.value)}>
        <option value="">All environments</option><option value="production">Production</option><option value="staging">Staging</option></select></div>
      {list.error ? <Failure text={list.error} retry={list.refresh} /> : !items ? <Skeleton /> : !items.length ? <Empty title="No variables found" /> :
        <Table headings={["Name", "Project", "Environment", "Value", "Actions"]}>{items.map(item => <tr key={item.id}><td><code>{item.name}</code></td>
          <td>{projects.data?.find(project => project.id === item.project_id)?.name || "Project"}</td><td><Badge>{capital(item.environment)}</Badge></td>
          <td aria-label="Secret value masked">••••••••</td><td>{admin && <div className="row-actions"><Button variant="ghost" onClick={() => setModal(item)}>Update</Button>
            <Button variant="ghost" onClick={() => setRemove(item)}>Delete</Button></div>}</td></tr>)}</Table>}
    </section>
    {modal && <Modal title={modal === "add" ? "Add variable" : "Update variable"} close={() => setModal(undefined)}>
      {!projects.data ? projects.error ? <Failure text={projects.error} retry={projects.refresh} /> : <Skeleton /> : !projects.data.length ?
        <Empty title="Create a project first"><Button asChild><Link href="/workspace/projects?new=1">New project</Link></Button></Empty> :
        <form className="form-stack" onSubmit={event => {
          const { project, ...values } = formData(event);
          void run(async () => {
            await api(base + (modal === "add" ? "/variables/" + project : "/variable/" + modal.id), modal === "add" ? "POST" : "PUT", values);
            setModal(undefined); list.refresh();
          }, "Variable saved.");
        }}>
          {modal === "add" && <label>Project<select name="project">{projects.data.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label>}
          <label>Name<input name="name" required pattern="[A-Z_][A-Z0-9_]*" maxLength={100} defaultValue={modal === "add" ? "" : modal.name} /></label>
          <label>Environment<EnvironmentSelect value={modal === "add" ? undefined : modal.environment} /></label>
          <label>{modal === "add" ? "Secret value" : "Replacement value"}<input name="value" type="password" required autoComplete="new-password" maxLength={8192} /></label>
          <div className="modal-actions"><Button type="button" variant="secondary" onClick={() => setModal(undefined)}>Cancel</Button><Button type="submit" disabled={busy}>Save variable</Button></div>
        </form>}
    </Modal>}
    {remove && <Modal title="Delete variable" close={() => setRemove(undefined)}><p className="modal-description">Delete {remove.name} from {remove.environment}?</p><div className="modal-actions">
      <Button variant="secondary" onClick={() => setRemove(undefined)}>Cancel</Button><Button variant="danger" disabled={busy} onClick={() => run(async () => {
        await api(base + "/variable/" + remove.id, "DELETE"); setRemove(undefined); list.refresh();
      }, "Variable deleted.")}>Delete variable</Button></div></Modal>}
  </>;
}

type Database = { id: string; name: string; host: string; status: string };

export function DatabasesPage() {
  const { base, admin, profile } = useWorkspace();
  const list = useResource<Database[]>(base + "/databases");
  const [add, setAdd] = useState(false);
  const [remove, setRemove] = useState<Database>();
  const { run, busy } = useMutation();
  return <><PageTitle title="Databases" description="Register and test a connection to the deployment’s configured database.">
    {admin && <Button onClick={() => setAdd(true)}><Plus size={16} /> Register database</Button>}</PageTitle>
    <section className="panel">{list.error ? <Failure text={list.error} retry={list.refresh} /> : !list.data ? <Skeleton /> : !list.data.length ?
      <Empty title="No database connections registered" description={profile.demo ? "Register the local demo store to test its health." : "Register the platform’s configured PostgreSQL connection."} /> :
      <Table headings={["Database", "Connection target", "Health", "Actions"]}>{list.data.map(row => <tr key={row.id}>
        <td>{row.name}</td><td>{row.host}</td><td><Badge>{row.status}</Badge></td><td>{admin && <div className="row-actions">
          <Button variant="secondary" disabled={busy} onClick={() => run(async () => { await api(base + "/databases/" + row.id + "/test", "POST"); list.refresh(); }, "Connection is healthy.")}>Test connection</Button>
          <Button variant="ghost" onClick={() => setRemove(row)}>Remove</Button></div>}</td></tr>)}</Table>}</section>
    {add && <Modal title="Register database" close={() => setAdd(false)}><form className="form-stack" onSubmit={event => {
      const payload = formData(event);
      void run(async () => { await api(base + "/databases", "POST", payload); setAdd(false); list.refresh(); }, "Database registered.");
    }}><label>Name<input name="name" required minLength={2} maxLength={100} /></label><div className="modal-actions"><Button type="submit" disabled={busy}>Register database</Button></div></form></Modal>}
    {remove && <Modal title="Remove connection" close={() => setRemove(undefined)}><p className="modal-description">Remove {remove.name} from the directory?</p><div className="modal-actions">
      <Button variant="secondary" onClick={() => setRemove(undefined)}>Cancel</Button><Button variant="danger" disabled={busy} onClick={() => run(async () => {
        await api(base + "/databases/" + remove.id, "DELETE"); setRemove(undefined); list.refresh();
      }, "Connection removed.")}>Remove connection</Button></div></Modal>}
  </>;
}

export function AssistantPage() {
  const { base } = useWorkspace();
  const integrations = useResource<Integration>(base + "/integrations");
  const [reply, setReply] = useState<{ source: string; answer: string }>();
  const [topic, setTopic] = useState("deployment");
  const { run, busy } = useMutation();
  const topics = { deployment: "Deployment errors", logs: "Application logs", docker: "Dockerfile improvements", pipeline: "CI/CD improvements", kubernetes: "Kubernetes errors" };
  return <><PageTitle title="AI Assistant" description="Get a troubleshooting checklist and practical configuration guidance." /><div className="two-columns">
    <section className="panel"><header className="panel-heading"><h2>Describe the issue</h2></header><form className="form-stack panel-body" onSubmit={event => {
      const payload = formData(event);
      void run(async () => setReply(await api(base + "/assistant", "POST", { topic, message: payload.message, external: payload.external === "on" })));
    }}>
      <label>Topic<select name="topic" value={topic} onChange={event => setTopic(event.target.value)}>{Object.entries(topics).map(([key, value]) => <option key={key} value={key}>{value}</option>)}</select></label>
      <label>Symptoms or log excerpt<textarea name="message" rows={7} maxLength={4000} placeholder="For example, the staging build fails because the lockfile is out of date." /></label>
      {integrations.data?.openai && <label className="check-label"><input name="external" type="checkbox" /> Use OpenAI for the selected topic</label>}
      <Button type="submit" disabled={busy}><Sparkles size={16} /> {busy ? "Analyzing…" : "Analyze issue"}</Button>
    </form></section>
    <section className="panel"><header className="panel-heading"><h2>Guidance</h2>{reply && <Badge>{reply.source}</Badge>}</header>
      {reply ? <div className="panel-body assistant-answer" role="status">{reply.answer}</div> : <Empty title="Ready for a topic" description="Select a topic and describe what you observed." />}
    </section></div></>;
}

export function CostPage() {
  const { base, admin } = useWorkspace();
  const list = useResource<DataRow[]>(base + "/data/cost_records");
  const [edit, setEdit] = useState(false);
  const { run, busy } = useMutation();
  const budget = Number(list.data?.find(row => row.data.source === "budget")?.data.amount || 0);
  const estimates = list.data?.filter(row => row.data.source === "estimate") || [];
  const actuals = list.data?.filter(row => row.data.source === "actual") || [];
  const total = (rows: DataRow[]) => rows.reduce((sum, row) => sum + Number(row.data.amount), 0);
  const money = (value: number) => new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(value);
  const estimate = total(estimates);
  return <><PageTitle title="Cost Analytics" description="Review estimated infrastructure spend and manage your monthly budget.">
    {admin && <Button onClick={() => setEdit(true)}>Set budget</Button>}</PageTitle>
    {list.error ? <Failure text={list.error} retry={list.refresh} /> : !list.data ? <Skeleton /> : <>
      <div className="metric-grid">
        {[["Estimated spend", estimates.length ? money(estimate) : "—", "Infrastructure estimate"], ["Actual billed spend", actuals.length ? money(total(actuals)) : "—", "Provider billing records"], ["Monthly budget", budget ? money(budget) : "—", "Configured workspace limit"],
          ["Budget usage", budget ? Math.round(estimate / budget * 100) + "%" : "—", "Based on estimates"]].map(([label, value, description]) => <article className="panel metric-card" key={label}><div className="metric-top">{label}</div><strong>{value}</strong><p>{description}</p></article>)}
      </div>
      {budget > 0 && estimate > budget && <Failure text="Estimated spending exceeds your monthly budget." />}
      <section className="panel"><header className="panel-heading"><div><h2>Cost breakdown</h2><p>{estimates[0]?.data.month || "Current month"}</p></div><Badge>Estimate</Badge></header>
        {!estimates.length ? <Empty title="No cost estimates recorded" /> : <ul className="cost-list">{estimates.map(row => <li key={row.id}><span>{row.name}</span>
          <meter min={0} max={estimate || 1} value={Number(row.data.amount)} aria-label={row.name + " estimated spend"} /><strong>{money(Number(row.data.amount))}</strong></li>)}</ul>}</section>
    </>}
    {edit && <Modal title="Set monthly budget" close={() => setEdit(false)}><form className="form-stack" onSubmit={event => {
      const payload = formData(event); void run(async () => { await api(base + "/budget", "PUT", { monthly: Number(payload.monthly) }); list.refresh(); setEdit(false); }, "Budget updated.");
    }}><label>Monthly budget (USD)<input name="monthly" type="number" required min={.01} max={1000000} step=".01" defaultValue={budget || undefined} /></label>
      <div className="modal-actions"><Button type="submit" disabled={busy}>Save budget</Button></div></form></Modal>}
  </>;
}

export function SecurityPage() {
  const { base, admin, profile } = useWorkspace();
  const reports = useResource<DataRow[]>(base + "/data/security_reports");
  const audit = useResource<Activity[]>(admin ? base + "/audit" : null);
  return <><PageTitle title="Security" description="Review security findings and workspace audit events.">{profile.demo && <Badge>Sample reports</Badge>}</PageTitle>
    <section className="panel section-gap"><header className="panel-heading"><h2>Security reports</h2></header>
      {reports.error ? <Failure text={reports.error} retry={reports.refresh} /> : !reports.data ? <Skeleton /> : !reports.data.length ?
        <Empty title="No security reports available" description="Dependency and image checks run in the repository’s CI workflow." /> :
        <Table headings={["Report", "Severity", "Status", "Recommendation"]}>{reports.data.map(row => <tr key={row.id}><td>{row.name}</td>
          <td><Badge>{row.data.severity}</Badge></td><td><Badge>{row.data.status}</Badge></td><td>{row.data.recommendation}</td></tr>)}</Table>}
    </section><section className="panel"><header className="panel-heading"><h2>Audit log</h2></header>
      {!admin ? <Empty title="Administrator access required" /> : audit.error ? <Failure text={audit.error} retry={audit.refresh} /> :
        !audit.data ? <Skeleton /> : !audit.data.length ? <Empty title="No audit events recorded" /> :
        <Table headings={["Event", "Resource", "Timestamp"]}>{audit.data.map(row => <tr key={row.id}><td>{row.action}</td><td><code>{row.resource}</code></td><td>{timestamp(row.created_at)}</td></tr>)}</Table>}
    </section></>;
}

type Member = { id: string; display_name: string; role: string };

export function TeamsPage() {
  const { base, team, admin, reload, selectTeam } = useWorkspace();
  const members = useResource<Member[]>(base + "/members");
  const history = useResource<Activity[]>(admin ? base + "/audit" : null);
  const [modal, setModal] = useState("");
  const [token, setToken] = useState("");
  const [member, setMember] = useState<Member>();
  const { run, busy } = useMutation();
  const heading = modal === "team" ? "Create a team" : modal === "invite" ? "Invite a member" : "Accept an invitation";
  return <><PageTitle title="Teams" description="Manage workspace membership and role-based project access.">
    <Button variant="secondary" onClick={() => setModal("accept")}>Accept invitation</Button><Button onClick={() => setModal("team")}><Plus size={16} /> Create team</Button></PageTitle>
    <section className="panel section-gap"><header className="panel-heading"><div><h2>{team.name}</h2><p>Members and access roles</p></div>{admin && <Button variant="secondary" onClick={() => { setToken(""); setModal("invite"); }}>Invite member</Button>}</header>
      {members.error ? <Failure text={members.error} retry={members.refresh} /> : !members.data ? <Skeleton /> :
        <Table headings={["Member", "Role", "Actions"]}>{members.data.map(row => <tr key={row.id}><td>{row.display_name}</td><td><Badge>{capital(row.role)}</Badge></td>
          <td>{admin && row.role !== "owner" && (team.role === "owner" || row.role !== "admin") &&
            <Button variant="ghost" onClick={() => setMember(row)}>Manage access</Button>}</td></tr>)}</Table>}
    </section>
    {admin && <section className="panel"><header className="panel-heading"><h2>Team activity</h2></header>
      {history.error ? <Failure text={history.error} retry={history.refresh} /> : !history.data ? <Skeleton /> : !history.data.some(row => row.action.startsWith("team.")) ?
        <Empty title="No team activity yet" /> : <ul className="health-list">{history.data.filter(row => row.action.startsWith("team.")).map(row =>
          <li key={row.id}><span>{row.action}</span><time>{timestamp(row.created_at)}</time></li>)}</ul>}
    </section>}
    {modal && <Modal title={heading} close={() => { setModal(""); setToken(""); }}>
      {modal === "invite" && token ? <div className="form-stack"><p>Share this single-use code with the invited member. It expires after 48 hours.</p><label>Invitation code<input readOnly value={token} onFocus={event => event.currentTarget.select()} /></label></div> :
        <form className="form-stack" onSubmit={event => {
          const payload = formData(event);
          void run(async () => {
            if (modal === "invite") {
              const result = await api<{ token: string }>(base + "/invitations", "POST", payload);
              setToken(result.token);
            } else {
              const result = await api<{ id: string }>(modal === "team" ? "/teams" : "/invitations/accept", "POST", payload);
              await reload(); selectTeam(result.id); setModal("");
            }
          }, modal === "team" ? "Team created." : modal === "invite" ? "Invitation created." : "Invitation accepted.");
        }}>
          {modal === "team" ? <label>Team name<input name="name" required minLength={2} maxLength={100} /></label> : modal === "invite" ?
            <><label>Email address<input name="email" type="email" required /></label><label>Role<select name="role"><option value="developer">Developer</option><option value="viewer">Viewer</option>{team.role === "owner" && <option value="admin">Admin</option>}</select></label></> :
            <label>Invitation code<input name="token" required minLength={32} maxLength={100} /></label>}
          <div className="modal-actions"><Button type="submit" disabled={busy}>{heading}</Button></div>
        </form>}
    </Modal>}
    {member && <Modal title={"Manage access · " + member.display_name} close={() => setMember(undefined)}>
      <form className="form-stack" onSubmit={event => {
        const payload = formData(event);
        void run(async () => {
          await api(base + "/members/" + member.id, "PUT", payload);
          members.refresh(); history.refresh(); setMember(undefined);
        }, "Member role updated.");
      }}>
        <label>Role<select name="role" defaultValue={member.role}><option value="viewer">Viewer</option><option value="developer">Developer</option>
          {team.role === "owner" && <option value="admin">Admin</option>}</select></label>
        <div className="modal-actions"><Button type="button" variant="danger" disabled={busy} onClick={() => run(async () => {
          await api(base + "/members/" + member.id, "DELETE"); members.refresh(); history.refresh(); setMember(undefined);
        }, "Member access removed.")}>Remove member</Button><Button type="submit" disabled={busy}>Save role</Button></div>
      </form>
    </Modal>}
  </>;
}

export function NotificationsPage() {
  const { base } = useWorkspace();
  const list = useResource<Notice[]>(base + "/notifications", 15000);
  const { run, busy } = useMutation();
  return <><PageTitle title="Notifications" description="Deployment events, resource alerts, and workspace updates.">
    <Button variant="secondary" disabled={busy || !list.data?.some(row => !row.read)} onClick={() => run(async () => {
      await api(base + "/notifications/read", "PUT"); list.refresh();
    }, "Notifications marked as read.")}><Check size={16} /> Mark all as read</Button></PageTitle>
    <section className="panel">{list.error ? <Failure text={list.error} retry={list.refresh} /> : !list.data ? <Skeleton /> : !list.data.length ?
      <Empty title="You’re all caught up" /> : <ul className="notice-list">{list.data.map(row => <li key={row.id}>
        <span className="metric-icon tone-blue"><Bell size={16} /></span><div><strong>{row.message}</strong><small>{timestamp(row.created_at)}</small></div>
        <Badge>{capital(row.severity)}</Badge><Badge>{row.read ? "Read" : "Unread"}</Badge></li>)}</ul>}</section>
  </>;
}

export function SettingsPage() {
  const { base, profile, write, reload } = useWorkspace();
  const integrations = useResource<Integration>(base + "/integrations");
  const { run, busy } = useMutation();
  const [connect, setConnect] = useState(false);
  return <><PageTitle title="Settings" description="Manage your profile, appearance, notifications, and integrations." />
    <div className="two-columns">
      <section className="panel"><header className="panel-heading"><h2>Profile and preferences</h2></header><form className="panel-body form-stack" onSubmit={event => {
        const payload = formData(event);
        void run(async () => {
          await api<Profile>("/me", "PUT", { display_name: payload.display_name, theme: payload.theme, notifications: payload.notifications === "on" });
          await reload();
        }, "Preferences saved.");
      }}>
        <label>Display name<input name="display_name" defaultValue={profile.display_name} required minLength={2} maxLength={100} /></label>
        {profile.email && <label>Email address<input readOnly value={profile.email} /></label>}
        <label>Appearance<select name="theme" defaultValue={profile.preferences.theme}><option value="dark">Dark</option><option value="light">Light</option></select></label>
        <label className="check-label"><input type="checkbox" name="notifications" defaultChecked={profile.preferences.notifications} /> Receive workspace notifications</label>
        <Button type="submit" disabled={busy}>Save preferences</Button>
      </form></section>
      <section className="panel"><header className="panel-heading"><h2>Integrations</h2></header><div className="panel-body form-stack">
        {integrations.error && <Failure text={integrations.error} retry={integrations.refresh} />}
        <div className="integration-row"><span><Github size={17} /> GitHub repositories</span><Badge tone={integrations.data?.github ? "active" : "muted"}>{integrations.data?.github ? "Connected" : "Disconnected"}</Badge></div>
        {profile.demo ? <p className="subtle">Repository connections are available in configured workspaces.</p> : integrations.data?.github ?
          <Button variant="secondary" disabled={busy} onClick={() => run(async () => { await api(base + "/integrations/github", "DELETE"); integrations.refresh(); }, "GitHub disconnected.")}>Disconnect GitHub</Button> :
          write && <Button variant="secondary" onClick={() => setConnect(true)}>Connect GitHub</Button>}
        <div className="integration-row"><span>Render</span><Badge>{integrations.data?.render ? "Configured" : "Unavailable"}</Badge></div>
        <div className="integration-row"><span>Prometheus</span><Badge>{integrations.data?.prometheus ? "Configured" : "Unavailable"}</Badge></div>
        <div className="integration-row"><span>OpenAI</span><Badge>{integrations.data?.openai ? "Configured" : "Local rules"}</Badge></div>
      </div></section>
      {!profile.demo && <section className="panel"><header className="panel-heading"><h2>Account</h2></header><form className="panel-body form-stack" onSubmit={event => {
        const payload = formData(event);
        void run(async () => {
          await api("/auth/password", "PUT", payload);
        }, "Password updated.");
      }}><label>Current password<input type="password" name="current_password" required maxLength={128} autoComplete="current-password" /></label>
        <label>New password<input type="password" name="password" required minLength={12} maxLength={128} autoComplete="new-password" /></label>
        <Button type="submit" disabled={busy}>Change password</Button></form></section>}
    </div>
    {connect && <Modal title="Connect GitHub" close={() => setConnect(false)}><form className="form-stack" onSubmit={event => {
      const payload = formData(event);
      void run(async () => { await api(base + "/integrations/github", "PUT", payload); integrations.refresh(); setConnect(false); }, "GitHub connected.");
    }}><p className="subtle">Use a fine-grained token scoped to the repositories and Actions permissions you want to authorize.</p>
      <label>GitHub token<input type="password" name="token" required minLength={20} autoComplete="new-password" /></label>
      <div className="modal-actions"><Button type="submit" disabled={busy}>Connect GitHub</Button></div></form></Modal>}
  </>;
}
