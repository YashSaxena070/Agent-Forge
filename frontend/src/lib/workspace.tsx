"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api } from "./api";
import type { Me, Organization } from "./types";

interface Workspace {
  me: Me | null;
  org: Organization | null;
  orgs: Organization[];
  setOrgId: (id: string) => void;
  error: string | null;
  reload: () => Promise<void>;
}

const Ctx = createContext<Workspace | null>(null);

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [orgs, setOrgs] = useState<Organization[]>([]);
  const [orgId, setOrgIdState] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const reload = useCallback(async () => {
    try {
      const [user, list] = await Promise.all([
        api.backend<Me>("/api/v1/auth/me"),
        api.backend<Organization[]>("/api/v1/organizations"),
      ]);
      let all = list ?? [];
      if (all.length === 0) {
        // first sign-in: give every user a personal workspace
        const created = await api.backend<Organization>(
          "/api/v1/organizations",
          api.post({ name: `${user.fullName.split(" ")[0]}'s workspace`, description: "Personal workspace" }),
        );
        all = [created];
      }
      setMe(user);
      setOrgs(all);
      const saved = typeof window !== "undefined" ? window.localStorage.getItem("af_org") : null;
      setOrgIdState((current) => current ?? (all.find((o) => o.id === saved)?.id ?? all[0].id));
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load your workspace");
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  const setOrgId = (id: string) => {
    setOrgIdState(id);
    window.localStorage.setItem("af_org", id);
  };

  const org = orgs.find((o) => o.id === orgId) ?? null;
  return <Ctx.Provider value={{ me, org, orgs, setOrgId, error, reload }}>{children}</Ctx.Provider>;
}

export function useWorkspace() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useWorkspace outside WorkspaceProvider");
  return ctx;
}
