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
  Sparkles,
  ArrowRightLeft,
  ShieldAlert,
  UserCheck,
  Briefcase,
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
  const isEmployee = user.role === Role.EMPLOYEE;

  const workspaceNav = [
    { name: "Overview", href: "/overview", icon: LayoutDashboard },
    { name: "My Tasks", href: "/my-tasks", icon: CheckSquare },
    { name: "Projects", href: "/projects", icon: FolderKanban },
    { name: "Clients", href: "/clients", icon: Building2 },
    { name: "Calendar", href: "/calendar", icon: Calendar },
  ];

  const organizationNav = [
    ...(isAdmin || isManager
      ? [{ name: "Employees", href: "/employees", icon: Users }]
      : [{ name: "Team Directory", href: "/employees", icon: Users }]),
    { name: "Departments", href: "/departments", icon: Network },
    { name: "Attendance", href: "/attendance", icon: CalendarCheck2 },
    { name: "Timesheets", href: "/timesheets", icon: Clock },
    ...(isAdmin || isManager
      ? [{ name: "Reports", href: "/reports", icon: BarChart3 }]
      : []),
  ];

  const settingsNav = [
    { name: "Settings", href: "/settings", icon: Settings },
  ];

  const demoAccounts = [
    { name: "Marcus Vance", role: "ADMIN", email: "admin@agencyos.internal", desc: "Full Access" },
    { name: "Sarah Chen", role: "MANAGER", email: "sarah.manager@agencyos.internal", desc: "Head of Engineering" },
    { name: "Alex Rivera", role: "EMPLOYEE", email: "alex.rivera@agencyos.internal", desc: "Senior Frontend Eng" },
  ];

  return (
    <aside
      className={cn(
        "relative flex flex-col border-r border-[#EAEAEA] dark:border-[#303030] bg-[#FAFAF9] dark:bg-[#171717] transition-all duration-200 select-none z-30",
        collapsed ? "w-16" : "w-64"
      )}
    >
      {/* Sidebar Header / Brand */}
      <div className="flex items-center justify-between h-14 px-4 border-b border-[#EAEAEA]/80 dark:border-[#303030]/80">
        {!collapsed && (
          <Link href="/overview" className="flex items-center gap-2.5">
            <div className="w-7 h-7 rounded-lg bg-[#202020] dark:bg-white text-white dark:text-[#202020] flex items-center justify-center font-bold text-sm tracking-tight shadow-xs">
              A
            </div>
            <div className="flex flex-col">
              <span className="font-semibold text-sm tracking-tight text-[#202020] dark:text-neutral-100">
                Agency OS
              </span>
              <span className="text-[10px] text-[#888888] font-mono tracking-wider uppercase">
                Operations Hub
              </span>
            </div>
          </Link>
        )}

        {collapsed && (
          <Link href="/overview" className="mx-auto">
            <div className="w-7 h-7 rounded-lg bg-[#202020] dark:bg-white text-white dark:text-[#202020] flex items-center justify-center font-bold text-sm shadow-xs">
              A
            </div>
          </Link>
        )}

        <button
          onClick={() => setCollapsed(!collapsed)}
          className="hidden md:flex items-center justify-center w-6 h-6 rounded-md text-[#888888] hover:text-[#202020] dark:hover:text-white hover:bg-black/5 dark:hover:bg-white/5 transition-colors"
          title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
        >
          {collapsed ? <ChevronRight size={14} /> : <ChevronLeft size={14} />}
        </button>
      </div>

      {/* Navigation Links */}
      <div className="flex-1 overflow-y-auto px-3 py-4 space-y-6">
        {/* Workspace section */}
        <div>
          {!collapsed && (
            <div className="px-2 mb-1.5 text-[11px] font-medium uppercase tracking-wider text-[#888888]">
              Workspace
            </div>
          )}
          <nav className="space-y-0.5">
            {workspaceNav.map((item) => {
              const active = pathname === item.href || (item.href !== "/overview" && pathname.startsWith(item.href));
              const Icon = item.icon;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "flex items-center gap-2.5 px-2.5 py-1.5 rounded-md text-[13px] font-medium transition-colors",
                    active
                      ? "bg-black/8 text-[#202020] font-semibold dark:bg-white/10 dark:text-white"
                      : "text-[#555555] dark:text-[#AAAAAA] hover:bg-black/4 dark:hover:bg-white/5 hover:text-[#202020] dark:hover:text-white",
                    collapsed && "justify-center px-0 py-2"
                  )}
                  title={collapsed ? item.name : undefined}
                >
                  <Icon size={16} className={cn(active ? "text-[#202020] dark:text-white" : "text-[#888888]")} />
                  {!collapsed && <span>{item.name}</span>}
                </Link>
              );
            })}
          </nav>
        </div>

        {/* Organization section */}
        <div>
          {!collapsed && (
            <div className="px-2 mb-1.5 text-[11px] font-medium uppercase tracking-wider text-[#888888]">
              Organization
            </div>
          )}
          <nav className="space-y-0.5">
            {organizationNav.map((item) => {
              const active = pathname.startsWith(item.href);
              const Icon = item.icon;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "flex items-center gap-2.5 px-2.5 py-1.5 rounded-md text-[13px] font-medium transition-colors",
                    active
                      ? "bg-black/8 text-[#202020] font-semibold dark:bg-white/10 dark:text-white"
                      : "text-[#555555] dark:text-[#AAAAAA] hover:bg-black/4 dark:hover:bg-white/5 hover:text-[#202020] dark:hover:text-white",
                    collapsed && "justify-center px-0 py-2"
                  )}
                  title={collapsed ? item.name : undefined}
                >
                  <Icon size={16} className={cn(active ? "text-[#202020] dark:text-white" : "text-[#888888]")} />
                  {!collapsed && <span>{item.name}</span>}
                </Link>
              );
            })}
          </nav>
        </div>

        {/* Settings section */}
        <div>
          {!collapsed && (
            <div className="px-2 mb-1.5 text-[11px] font-medium uppercase tracking-wider text-[#888888]">
              Settings
            </div>
          )}
          <nav className="space-y-0.5">
            {settingsNav.map((item) => {
              const active = pathname.startsWith(item.href);
              const Icon = item.icon;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "flex items-center gap-2.5 px-2.5 py-1.5 rounded-md text-[13px] font-medium transition-colors",
                    active
                      ? "bg-black/8 text-[#202020] font-semibold dark:bg-white/10 dark:text-white"
                      : "text-[#555555] dark:text-[#AAAAAA] hover:bg-black/4 dark:hover:bg-white/5 hover:text-[#202020] dark:hover:text-white",
                    collapsed && "justify-center px-0 py-2"
                  )}
                  title={collapsed ? item.name : undefined}
                >
                  <Icon size={16} className={cn(active ? "text-[#202020] dark:text-white" : "text-[#888888]")} />
                  {!collapsed && <span>{item.name}</span>}
                </Link>
              );
            })}
          </nav>
        </div>
      </div>

      {/* Role Switcher Popover */}
      {showRoleSwitcher && !collapsed && (
        <div className="absolute bottom-20 left-3 right-3 bg-white dark:bg-[#202020] border border-[#EAEAEA] dark:border-[#303030] rounded-lg shadow-lg p-2.5 z-50 text-xs">
          <div className="flex items-center justify-between pb-2 mb-2 border-b border-[#EAEAEA] dark:border-[#303030]">
            <span className="font-semibold text-neutral-800 dark:text-neutral-200">Switch Test Role</span>
            <button
              onClick={() => setShowRoleSwitcher(false)}
              className="text-[#888888] hover:text-[#202020] dark:hover:text-white"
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
                  "w-full text-left px-2 py-1.5 rounded flex items-center justify-between transition-colors",
                  user.email === acc.email
                    ? "bg-[#2CCB8F]/10 text-[#239B70] font-medium"
                    : "hover:bg-black/5 dark:hover:bg-white/5 text-neutral-700 dark:text-neutral-300"
                )}
              >
                <div>
                  <div className="font-medium text-[12px]">{acc.name}</div>
                  <div className="text-[10px] text-[#888888]">{acc.desc}</div>
                </div>
                <span className="text-[10px] font-mono uppercase px-1.5 py-0.5 rounded bg-black/5 dark:bg-white/10">
                  {acc.role}
                </span>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Sidebar Footer with User Details & Quick Role Toggle */}
      <div className="p-3 border-t border-[#EAEAEA]/80 dark:border-[#303030]/80">
        {!collapsed ? (
          <div className="flex flex-col gap-2">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2.5 min-w-0">
                <div className="w-8 h-8 rounded-full bg-neutral-200 dark:bg-neutral-800 overflow-hidden flex-shrink-0 flex items-center justify-center text-xs font-semibold">
                  {user.avatar ? (
                    <img src={user.avatar} alt={user.name} className="w-full h-full object-cover" />
                  ) : (
                    user.name.charAt(0)
                  )}
                </div>
                <div className="min-w-0 flex-1">
                  <div className="text-[13px] font-medium text-[#202020] dark:text-neutral-100 truncate">
                    {user.name}
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span
                      className={cn(
                        "inline-block px-1.5 py-0.2 text-[9px] font-semibold tracking-wider uppercase rounded",
                        isAdmin && "bg-purple-100 text-purple-700 dark:bg-purple-950/60 dark:text-purple-300",
                        isManager && "bg-blue-100 text-blue-700 dark:bg-blue-950/60 dark:text-blue-300",
                        isEmployee && "bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300"
                      )}
                    >
                      {user.role}
                    </span>
                    <span className="text-[10px] text-[#888888] truncate font-mono">
                      {user.employeeProfile?.employeeId || ""}
                    </span>
                  </div>
                </div>
              </div>

              <div className="flex items-center gap-1">
                <button
                  onClick={() => setShowRoleSwitcher(!showRoleSwitcher)}
                  className="p-1 rounded text-[#888888] hover:text-[#202020] dark:hover:text-white hover:bg-black/5 dark:hover:bg-white/5 transition-colors"
                  title="Switch Demo Role"
                >
                  <ArrowRightLeft size={14} />
                </button>
                <form action={logoutAction}>
                  <button
                    type="submit"
                    className="p-1 rounded text-[#888888] hover:text-red-600 hover:bg-red-50 dark:hover:bg-red-950/30 transition-colors"
                    title="Sign Out"
                  >
                    <LogOut size={14} />
                  </button>
                </form>
              </div>
            </div>
          </div>
        ) : (
          <div className="flex flex-col items-center gap-2">
            <button
              onClick={() => setShowRoleSwitcher(!showRoleSwitcher)}
              className="w-8 h-8 rounded-full bg-neutral-200 dark:bg-neutral-800 overflow-hidden flex items-center justify-center text-xs font-semibold"
              title={`${user.name} (${user.role})`}
            >
              {user.avatar ? (
                <img src={user.avatar} alt={user.name} className="w-full h-full object-cover" />
              ) : (
                user.name.charAt(0)
              )}
            </button>
            <form action={logoutAction}>
              <button
                type="submit"
                className="p-1 text-[#888888] hover:text-red-600 transition-colors"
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

