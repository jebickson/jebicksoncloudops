"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, message } from "./api";
import type { Profile, Team } from "./types";

export type Workspace = {
  team: Team; profile: Profile; teams: Team[]; selectTeam: (id: string) => void;
  reload: () => Promise<void>; toast: (value: string) => void;
};

export const WorkspaceContext = createContext<Workspace | null>(null);

export function useWorkspace() {
  const value = useContext(WorkspaceContext);
  if (!value) throw new Error("Workspace context unavailable");
  return { ...value, base: "/teams/" + value.team.id, admin: ["owner", "admin"].includes(value.team.role),
    write: value.team.role !== "viewer" };
}

export function useResource<T>(path: string | null, interval = 0) {
  const [state, setState] = useState<{ path: string | null; data?: T; error?: string }>({ path: null });
  const [revision, setRevision] = useState(0);
  const refresh = useCallback(() => setRevision(value => value + 1), []);
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    let busy = false;
    async function load() {
      if (busy || controller.signal.aborted) return;
      busy = true;
      try {
        const data = await api<T>(path!, "GET", undefined, controller.signal);
        if (!controller.signal.aborted) setState({ path, data });
      } catch (error) {
        if (!controller.signal.aborted) setState({ path, error: message(error) });
      } finally {
        busy = false;
      }
    }
    void load();
    const timer = interval ? window.setInterval(load, interval) : undefined;
    return () => { controller.abort(); window.clearInterval(timer); };
  }, [path, revision, interval]);
  const current = state.path === path ? state : undefined;
  return { data: current?.data, error: current?.error, refresh, loading: Boolean(path && !current) };
}

export function download(name: string, contents: string, mime = "text/plain") {
  const url = URL.createObjectURL(new Blob([contents], { type: mime }));
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = name;
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
