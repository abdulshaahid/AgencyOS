"use client";

import React, { useState } from "react";
import { usePathname } from "next/navigation";
import Link from "next/link";
import {
  Menu,
  Search,
  Plus,
  ChevronRight,
  Sun,
  Moon,
  Sparkles,
} from "lucide-react";
import { NotificationDropdown } from "./NotificationDropdown";
import { Role } from "@prisma/client";

interface WorkspaceHeaderProps {
  user: {
    id: string;
    name: string;
    email: string;
    role: Role;
    avatar?: string | null;
  };
  notifications: any[];
  onOpenMobileNav?: () => void;
  onOpenCreateTask?: () => void;
}

export function WorkspaceHeader({
  user,
  notifications,
  onOpenMobileNav,
  onOpenCreateTask,
}: WorkspaceHeaderProps) {
  const pathname = usePathname();
  const [darkMode, setDarkMode] = useState(false);

  const toggleDarkMode = () => {
    document.documentElement.classList.toggle("dark");
    setDarkMode(!darkMode);
  };

  // Build breadcrumbs
  const pathParts = pathname.split("/").filter(Boolean);
  const breadcrumbs = pathParts.map((part, index) => {
    const href = "/" + pathParts.slice(0, index + 1).join("/");
    const label = part
      .replace(/-/g, " ")
      .replace(/\b\w/g, (char) => char.toUpperCase());
    return { href, label };
  });

  return (
    <header className="h-14 border-b border-[#EAEAEA] dark:border-[#303030] bg-[#FFFFFF] dark:bg-[#191919] px-4 md:px-6 flex items-center justify-between z-20">
      {/* Left: Mobile Menu & Breadcrumbs */}
      <div className="flex items-center gap-3">
        <button
          onClick={onOpenMobileNav}
          className="md:hidden p-1.5 rounded text-[#888888] hover:text-[#202020] dark:hover:text-white hover:bg-black/5 dark:hover:bg-white/5"
        >
          <Menu size={18} />
        </button>

        <nav className="flex items-center gap-1.5 text-xs text-[#888888]">
          <Link
            href="/overview"
            className="hover:text-[#202020] dark:hover:text-white transition-colors font-medium"
          >
            Agency OS
          </Link>
          {breadcrumbs.map((crumb, idx) => (
            <React.Fragment key={crumb.href}>
              <ChevronRight size={12} className="text-[#CCCCCC] dark:text-[#505050]" />
              <Link
                href={crumb.href}
                className={
                  idx === breadcrumbs.length - 1
                    ? "text-[#202020] dark:text-neutral-100 font-semibold"
                    : "hover:text-[#202020] dark:hover:text-white transition-colors"
                }
              >
                {crumb.label}
              </Link>
            </React.Fragment>
          ))}
        </nav>
      </div>

      {/* Right: Actions, Theme, Notifications */}
      <div className="flex items-center gap-2 sm:gap-3">
        {/* Quick Add Task button */}
        {onOpenCreateTask && (
          <button
            onClick={onOpenCreateTask}
            className="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1 text-xs font-medium bg-[#202020] text-white dark:bg-white dark:text-[#202020] rounded-md hover:bg-neutral-800 dark:hover:bg-neutral-200 transition-colors shadow-xs"
          >
            <Plus size={13} />
            <span>New Task</span>
          </button>
        )}

        {/* Notifications */}
        <NotificationDropdown notifications={notifications} />

        {/* Dark Mode toggle */}
        <button
          onClick={toggleDarkMode}
          className="p-1.5 rounded-md text-[#888888] hover:text-[#202020] dark:hover:text-white hover:bg-black/5 dark:hover:bg-white/5 transition-colors"
          title="Toggle color theme"
        >
          {darkMode ? <Sun size={16} /> : <Moon size={16} />}
        </button>
      </div>
    </header>
  );
}

