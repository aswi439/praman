import type { ReactElement } from "react";

import type { AccountRole } from "@/lib/types";

import {
  ArchiveIcon,
  ClockIcon,
  CpuIcon,
  FolderIcon,
  GridIcon,
  LayersIcon,
  PlusIcon,
  SettingsIcon,
  ShieldIcon,
  SparklesIcon,
  UsersIcon,
} from "./icons";

export interface WorkspaceChild {
  href: string;
  label: string;
}

export interface WorkspaceNavItem {
  id: string;
  number: string;
  label: string;
  description: string;
  href: string;
  icon: (props: { size?: number }) => ReactElement;
  /** Paths that keep this workspace active. */
  match: string[];
  children: WorkspaceChild[];
}

export const WORKSPACES: WorkspaceNavItem[] = [
  {
    id: "home",
    number: "01",
    label: "Home",
    description: "Workspace overview and next actions",
    href: "/dashboard",
    icon: GridIcon,
    match: ["/dashboard", "/about"],
    children: [
      { href: "/dashboard", label: "Dashboard" },
      { href: "/about", label: "About DYNAMISM" },
    ],
  },
  {
    id: "create",
    number: "02",
    label: "Create",
    description: "Start a transformation or convert a file",
    href: "/transformations/new",
    icon: PlusIcon,
    match: ["/transformations/new", "/conversions"],
    children: [
      { href: "/transformations/new", label: "New transformation" },
      { href: "/transformations/new?mode=convert", label: "File conversion" },
    ],
  },
  {
    id: "workspace",
    number: "03",
    label: "Workspace",
    description: "Run, inspect and finish active work",
    href: "/tasks",
    icon: ClockIcon,
    match: ["/tasks", "/transformations/"],
    children: [
      { href: "/tasks", label: "Tasks and transformations" },
      { href: "/tasks?view=active", label: "Active execution" },
      { href: "/tasks?view=history", label: "Task history" },
    ],
  },
  {
    id: "projects",
    number: "04",
    label: "Projects",
    description: "Long-term work, documents and knowledge",
    href: "/projects",
    icon: FolderIcon,
    match: ["/projects"],
    children: [
      { href: "/projects", label: "All projects" },
      { href: "/knowledge", label: "Project knowledge" },
    ],
  },
  {
    id: "library",
    number: "05",
    label: "Library",
    description: "Documents, deliverables, templates and outputs",
    href: "/documents",
    icon: ArchiveIcon,
    match: ["/documents", "/deliverables", "/templates", "/outputs", "/library"],
    children: [
      { href: "/documents", label: "Documents" },
      { href: "/deliverables", label: "Deliverables" },
      { href: "/templates", label: "Templates" },
      { href: "/outputs", label: "Outputs" },
    ],
  },
  {
    id: "intelligence",
    number: "06",
    label: "Intelligence",
    description: "Assistant, knowledge retrieval and evidence",
    href: "/assistant",
    icon: SparklesIcon,
    match: ["/assistant", "/knowledge", "/evidence"],
    children: [
      { href: "/assistant", label: "Ask DYNAMISM" },
      { href: "/knowledge", label: "Knowledge overview" },
      { href: "/knowledge/sources", label: "Sources and indexing" },
      { href: "/knowledge/playground", label: "Retrieval playground" },
      { href: "/knowledge/evaluation", label: "Retrieval evaluation" },
      { href: "/evidence", label: "Evidence center" },
    ],
  },
  {
    id: "studio",
    number: "07",
    label: "AI Studio",
    description: "Agents, skills and orchestrated workflows",
    href: "/agents",
    icon: LayersIcon,
    match: ["/agents", "/skills", "/orchestrator", "/workflows"],
    children: [
      { href: "/agents", label: "Agents" },
      { href: "/skills", label: "Skills" },
      { href: "/orchestrator", label: "Orchestrator" },
    ],
  },
  {
    id: "infrastructure",
    number: "08",
    label: "AI Infrastructure",
    description: "Local models, runtime and router",
    href: "/models",
    icon: CpuIcon,
    match: ["/models"],
    children: [
      { href: "/models", label: "Model hub" },
      { href: "/models/runtime", label: "Runtime monitor" },
      { href: "/models/router", label: "Model router" },
    ],
  },
  {
    id: "supervisor",
    number: "09",
    label: "Supervisor",
    description: "Manage supervisor accounts and review supervisor requests",
    href: "/supervisor",
    icon: UsersIcon,
    match: ["/supervisor"],
    children: [
      { href: "/supervisor", label: "Supervisor hub & reviews" },
    ],
  },
  {
    id: "control",
    number: "10",
    label: "Control Center",
    description: "Review, trust, quality and settings",
    href: "/review",
    icon: ShieldIcon,
    match: [
      "/review",
      "/approvals",
      "/evaluations",
      "/security",
      "/audit",
      "/analytics",
      "/settings",
    ],
    children: [
      { href: "/review", label: "Review queue" },
      { href: "/approvals", label: "Approvals" },
      { href: "/evaluations", label: "Evaluations" },
      { href: "/security", label: "Security center" },
      { href: "/audit", label: "Audit logs" },
      { href: "/analytics", label: "Analytics" },
      { href: "/settings", label: "Settings" },
      { href: "/settings/system", label: "System configuration" },
    ],
  },
];

export function workspacesForRole(role?: AccountRole | null): WorkspaceNavItem[] {
  if (role === "reviewer") {
    return WORKSPACES.filter((item) =>
      ["home", "projects", "library", "intelligence", "control"].includes(item.id),
    ).map((item, idx) => {
      const number = String(idx + 1).padStart(2, "0");
      if (item.id === "home") {
        return {
          ...item,
          number,
          href: "/review",
          match: ["/review", "/about"],
          children: [
            { href: "/review", label: "Review queue" },
            { href: "/about", label: "About DYNAMISM" },
          ],
        };
      }
      if (item.id === "control") {
        return {
          ...item,
          number,
          label: "Review",
          href: "/review",
          match: ["/review", "/approvals", "/evaluations"],
          children: [
            { href: "/review", label: "Review queue" },
            { href: "/approvals", label: "Approvals" },
            { href: "/evaluations", label: "Evaluations" },
          ],
        };
      }
      return { ...item, number };
    });
  }
  if (role !== "supervisor" && role !== "author") {
    return WORKSPACES;
  }
  const filtered = WORKSPACES.filter(
    (item) => item.id !== "supervisor" && item.id !== "control",
  ).map((item, idx) => {
    const number = String(idx + 1).padStart(2, "0");
    if (item.id === "home") {
      return {
        ...item,
        number,
        href: "/supervisor-portal",
        match: ["/supervisor-portal", "/dashboard", "/about"],
        children: [
          { href: "/supervisor-portal", label: "Supervisor dashboard" },
          { href: "/about", label: "About DYNAMISM" },
        ],
      };
    }
    if (item.id === "create") {
      return {
        ...item,
        number,
        href: "/supervisor-portal/create",
        match: ["/supervisor-portal/create", "/transformations/new", "/conversions"],
        children: [
          { href: "/supervisor-portal/create", label: "Inputs, goals & generate" },
        ],
      };
    }
    if (item.id === "workspace") {
      return {
        ...item,
        number,
        match: ["/tasks", "/transformations/", "/supervisor-portal/transformations/"],
      };
    }
    return { ...item, number };
  });
  return filtered;
}

export function workspaceForPath(pathname: string, role?: AccountRole | null): WorkspaceNavItem | null {
  const list = workspacesForRole(role);
  // Exact or prefix matches. Longest match wins so detail routes resolve reliably.
  let best: WorkspaceNavItem | null = null;
  let bestLength = -1;
  for (const workspace of list) {
    for (const prefix of workspace.match) {
      const exactExceptSubportal =
        prefix === "/supervisor" && pathname.startsWith("/supervisor-portal");
      if (exactExceptSubportal) continue;
      const direct = pathname === prefix || pathname.startsWith(`${prefix}/`);
      const embedded = prefix.endsWith("/") && pathname.startsWith(prefix);
      if (direct || embedded) {
        if (prefix.length > bestLength) {
          best = workspace;
          bestLength = prefix.length;
        }
      }
    }
  }
  return best;
}

export function allRouteLinks(): { href: string; label: string; group: string }[] {
  const links: { href: string; label: string; group: string }[] = [];
  for (const workspace of WORKSPACES) {
    for (const child of workspace.children) {
      if (child.href.includes("?")) continue;
      links.push({ href: child.href, label: child.label, group: workspace.label });
    }
  }
  return links;
}
