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
        className="relative p-2 rounded-lg text-[#8e8e93] hover:text-white hover:bg-white/[0.04] transition-colors"
        title="Notifications"
      >
        <Bell size={16} />
        {unreadCount > 0 && (
          <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-[#34d399]" />
        )}
      </button>

      {open && (
        <div className="absolute right-0 mt-2 w-80 sm:w-96 bg-[#18181b] rounded-xl border border-white/[0.08] shadow-2xl z-50 overflow-hidden text-xs">
          <div className="flex items-center justify-between px-4 py-3 border-b border-white/[0.06]">
            <div className="flex items-center gap-2">
              <span className="font-semibold text-white">Notifications</span>
              {unreadCount > 0 && (
                <span className="text-[10px] bg-[#34d399]/15 text-[#34d399] px-2 py-0.5 rounded-full font-medium">
                  {unreadCount} new
                </span>
              )}
            </div>
            {unreadCount > 0 && (
              <button
                onClick={handleMarkAllRead}
                className="text-[11px] text-[#71717a] hover:text-white flex items-center gap-1"
              >
                <Check size={12} /> Mark all read
              </button>
            )}
          </div>

          <div className="max-h-80 overflow-y-auto divide-y divide-white/[0.04]">
            {notifications.length === 0 ? (
              <div className="py-8 text-center text-xs text-[#71717a]">
                No notifications right now
              </div>
            ) : (
              notifications.map((n) => (
                <div
                  key={n.id}
                  className={cn(
                    "p-3.5 text-xs transition-colors hover:bg-white/[0.02] flex items-start gap-2.5",
                    !n.isRead && "bg-white/[0.02]"
                  )}
                >
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center justify-between mb-1">
                      <span className="font-semibold text-white truncate">
                        {n.title}
                      </span>
                      <span className="text-[10px] text-[#71717a] flex items-center gap-1 font-mono">
                        <Clock size={10} />
                        {formatDate(n.createdAt, "MMM d")}
                      </span>
                    </div>
                    <p className="text-[#a1a1aa] text-[12px] leading-relaxed line-clamp-2">
                      {n.message}
                    </p>
                    {n.link && (
                      <Link
                        href={n.link}
                        onClick={() => {
                          setOpen(false);
                          if (!n.isRead) handleMarkAsRead(n.id);
                        }}
                        className="inline-flex items-center gap-1 mt-1 text-[11px] text-[#34d399] hover:underline"
                      >
                        View details <ExternalLink size={10} />
                      </Link>
                    )}
                  </div>

                  {!n.isRead && (
                    <button
                      onClick={() => handleMarkAsRead(n.id)}
                      className="text-[#71717a] hover:text-[#34d399] p-1 rounded"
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
