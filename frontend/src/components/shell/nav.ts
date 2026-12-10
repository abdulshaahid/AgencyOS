import {
  AddressBookIcon, AirplaneTiltIcon, BankIcon, HandshakeIcon, CoinsIcon, GaugeIcon, PresentationChartIcon, UserCircleGearIcon, UserListIcon, FileTextIcon, HeadsetIcon, BellIcon, BriefcaseIcon, BuildingsIcon, CalendarCheckIcon, ChartBarIcon, ClockIcon, FolderSimpleIcon, FunnelIcon, GearIcon, GlobeHemisphereWestIcon, GraduationCapIcon, HouseIcon, IdentificationBadgeIcon, type Icon as PhosphorIcon, KanbanIcon, ListChecksIcon, MegaphoneIcon, PhoneCallIcon, ShieldCheckIcon, StampIcon, UsersIcon,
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
  "/dashboards": { label: "Company dashboard", icon: PresentationChartIcon },
  "/kpi": { label: "KPIs", icon: GaugeIcon },
  "/finance/commissions": { label: "Commissions", icon: HandshakeIcon },
  "/finance": { label: "Finance", icon: BankIcon },
  "/hr": { label: "HR", icon: UserListIcon },
  "/payroll": { label: "Payroll", icon: CoinsIcon },
  "/portal-access": { label: "Portal access", icon: UserCircleGearIcon },
  "/audit": { label: "Audit log", icon: ShieldCheckIcon },
  "/settings": { label: "Settings", icon: GearIcon },
};

const item = (href: string): NavItem => ({ href, ...ITEMS[href] });


/** The nav item that owns a path (for the breadcrumb). */
export function itemForPath(pathname: string): NavItem | undefined {
  const key = Object.keys(ITEMS).filter((h) => pathname === h || pathname.startsWith(h + "/"))
    .sort((a, b) => b.length - a.length)[0];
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
      items: [
        item("/attendance"), item("/leave"), item("/people"),
        ...(f.hr && c.view_hr ? [item("/hr")] : []),
        // Everyone sees their own payslips; payroll staff see the runs.
        ...(f.payroll ? [item("/payroll")] : []),
        ...(c.view_org ? [item("/departments")] : []),
      ],
    },
    {
      section: "Business",
      items: [
        ...(c.view_company_dashboard || (c.view_department_dashboard && me.has_dashboard_grants) ? [item("/dashboards")] : []),
        ...(f.kpi && c.view_kpi ? [item("/kpi")] : []),
        ...(f.finance && c.view_finance ? [item("/finance")] : []),
        ...(f.finance && !c.view_finance && (c.view_leads || c.view_academy) ? [item("/finance/commissions")] : []),
        ...(c.view_clients ? [item("/clients")] : []),
        ...(f["client-portal"] && (c.view_contacts || c.view_academy || c.view_recruitment || c.view_admissions) ? [item("/portal-access")] : []),
        ...(c.view_reports ? [item("/reports")] : []),
        ...(c.view_audit_log ? [item("/audit")] : []),
      ],
    },
  ].filter((s) => s.items.length > 0);
}

/** Pages everyone can open, whatever modules or capabilities they have. */
const OPEN = new Set(["/dashboard", "/approvals", "/notifications", "/settings", "/people"]);
/** Pages reached through another module's nav item. */
const VIA: Record<string, string> = { "/contracts": "/quotations" };

/** Whether this person can open a page: a nav item they have owns it. Pages outside the nav are left to the page. */
export function canOpen(me: Me, pathname: string): boolean {
  const owner = itemForPath(pathname)?.href;
  if (!owner || OPEN.has(owner)) return true;
  const path = VIA[owner] ? pathname.replace(owner, VIA[owner]) : pathname;
  return navFor(me).some((s) => s.items.some((i) => path === i.href || path.startsWith(i.href + "/")));
}
