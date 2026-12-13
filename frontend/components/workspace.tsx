"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { ArrowRight, Bell, ChevronDown, ChevronsUpDown, Command, ExternalLink, LogOut, Menu, PanelLeftClose, PanelLeftOpen, Search, X } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api, ApiError, expiredSessionEvent, message, openWorkspace } from "@/lib/api";
import { navigation, pages } from "@/lib/navigation";
import type { Notice, Profile, Project, Team } from "@/lib/types";
import { useResource, WorkspaceContext } from "@/lib/workspace-context";
import { Brand } from "./brand";
import { Failure, Modal, Skeleton } from "./ui";
import { Documentation } from "./documentation";
import { OverviewPage } from "./overview";
import { ProjectPage, DeploymentPage } from "./projects";
import { OperationsPage } from "./operations";

function Palette({ close, teamId }: { close: () => void; teamId: string }) {
  const [query, setQuery] = useState("");
  const projects = useResource<Project[]>("/teams/" + teamId + "/projects");
  const keyword = query.trim().toLowerCase();
  return <Modal title="Search workspace" close={close}>
    <label className="search-field palette-input"><Search size={17} /><input autoFocus placeholder="Search pages or projects…" value={query} onChange={event => setQuery(event.target.value)} /></label>
    <div className="palette-results">
      {pages.filter(page => page.label.toLowerCase().includes(keyword)).map(({ key, label, icon: Icon }) =>
        <Link key={key} href={"/workspace/" + key} onClick={close}><Icon size={17} />{label}<ArrowRight size={14} /></Link>)}
      {keyword && projects.data?.filter(project => project.name.toLowerCase().includes(keyword)).map(project =>
        <Link key={project.id} href={"/workspace/projects?project=" + project.id} onClick={close}><Search size={16} />{project.name}<ArrowRight size={14} /></Link>)}
    </div>
  </Modal>;
}

export default function WorkspaceApp({ section }: { section: string }) {
  const router = useRouter();
  const [state, setState] = useState<{ profile: Profile; teams: Team[] }>();
  const [teamId, setTeamId] = useState("");
  const [error, setError] = useState("");
  const [palette, setPalette] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [mobile, setMobile] = useState(false);
  const [toastText, setToast] = useState("");
  const [menu, setMenu] = useState(false);
  const reduced = useReducedMotion();
  const team = state?.teams.find(item => item.id === teamId) || state?.teams[0];
  const notices = useResource<Notice[]>(team ? "/teams/" + team.id + "/notifications" : null, 20000);
  const reload = useCallback(async () => {
    try {
      await openWorkspace();
      const profile = await api<Profile>("/me");
      const teams = await api<Team[]>("/teams");
      setState({ profile, teams });
      setError("");
      document.documentElement.dataset.theme = profile.preferences.theme;
    } catch (issue) {
      if (issue instanceof ApiError && issue.status === 401 && section !== "documentation") router.replace("/auth/login");
      else setError(message(issue));
    }
  }, [router, section]);

  useEffect(() => {
    function expire() {
      setState(undefined);
      if (section !== "documentation") router.replace("/auth/login");
    }
    window.addEventListener(expiredSessionEvent, expire);
    return () => window.removeEventListener(expiredSessionEvent, expire);
  }, [router, section]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setTeamId(localStorage.getItem("jebi-team") || "");
      setCollapsed(localStorage.getItem("jebi-sidebar") === "true");
      void reload();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [reload]);

  useEffect(() => {
    function shortcuts(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPalette(open => !open);
      }
      if (event.key === "Escape") { setPalette(false); setMobile(false); setMenu(false); }
    }
    window.addEventListener("keydown", shortcuts);
    return () => window.removeEventListener("keydown", shortcuts);
  }, []);

  useEffect(() => {
    if (!toastText) return;
    const timer = window.setTimeout(() => setToast(""), 3800);
    return () => window.clearTimeout(timer);
  }, [toastText]);

  function selectTeam(id: string) { setTeamId(id); localStorage.setItem("jebi-team", id); }
  function toggleSidebar() { setCollapsed(!collapsed); localStorage.setItem("jebi-sidebar", String(!collapsed)); }
  async function logout() {
    try {
      await api("/auth/logout", "POST");
      window.location.replace(new URL("/", window.location.origin));
    } catch (issue) { setToast(message(issue)); }
  }

  if ((!state || !team) && section === "documentation") {
    return <div className="public-docs"><Link href="/" className="back-link"><Brand /></Link><Documentation /></div>;
  }
  if (!state || !team) return <main className="workspace-loading">{error ? <Failure text={error} retry={reload} /> : <Skeleton />}</main>;
  const label = pages.find(page => page.key === section)?.label;
  const unread = notices.data?.filter(notice => !notice.read).length || 0;
  const initials = state.profile.display_name.split(/\s+/).slice(0, 2).map(word => word[0]).join("").toUpperCase();

  let content;
  if (section === "overview") content = <OverviewPage />;
  else if (section === "projects") content = <ProjectPage />;
  else if (section === "deployments") content = <DeploymentPage />;
  else if (section === "documentation") content = <Documentation />;
  else content = <OperationsPage section={section} />;

  return <WorkspaceContext.Provider value={{ team, teams: state.teams, profile: state.profile, selectTeam, reload, toast: setToast }}>
    <div className={"app-shell" + (collapsed ? " is-collapsed" : "")}>
      {mobile && <button aria-label="Close navigation" className="mobile-overlay" onClick={() => setMobile(false)} />}
      <aside className={"sidebar" + (mobile ? " sidebar-open" : "")}>
        <div className="sidebar-brand"><Link href="/workspace/overview" aria-label="JebiCloudOps overview"><Brand compact={collapsed && !mobile} /></Link>
          <button className="icon-button desktop-collapse" onClick={toggleSidebar} aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}>{collapsed ? <PanelLeftOpen size={17} /> : <PanelLeftClose size={17} />}</button>
          <button className="icon-button mobile-close" onClick={() => setMobile(false)} aria-label="Close sidebar"><X size={18} /></button>
        </div>
        <div className="workspace-select"><span className="workspace-emblem">{team.name[0].toUpperCase()}</span>
          <span className="workspace-title"><strong>{team.name}</strong><small>{state.profile.demo ? "Demo workspace" : "Team workspace"}</small></span>
          <ChevronsUpDown size={14} /><select aria-label="Switch workspace" value={team.id} onChange={event => selectTeam(event.target.value)}>
            {state.teams.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select>
        </div>
        <nav aria-label="Workspace navigation" className="sidebar-nav">
          {navigation.map(group => <div className="nav-group" key={group.title}><div className="nav-heading">{group.title}</div>
            {group.items.map(({ key, label, icon: Icon }) => <Link aria-current={section === key ? "page" : undefined} title={label} key={key}
              href={"/workspace/" + key} onClick={() => setMobile(false)}><Icon size={16} /><span>{label}</span></Link>)}</div>)}
        </nav>
        <div className="sidebar-footer"><Link href="/"><ExternalLink size={15} /><span>Platform home</span></Link></div>
      </aside>
      <div className="app-main">
        <header className="topbar">
          <button className="icon-button menu-toggle" onClick={() => setMobile(true)} aria-label="Open sidebar"><Menu size={21} /></button>
          <div className="breadcrumb"><span>Workspace</span><i>/</i><strong>{label}</strong></div>
          <div className="topbar-actions">
            <button className="top-search" onClick={() => setPalette(true)} aria-label="Search workspace"><Search size={16} /><span>Search anything…</span><kbd><Command size={12} /> K</kbd></button>
            <Link href="/workspace/notifications" className="icon-button notification-link" aria-label={"Notifications" + (unread ? " (" + unread + " unread)" : "")}><Bell size={18} />{unread > 0 && <i />}</Link>
            <div className="profile-menu"><button className="profile-toggle" aria-label="Account menu" aria-expanded={menu} onClick={() => setMenu(!menu)}><span className="avatar">{initials}</span><ChevronDown size={14} /></button>
              {menu && <div className="account-menu"><strong>{state.profile.display_name}</strong><Link href="/workspace/settings" onClick={() => setMenu(false)}>Account settings</Link>
                <button onClick={logout}><LogOut size={14} />{state.profile.demo ? "Exit demo" : "Sign out"}</button></div>}</div>
          </div>
        </header>
        <AnimatePresence mode="wait" initial={false}>
          <motion.main className="workspace-content" id="workspace-content" key={section + team.id}
            initial={reduced ? false : { opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .16 }}>{content}</motion.main>
        </AnimatePresence>
      </div>
    </div>
    {palette && <Palette close={() => setPalette(false)} teamId={team.id} />}
    {toastText && <div className="toast" role="status">{toastText}<button className="icon-button" onClick={() => setToast("")} aria-label="Dismiss notification"><X size={16} /></button></div>}
  </WorkspaceContext.Provider>;
}
