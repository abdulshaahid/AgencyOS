"use client";

import React, { useState } from "react";
import { User, Shield, Bell, Moon, Sun, Database, ArrowRightLeft, Check, Sparkles } from "lucide-react";
import { switchDemoAccountAction } from "@/lib/auth/actions";
import { Role } from "@prisma/client";

interface SettingsViewProps {
  user: any;
}

export function SettingsView({ user }: SettingsViewProps) {
  const [copied, setCopied] = useState(false);
  const [switching, setSwitching] = useState(false);

  const demoAccounts = [
    { name: "Marcus Vance", role: "ADMIN", email: "admin@agencyos.internal", desc: "Administrator — Full Company Access" },
    { name: "Sarah Chen", role: "MANAGER", email: "sarah.manager@agencyos.internal", desc: "Engineering Manager — Team Scope & Approvals" },
    { name: "Alex Rivera", role: "EMPLOYEE", email: "alex.rivera@agencyos.internal", desc: "Senior Frontend Engineer — Tasks, Logs & Attendance" },
  ];

  const handleSwitch = async (email: string) => {
    setSwitching(true);
    await switchDemoAccountAction(email);
  };

  return (
    <div className="space-y-8 max-w-4xl">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#202020] dark:text-neutral-100">
          Workspace Settings
        </h1>
        <p className="text-xs text-[#888888] mt-1">
          Manage your personal profile, company operations configuration, and active roles.
        </p>
      </div>

      {/* Profile Card */}
      <div className="p-6 rounded-xl border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] space-y-4">
        <h2 className="text-sm font-semibold text-[#202020] dark:text-neutral-100 flex items-center gap-2">
          <User size={15} />
          <span>My Account & Role</span>
        </h2>

        <div className="flex items-center gap-4 pt-2">
          <div className="w-14 h-14 rounded-full overflow-hidden bg-neutral-200 dark:bg-neutral-800 flex items-center justify-center font-bold text-lg">
            {user.avatar ? (
              <img src={user.avatar} alt={user.name} className="w-full h-full object-cover" />
            ) : (
              user.name.charAt(0)
            )}
          </div>
          <div>
            <div className="font-semibold text-sm text-neutral-800 dark:text-neutral-100">
              {user.name}
            </div>
            <div className="text-xs text-[#888888]">{user.email}</div>
            <div className="flex items-center gap-2 mt-1">
              <span className="text-[10px] uppercase font-mono px-2 py-0.5 rounded bg-purple-50 text-purple-700 dark:bg-purple-950/60 dark:text-purple-300 font-semibold">
                {user.role}
              </span>
              <span className="text-xs text-[#888888] font-mono">
                {user.employeeProfile?.employeeId || "SYS-ADMIN"}
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* 1-Click Role Switcher */}
      <div className="p-6 rounded-xl border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] space-y-4">
        <div>
          <h2 className="text-sm font-semibold text-[#202020] dark:text-neutral-100 flex items-center gap-2">
            <ArrowRightLeft size={15} className="text-[#2CCB8F]" />
            <span>Interactive Role Simulation</span>
          </h2>
          <p className="text-xs text-[#888888] mt-0.5">
            Switch between Administrator, Manager, and Employee seamlessly to test role-based permissions and interface views.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 pt-2">
          {demoAccounts.map((acc) => {
            const isCurrent = user.email === acc.email;
            return (
              <div
                key={acc.email}
                className={`p-3.5 rounded-lg border text-xs flex flex-col justify-between transition-all ${
                  isCurrent
                    ? "border-[#2CCB8F] bg-[#2CCB8F]/5 ring-1 ring-[#2CCB8F]/30"
                    : "border-[#EAEAEA] dark:border-[#303030] bg-[#FAFAF9] dark:bg-[#181818]"
                }`}
              >
                <div>
                  <div className="flex items-center justify-between mb-1">
                    <span className="font-semibold text-neutral-800 dark:text-neutral-200">
                      {acc.name}
                    </span>
                    <span className="text-[9px] uppercase font-mono px-1.5 py-0.2 rounded bg-black/5 dark:bg-white/10 font-bold">
                      {acc.role}
                    </span>
                  </div>
                  <p className="text-[11px] text-[#666666] dark:text-[#999999] leading-relaxed">
                    {acc.desc}
                  </p>
                </div>

                <div className="mt-4 pt-2 border-t border-[#EAEAEA]/80 dark:border-[#303030]/80">
                  {isCurrent ? (
                    <span className="text-[11px] text-[#239B70] font-semibold flex items-center gap-1">
                      <Check size={12} /> Active Role
                    </span>
                  ) : (
                    <button
                      disabled={switching}
                      onClick={() => handleSwitch(acc.email)}
                      className="w-full py-1 text-center rounded bg-[#202020] dark:bg-white text-white dark:text-[#202020] font-medium hover:opacity-90 transition-opacity disabled:opacity-50"
                    >
                      Switch to {acc.role}
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Database & Infrastructure Diagnostics */}
      <div className="p-6 rounded-xl border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] space-y-3">
        <h2 className="text-sm font-semibold text-[#202020] dark:text-neutral-100 flex items-center gap-2">
          <Database size={15} />
          <span>System & Database Status</span>
        </h2>
        <div className="text-xs divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
          <div className="py-2.5 flex justify-between items-center">
            <span className="text-[#888888]">Database Provider</span>
            <span className="font-mono text-emerald-600 font-semibold">PostgreSQL (Prisma ORM)</span>
          </div>
          <div className="py-2.5 flex justify-between items-center">
            <span className="text-[#888888]">Connection Host</span>
            <span className="font-mono text-neutral-800 dark:text-neutral-200">localhost:5435/agencyos</span>
          </div>
          <div className="py-2.5 flex justify-between items-center">
            <span className="text-[#888888]">Session Mechanism</span>
            <span className="font-mono text-neutral-800 dark:text-neutral-200">Jose JWT + HttpOnly Cookie (SameSite: lax)</span>
          </div>
          <div className="py-2.5 flex justify-between items-center">
            <span className="text-[#888888]">Application Version</span>
            <span className="font-mono text-neutral-800 dark:text-neutral-200">Agency OS v1.0.0 (Production)</span>
          </div>
        </div>
      </div>
    </div>
  );
}
