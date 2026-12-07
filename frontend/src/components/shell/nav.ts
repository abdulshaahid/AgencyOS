import {
  AirplaneTiltIcon, BriefcaseIcon, BuildingsIcon, CalendarCheckIcon, ChartBarIcon, ClockIcon, FolderSimpleIcon, GearIcon, HouseIcon, type Icon as PhosphorIcon, ListChecksIcon, ShieldCheckIcon, StampIcon, UsersIcon,
} from "@phosphor-icons/react";
import type { Me } from "@/lib/types";

export interface NavItem {
  href: string;
  label: string;
  icon: PhosphorIcon;
  badge?: "approvals";
}


const ITEMS: Record<string, Omit<NavItem, "href">> = {
  "/dashboard": { label: "Home", icon: HouseIcon },
  "/my-work": { label: "My work", icon: ListChecksIcon },
  "/approvals": { label: "Approvals", icon: StampIcon, badge: "approvals" },
  "/projects": { label: "Projects", icon: FolderSimpleIcon },
  "/time": { label: "Time", icon: ClockIcon },
  "/attendance": { label: "Attendance", icon: CalendarCheckIcon },
  "/leave": { label: "Leave", icon: AirplaneTiltIcon },
  "/people": { label: "Directory", icon: UsersIcon },
  "/departments": { label: "Departments", icon: BuildingsIcon },
  "/clients": { label: "Clients", icon: BriefcaseIcon },
  "/reports": { label: "Reports", icon: ChartBarIcon },
  "/audit": { label: "Audit log", icon: ShieldCheckIcon },
  "/settings": { label: "Settings", icon: GearIcon },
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
