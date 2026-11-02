"use client";

import React, { useState } from "react";
import { Bell, Check, Clock, ExternalLink } from "lucide-react";
import { cn, formatDate } from "@/lib/utils";
import Link from "next/link";
import { markNotificationAsRead, markAllNotificationsAsRead } from "@/lib/notifications/actions";

interface NotificationItem {
  id: string;
  title: string;
  message: string;
  link?: string | null;
  type: string;
  isRead: boolean;
  createdAt: Date | string;
}

interface NotificationDropdownProps {
  notifications: NotificationItem[];
}

export function NotificationDropdown({ notifications: initialNotifications }: NotificationDropdownProps) {
  const [open, setOpen] = useState(false);
  const [notifications, setNotifications] = useState(initialNotifications);

  const unreadCount = notifications.filter((n) => !n.isRead).length;

  const handleMarkAsRead = async (id: string) => {
    setNotifications((prev) =>
      prev.map((n) => (n.id === id ? { ...n, isRead: true } : n))
    );
    await markNotificationAsRead(id);
  };

  const handleMarkAllRead = async () => {
    setNotifications((prev) => prev.map((n) => ({ ...n, isRead: true })));
    await markAllNotificationsAsRead();
  };

  return (
    <div className="relative">
      <button
        onClick={() => setOpen(!open)}
        className="relative p-1.5 rounded-md text-[#888888] hover:text-[#202020] dark:hover:text-white hover:bg-black/5 dark:hover:bg-white/5 transition-colors"
        title="Notifications"
      >
        <Bell size={17} />
        {unreadCount > 0 && (
          <span className="absolute top-1 right-1 w-2 h-2 rounded-full bg-[#2CCB8F]" />
        )}
      </button>

      {open && (
        <div className="absolute right-0 mt-2 w-80 sm:w-96 bg-white dark:bg-[#1E1E1E] rounded-lg border border-[#EAEAEA] dark:border-[#303030] shadow-xl z-50 overflow-hidden">
          <div className="flex items-center justify-between px-3.5 py-2.5 border-b border-[#EAEAEA] dark:border-[#303030]">
            <div className="flex items-center gap-2">
              <span className="text-xs font-semibold text-[#202020] dark:text-neutral-100">Notifications</span>
              {unreadCount > 0 && (
                <span className="text-[10px] bg-[#2CCB8F]/15 text-[#239B70] px-1.5 py-0.2 rounded font-medium">
                  {unreadCount} new
                </span>
              )}
            </div>
            {unreadCount > 0 && (
              <button
                onClick={handleMarkAllRead}
                className="text-[11px] text-[#888888] hover:text-[#202020] dark:hover:text-white flex items-center gap-1"
              >
                <Check size={12} /> Mark all read
              </button>
            )}
          </div>

          <div className="max-h-80 overflow-y-auto divide-y divide-[#EAEAEA]/60 dark:divide-[#303030]/60">
            {notifications.length === 0 ? (
              <div className="py-8 text-center text-xs text-[#888888]">
                No notifications right now
              </div>
            ) : (
              notifications.map((n) => (
                <div
                  key={n.id}
                  className={cn(
                    "p-3 text-xs transition-colors hover:bg-black/2 dark:hover:bg-white/3 flex items-start gap-2.5",
                    !n.isRead && "bg-emerald-500/4 font-medium"
                  )}
                >
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center justify-between mb-0.5">
                      <span className="font-semibold text-neutral-800 dark:text-neutral-200 truncate">
                        {n.title}
                      </span>
                      <span className="text-[10px] text-[#888888] flex items-center gap-1">
                        <Clock size={10} />
                        {formatDate(n.createdAt, "MMM d")}
                      </span>
                    </div>
                    <p className="text-[#666666] dark:text-[#999999] text-[12px] leading-relaxed line-clamp-2">
                      {n.message}
                    </p>
                    {n.link && (
                      <Link
                        href={n.link}
                        onClick={() => {
                          setOpen(false);
                          if (!n.isRead) handleMarkAsRead(n.id);
                        }}
                        className="inline-flex items-center gap-1 mt-1 text-[11px] text-[#239B70] hover:underline"
                      >
                        View details <ExternalLink size={10} />
                      </Link>
                    )}
                  </div>

                  {!n.isRead && (
                    <button
                      onClick={() => handleMarkAsRead(n.id)}
                      className="text-[#888888] hover:text-emerald-600 p-0.5 rounded"
                      title="Mark as read"
                    >
                      <Check size={13} />
                    </button>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}

