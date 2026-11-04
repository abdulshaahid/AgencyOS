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
    { name: "Marcus Vance", role: "ADMIN", email: "admin@agencyos.internal", desc: "Administrator — Full Company Access & Configuration" },
    { name: "Sarah Chen", role: "MANAGER", email: "sarah.manager@agencyos.internal", desc: "Engineering Manager — Team Scope, Approvals & Timesheets" },
    { name: "Alex Rivera", role: "EMPLOYEE", email: "alex.rivera@agencyos.internal", desc: "Senior Frontend Engineer — Tasks, Logs & Attendance" },
  ];

  const handleSwitch = async (email: string) => {
    setSwitching(true);
    await switchDemoAccountAction(email);
  };

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-white">
          Workspace Settings
        </h1>
        <p className="text-xs text-zinc-400 mt-1">
          Manage your personal profile, company operations configuration, and active roles.
        </p>
      </div>

      {/* Profile Card */}
      <div className="p-6 rounded-2xl bg-[#141416] border border-white/[0.04] space-y-4">
        <h2 className="text-sm font-semibold text-white flex items-center gap-2">
          <User size={15} className="text-zinc-400" />
          <span>My Account & Active Profile</span>
        </h2>

        <div className="flex items-center gap-4 pt-2">
          <div className="w-14 h-14 rounded-full overflow-hidden bg-zinc-800 border border-white/[0.08] flex items-center justify-center font-bold text-lg text-white">
            {user.avatar ? (
              <img src={user.avatar} alt={user.name} className="w-full h-full object-cover" />
            ) : (
              user.name.charAt(0)
            )}
          </div>
          <div>
            <div className="font-semibold text-sm text-white">
              {user.name}
            </div>
            <div className="text-xs text-zinc-400 font-mono mt-0.5">{user.email}</div>
            <div className="flex items-center gap-2 mt-2">
              <span className="text-[10px] uppercase font-mono px-2 py-0.5 rounded bg-white/[0.06] text-emerald-400 font-medium">
                {user.role}
              </span>
              <span className="text-xs text-zinc-500 font-mono">
                {user.employeeProfile?.employeeId || "SYS-ADMIN"}
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* 1-Click Role Switcher */}
      <div className="p-6 rounded-2xl bg-[#141416] border border-white/[0.04] space-y-4">
        <div>
          <h2 className="text-sm font-semibold text-white flex items-center gap-2">
            <ArrowRightLeft size={15} className="text-emerald-400" />
            <span>Interactive Role Simulation</span>
          </h2>
          <p className="text-xs text-zinc-400 mt-1">
            Switch between Administrator, Manager, and Employee seamlessly to test role-based permissions and interface views.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3.5 pt-2">
          {demoAccounts.map((acc) => {
            const isCurrent = user.email === acc.email;
            return (
              <div
                key={acc.email}
                className={`p-4 rounded-xl border text-xs flex flex-col justify-between transition-all ${
                  isCurrent
                    ? "border-emerald-500/30 bg-[#161619] ring-1 ring-emerald-500/20"
                    : "border-white/[0.04] bg-[#111113] hover:bg-[#161619]"
                }`}
              >
                <div>
                  <div className="flex items-center justify-between mb-1.5">
                    <span className="font-semibold text-white">
                      {acc.name}
                    </span>
                    <span className="text-[9px] uppercase font-mono px-1.5 py-0.5 rounded bg-white/[0.06] text-zinc-300 font-medium">
                      {acc.role}
                    </span>
                  </div>
                  <div className="text-[11px] font-mono text-zinc-500 mb-2">
                    {acc.email}
                  </div>
                  <p className="text-[11px] text-zinc-400 leading-relaxed mb-4">
                    {acc.desc}
                  </p>
                </div>

                <button
                  disabled={isCurrent || switching}
                  onClick={() => handleSwitch(acc.email)}
                  className={`w-full py-1.5 px-3 rounded-lg text-xs font-medium transition-colors ${
                    isCurrent
                      ? "bg-emerald-500/10 text-emerald-400 cursor-default"
                      : "bg-white text-zinc-950 hover:bg-zinc-200"
                  }`}
                >
                  {isCurrent ? "Active Role" : "Switch Role"}
                </button>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
