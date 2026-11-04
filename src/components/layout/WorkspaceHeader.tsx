"use client";

import React from "react";
import { usePathname } from "next/navigation";
import Link from "next/link";
import {
  Menu,
  ChevronRight,
  Plus,
  Search,
  Bell,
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

  // Build clean breadcrumbs (as in Image 4: "Ventures / User management")
  const pathParts = pathname.split("/").filter(Boolean);
  const breadcrumbs = pathParts.map((part, index) => {
    const href = "/" + pathParts.slice(0, index + 1).join("/");
    const label = part
      .replace(/-/g, " ")
      .replace(/\b\w/g, (char) => char.toUpperCase());
    return { href, label };
  });

  return (
    <header className="h-13 bg-[#0c0c0e] px-4 md:px-7 flex items-center justify-between z-20 border-b border-white/[0.04]">
      {/* Left: Mobile Menu & Breadcrumbs */}
      <div className="flex items-center gap-3">
        <button
          onClick={onOpenMobileNav}
          className="md:hidden p-1.5 rounded-lg text-[#71717a] hover:text-white hover:bg-white/[0.04]"
        >
          <Menu size={17} />
        </button>

        <nav className="flex items-center gap-1.5 text-xs text-[#71717a]">
          <Link
            href="/overview"
            className="hover:text-white transition-colors font-medium text-[#8e8e93]"
          >
            Agency OS
          </Link>
          {breadcrumbs.map((crumb, idx) => (
            <React.Fragment key={crumb.href}>
              <span className="text-[#3f3f46]">/</span>
              <Link
                href={crumb.href}
                className={
                  idx === breadcrumbs.length - 1
                    ? "text-white font-medium"
                    : "hover:text-white transition-colors text-[#8e8e93]"
                }
              >
                {crumb.label}
              </Link>
            </React.Fragment>
          ))}
        </nav>
      </div>

      {/* Right: Actions, Notifications */}
      <div className="flex items-center gap-3">
        {onOpenCreateTask && (
          <button
            onClick={onOpenCreateTask}
            className="hidden sm:inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-white text-black rounded-lg hover:bg-neutral-200 transition-colors shadow-xs"
          >
            <Plus size={13} />
            <span>New Task</span>
          </button>
        )}

        <NotificationDropdown notifications={notifications} />
      </div>
    </header>
  );
}
