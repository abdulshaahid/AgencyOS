import {
  Building, CalendarCheck, ChartColumn, Clock, FolderKanban, House, Stamp, ListChecks, Plane, ShieldCheck,
  Briefcase, Users, Settings, type LucideIcon,
} from "lucide-react";
import type { Me } from "@/lib/types";

export interface NavItem {
  href: string;
  label: string;
  icon: LucideIcon;
  badge?: "approvals";
}


const ITEMS: Record<string, Omit<NavItem, "href">> = {
  "/dashboard": { label: "Home", icon: House },
  "/my-work": { label: "My work", icon: ListChecks },
  "/approvals": { label: "Approvals", icon: Stamp, badge: "approvals" },
  "/projects": { label: "Projects", icon: FolderKanban },
  "/time": { label: "Time", icon: Clock },
  "/attendance": { label: "Attendance", icon: CalendarCheck },
  "/leave": { label: "Leave", icon: Plane },
  "/people": { label: "Directory", icon: Users },
  "/departments": { label: "Departments", icon: Building },
  "/clients": { label: "Clients", icon: Briefcase },
  "/reports": { label: "Reports", icon: ChartColumn },
  "/audit": { label: "Audit log", icon: ShieldCheck },
  "/settings": { label: "Settings", icon: Settings },
};

const item = (href: string): NavItem => ({ href, ...ITEMS[href] });


/** The nav item that owns a path (for the breadcrumb). */
export function itemForPath(pathname: string): NavItem | undefined {
  const key = Object.keys(ITEMS).find((h) => pathname === h || pathname.startsWith(h + "/"));
  return key ? item(key) : undefined;
}

export function navFor(me: Me): { section: string; items: NavItem[] }[] {
  const c = me.capabilities;
  const canApprove = c.approve_timesheets || c.approve_leave || me.role === "MANAGER";
  return [
    {
      section: "Workspace",
      items: [
        ...(c.view_projects ? [item("/my-work")] : []),
        ...(canApprove ? [item("/approvals")] : []),
        ...(c.view_projects ? [item("/projects")] : []),
        ...(c.log_time ? [item("/time")] : []),
      ],
    },
    {
      section: "People",
      items: [item("/attendance"), item("/leave"), item("/people"), item("/departments")],
    },
    {
      section: "Business",
      items: [
        ...(c.view_clients ? [item("/clients")] : []),
        ...(c.view_reports ? [item("/reports")] : []),
        ...(c.view_audit_log ? [item("/audit")] : []),
      ],
    },
  ].filter((s) => s.items.length > 0);
}
