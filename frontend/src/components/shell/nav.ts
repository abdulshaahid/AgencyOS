import {
  AddressBookIcon, AirplaneTiltIcon, FileTextIcon, HeadsetIcon, BellIcon, BriefcaseIcon, BuildingsIcon, CalendarCheckIcon, ChartBarIcon, ClockIcon, FolderSimpleIcon, FunnelIcon, GearIcon, GlobeHemisphereWestIcon, GraduationCapIcon, HouseIcon, IdentificationBadgeIcon, type Icon as PhosphorIcon, KanbanIcon, ListChecksIcon, MegaphoneIcon, PhoneCallIcon, ShieldCheckIcon, StampIcon, UsersIcon,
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
  "/notifications": { label: "Notifications", icon: BellIcon },
  "/leads": { label: "Leads", icon: FunnelIcon },
  "/pipeline": { label: "Sales pipeline", icon: KanbanIcon },
  "/follow-ups": { label: "Follow-ups", icon: PhoneCallIcon },
  "/contacts": { label: "Contacts", icon: AddressBookIcon },
  "/academy": { label: "Academy", icon: GraduationCapIcon },
  "/recruitment": { label: "Recruitment", icon: IdentificationBadgeIcon },
  "/admissions": { label: "Admissions", icon: GlobeHemisphereWestIcon },
  "/central-sales": { label: "Central Sales", icon: MegaphoneIcon },
  "/projects": { label: "Projects", icon: FolderSimpleIcon },
  "/support": { label: "Support", icon: HeadsetIcon },
  "/quotations": { label: "Quotations", icon: FileTextIcon },
  "/contracts": { label: "Contracts", icon: FileTextIcon },
  "/time": { label: "Time", icon: ClockIcon },
  "/attendance": { label: "Attendance", icon: CalendarCheckIcon },
  "/leave": { label: "Leave", icon: AirplaneTiltIcon },
  "/people": { label: "Directory", icon: UsersIcon },
  "/departments": { label: "Departments", icon: BuildingsIcon },
  "/clients": { label: "Customers", icon: BriefcaseIcon },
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
  const f = me.features ?? {};
  const crm = f.crm || f["central-sales"];
  // Everyone can raise and follow approval requests (expenses, reassignments…), so the inbox is always there.
  return [
    {
      section: "Workspace",
      items: [
        ...(c.view_projects ? [item("/my-work")] : []),
        item("/approvals"),
        ...(c.view_projects ? [item("/projects")] : []),
        ...(f["it-projects"] && c.view_support ? [item("/support")] : []),
        ...(c.log_time ? [item("/time")] : []),
        item("/notifications"),
      ],
    },
    {
      section: "Sales & CRM",
      items: [
        ...(crm && c.view_leads ? [item("/leads"), item("/pipeline")] : []),
        ...(crm && c.view_activities && c.view_leads ? [item("/follow-ups")] : []),
        ...(crm && c.view_contacts ? [item("/contacts")] : []),
        ...(f["it-projects"] && c.view_sales ? [item("/quotations")] : []),
        ...(f["central-sales"] && c.view_marketing ? [item("/central-sales")] : []),
      ],
    },
    {
      section: "Divisions",
      items: [
        ...(f.academy && c.view_academy ? [item("/academy")] : []),
        ...(f.recruitment && c.view_recruitment ? [item("/recruitment")] : []),
        ...(f.admissions && c.view_admissions ? [item("/admissions")] : []),
      ],
    },
    {
      section: "People",
      items: [item("/attendance"), item("/leave"), item("/people"), ...(c.view_org ? [item("/departments")] : [])],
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
