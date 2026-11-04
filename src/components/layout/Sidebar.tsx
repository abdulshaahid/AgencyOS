"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard,
  CheckSquare,
  FolderKanban,
  Building2,
  Calendar,
  Users,
  Network,
  Clock,
  CalendarCheck2,
  BarChart3,
  Settings,
  ChevronLeft,
  ChevronRight,
  LogOut,
  ChevronDown,
  Search,
  Bell,
  ArrowRightLeft,
  Sparkles,
  Command,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { Role } from "@prisma/client";
import { logoutAction, switchDemoAccountAction } from "@/lib/auth/actions";

interface SidebarProps {
  user: {
    id: string;
    name: string;
    email: string;
    role: Role;
    avatar?: string | null;
    employeeProfile?: {
      designation: string;
      employeeId: string;
    } | null;
  };
}

export function Sidebar({ user }: SidebarProps) {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);
  const [showRoleSwitcher, setShowRoleSwitcher] = useState(false);

  const isAdmin = user.role === Role.ADMIN;
  const isManager = user.role === Role.MANAGER;

  const navSections = [
    {
      title: "Navigation",
      items: [
        { name: "Overview", href: "/overview", icon: LayoutDashboard },
        { name: "My Tasks", href: "/my-tasks", icon: CheckSquare },
        { name: "Projects", href: "/projects", icon: FolderKanban },
        { name: "Clients", href: "/clients", icon: Building2 },
        { name: "Calendar", href: "/calendar", icon: Calendar },
      ],
    },
    {
      title: "Organization",
      items: [
        {
          name: "User management",
          href: "/employees",
          icon: Users,
          badge: "11",
        },
        { name: "Departments", href: "/departments", icon: Network },
        { name: "Attendance", href: "/attendance", icon: CalendarCheck2 },
        { name: "Timesheets", href: "/timesheets", icon: Clock },
        ...(isAdmin || isManager
          ? [{ name: "Reports", href: "/reports", icon: BarChart3 }]
          : []),
      ],
    },
    {
      title: "System",
      items: [
        { name: "Settings", href: "/settings", icon: Settings },
      ],
    },
  ];

  const demoAccounts = [
    { name: "Marcus Vance", role: "ADMIN", email: "admin@agencyos.internal", desc: "Full Company Access" },
    { name: "Sarah Chen", role: "MANAGER", email: "sarah.manager@agencyos.internal", desc: "Engineering Lead & Approvals" },
    { name: "Alex Rivera", role: "EMPLOYEE", email: "alex.rivera@agencyos.internal", desc: "Senior Frontend Engineer" },
  ];

  return (
    <aside
      className={cn(
        "relative flex flex-col bg-[#0f0f12] text-[#8e8e93] transition-all duration-200 select-none z-30 h-full border-r border-white/[0.04]",
        collapsed ? "w-16" : "w-64"
      )}
    >
      {/* Top Workspace Header (Mac OS window controls & company selector from Image 4) */}
      <div className="p-4 pb-2 border-b border-white/[0.04]">
        {!collapsed && (
          <div className="flex items-center gap-1.5 mb-3">
            <span className="w-2.5 h-2.5 rounded-full bg-[#ef4444]/80 inline-block" />
            <span className="w-2.5 h-2.5 rounded-full bg-[#f59e0b]/80 inline-block" />
            <span className="w-2.5 h-2.5 rounded-full bg-[#10b981]/80 inline-block" />
          </div>
        )}

        <div className="flex items-center justify-between">
          {!collapsed ? (
            <div className="flex items-center justify-between w-full">
              <button
                onClick={() => setShowRoleSwitcher(!showRoleSwitcher)}
                className="flex items-center gap-2 text-left hover:opacity-80 transition-opacity"
              >
                <div className="w-6 h-6 rounded-md bg-white text-black flex items-center justify-center font-bold text-xs tracking-tight">
                  A
                </div>
                <div className="flex items-center gap-1.5">
                  <span className="font-semibold text-xs text-white tracking-tight">
                    Agency OS
                  </span>
                  <ChevronDown size={13} className="text-[#8e8e93]" />
                </div>
              </button>

              <button
                onClick={() => setCollapsed(true)}
                className="p-1 rounded text-[#71717a] hover:text-white hover:bg-white/[0.04] transition-colors"
                title="Collapse sidebar"
              >
                <ChevronLeft size={14} />
              </button>
            </div>
          ) : (
            <div className="w-full flex justify-center">
              <button
                onClick={() => setCollapsed(false)}
                className="w-7 h-7 rounded-md bg-white text-black flex items-center justify-center font-bold text-xs"
                title="Expand sidebar"
              >
                A
              </button>
            </div>
          )}
        </div>

        {/* Quick actions search pill (from Image 4) */}
        {!collapsed && (
          <div className="mt-3">
            <Link
              href="/overview"
              className="flex items-center justify-between px-2.5 py-1.5 rounded-lg bg-[#141416] hover:bg-[#18181b] border border-white/[0.04] text-[11px] text-[#71717a] transition-colors group"
            >
              <div className="flex items-center gap-2">
                <Search size={12} className="text-[#71717a] group-hover:text-white" />
                <span>Quick actions</span>
              </div>
              <div className="flex items-center gap-1">
                <span className="px-1 py-0.2 rounded bg-white/[0.06] text-[9px] font-mono text-[#a1a1aa]">
                  ⌘K
                </span>
              </div>
            </Link>
          </div>
        )}
      </div>

      {/* Navigation Sections */}
      <div className="flex-1 overflow-y-auto px-3 py-3 space-y-5">
        {navSections.map((section) => (
          <div key={section.title}>
            {!collapsed && (
              <div className="px-2.5 mb-1 text-[10px] font-semibold uppercase tracking-wider text-[#52525b]">
                {section.title}
              </div>
            )}
            <nav className="space-y-0.5">
              {section.items.map((item: any) => {
                const active =
                  pathname === item.href ||
                  (item.href !== "/overview" && pathname.startsWith(item.href));
                const Icon = item.icon;

                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    className={cn(
                      "flex items-center justify-between px-2.5 py-1.5 rounded-lg text-xs transition-colors",
                      active
                        ? "bg-[#222226] text-white font-medium"
                        : "text-[#8e8e93] hover:text-white hover:bg-white/[0.03]",
                      collapsed && "justify-center px-0 py-2"
                    )}
                    title={collapsed ? item.name : undefined}
                  >
                    <div className="flex items-center gap-2.5">
                      <Icon
                        size={15}
                        className={active ? "text-white" : "text-[#71717a]"}
                      />
                      {!collapsed && <span>{item.name}</span>}
                    </div>

                    {!collapsed && item.badge && (
                      <span className="text-[10px] font-mono px-1.5 py-0.2 rounded-full bg-white/[0.06] text-[#a1a1aa]">
                        {item.badge}
                      </span>
                    )}
                  </Link>
                );
              })}
            </nav>
          </div>
        ))}
      </div>

      {/* Role Switcher Popover */}
      {showRoleSwitcher && !collapsed && (
        <div className="absolute bottom-20 left-3 right-3 bg-[#18181b] rounded-xl border border-white/[0.08] shadow-2xl p-2.5 z-50 text-xs">
          <div className="flex items-center justify-between pb-2 mb-2 border-b border-white/[0.06]">
            <span className="font-semibold text-white">Switch Test Role</span>
            <button
              onClick={() => setShowRoleSwitcher(false)}
              className="text-[#71717a] hover:text-white"
            >
              ✕
            </button>
          </div>
          <div className="space-y-1">
            {demoAccounts.map((acc) => (
              <button
                key={acc.email}
                onClick={async () => {
                  setShowRoleSwitcher(false);
                  await switchDemoAccountAction(acc.email);
                }}
                className={cn(
                  "w-full text-left px-2.5 py-1.5 rounded-lg flex items-center justify-between transition-colors",
                  user.email === acc.email
                    ? "bg-[#34d399]/10 text-[#34d399] font-medium"
                    : "hover:bg-white/[0.04] text-[#a1a1aa]"
                )}
              >
                <div>
                  <div className="font-medium text-[11px] text-white">{acc.name}</div>
                  <div className="text-[10px] text-[#71717a]">{acc.desc}</div>
                </div>
                <span className="text-[9px] font-mono uppercase px-1.5 py-0.5 rounded bg-white/[0.06] text-[#a1a1aa]">
                  {acc.role}
                </span>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Sidebar Footer with User Details (from Image 1 & 4) */}
      <div className="p-3 border-t border-white/[0.04]">
        {!collapsed ? (
          <div className="flex items-center justify-between p-1.5 rounded-lg hover:bg-white/[0.03] transition-colors">
            <button
              onClick={() => setShowRoleSwitcher(!showRoleSwitcher)}
              className="flex items-center gap-2.5 min-w-0 text-left"
            >
              <div className="w-7 h-7 rounded-full overflow-hidden bg-[#222226] flex items-center justify-center font-bold text-xs text-white flex-shrink-0">
                {user.avatar ? (
                  <img src={user.avatar} alt={user.name} className="w-full h-full object-cover" />
                ) : (
                  user.name.charAt(0)
                )}
              </div>
              <div className="min-w-0">
                <div className="text-xs font-medium text-white truncate">
                  {user.name}
                </div>
                <div className="text-[10px] text-[#71717a] truncate font-mono">
                  {user.email}
                </div>
              </div>
            </button>

            <div className="flex items-center gap-1">
              <button
                onClick={() => setShowRoleSwitcher(!showRoleSwitcher)}
                className="p-1 rounded text-[#71717a] hover:text-white transition-colors"
                title="Switch persona"
              >
                <ArrowRightLeft size={13} />
              </button>
              <form action={logoutAction}>
                <button
                  type="submit"
                  className="p-1 rounded text-[#71717a] hover:text-rose-400 transition-colors"
                  title="Logout"
                >
                  <LogOut size={13} />
                </button>
              </form>
            </div>
          </div>
        ) : (
          <div className="flex flex-col items-center gap-2">
            <button
              onClick={() => setShowRoleSwitcher(!showRoleSwitcher)}
              className="w-7 h-7 rounded-full bg-[#222226] text-white flex items-center justify-center text-xs font-bold"
            >
              {user.name.charAt(0)}
            </button>
            <form action={logoutAction}>
              <button
                type="submit"
                className="text-[#71717a] hover:text-rose-400"
                title="Logout"
              >
                <LogOut size={14} />
              </button>
            </form>
          </div>
        )}
      </div>
    </aside>
  );
}
