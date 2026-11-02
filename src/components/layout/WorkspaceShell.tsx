"use client";

import React, { useState } from "react";
import { Sidebar } from "./Sidebar";
import { WorkspaceHeader } from "./WorkspaceHeader";
import { Role } from "@prisma/client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard,
  CheckSquare,
  FolderKanban,
  Building2,
  CalendarCheck2,
  Clock,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";

interface WorkspaceShellProps {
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
  notifications: any[];
  children: React.ReactNode;
}

export function WorkspaceShell({ user, notifications, children }: WorkspaceShellProps) {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const pathname = usePathname();

  const mobileNavItems = [
    { name: "Overview", href: "/overview", icon: LayoutDashboard },
    { name: "Tasks", href: "/my-tasks", icon: CheckSquare },
    { name: "Projects", href: "/projects", icon: FolderKanban },
    { name: "Attendance", href: "/attendance", icon: CalendarCheck2 },
    { name: "Timesheets", href: "/timesheets", icon: Clock },
  ];

  return (
    <div className="flex h-screen w-full bg-[#FFFFFF] dark:bg-[#191919] overflow-hidden text-[#202020] dark:text-[#EDEDED]">
      {/* Desktop Persistent Sidebar */}
      <div className="hidden md:flex flex-shrink-0 h-full">
        <Sidebar user={user} />
      </div>

      {/* Mobile Slide-in Drawer */}
      {mobileNavOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div
            className="fixed inset-0 bg-black/40 backdrop-blur-xs transition-opacity"
            onClick={() => setMobileNavOpen(false)}
          />
          <div className="relative flex flex-col w-72 max-w-[80vw] h-full bg-[#FAFAF9] dark:bg-[#171717] z-50 shadow-2xl">
            <div className="absolute top-3 right-3">
              <button
                onClick={() => setMobileNavOpen(false)}
                className="p-1.5 rounded-md text-[#888888] hover:text-[#202020] dark:hover:text-white"
              >
                <X size={18} />
              </button>
            </div>
            <Sidebar user={user} />
          </div>
        </div>
      )}

      {/* Main Workspace Frame */}
      <div className="flex flex-col flex-1 min-w-0 h-full overflow-hidden">
        <WorkspaceHeader
          user={user}
          notifications={notifications}
          onOpenMobileNav={() => setMobileNavOpen(true)}
        />

        <main className="flex-1 overflow-y-auto px-4 py-6 md:px-8 md:py-8 pb-20 md:pb-8">
          <div className="max-w-7xl mx-auto">{children}</div>
        </main>

        {/* Mobile Bottom Navigation Bar */}
        <div className="md:hidden fixed bottom-0 left-0 right-0 h-14 bg-white/95 dark:bg-[#191919]/95 backdrop-blur-md border-t border-[#EAEAEA] dark:border-[#303030] flex items-center justify-around z-30 px-2">
          {mobileNavItems.map((item) => {
            const active = pathname === item.href || (item.href !== "/overview" && pathname.startsWith(item.href));
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "flex flex-col items-center justify-center gap-1 w-14 py-1 text-[10px] font-medium transition-colors",
                  active
                    ? "text-[#202020] dark:text-white font-semibold"
                    : "text-[#888888] hover:text-[#202020] dark:hover:text-white"
                )}
              >
                <Icon size={18} className={active ? "text-[#2CCB8F]" : ""} />
                <span>{item.name}</span>
              </Link>
            );
          })}
        </div>
      </div>
    </div>
  );
}

