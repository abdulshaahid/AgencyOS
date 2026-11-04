"use client";

import React, { useState } from "react";
import { loginAction, switchDemoAccountAction } from "@/lib/auth/actions";
import { ShieldCheck, UserCheck, Briefcase, ArrowRight, Lock, Mail } from "lucide-react";

export default function LoginPage() {
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setError(null);
    setLoading(true);

    const formData = new FormData(e.currentTarget);
    const result = await loginAction(formData);
    if (result?.error) {
      setError(result.error);
      setLoading(false);
    }
  };

  const handleDemoLogin = async (email: string) => {
    setLoading(true);
    setError(null);
    const result = await switchDemoAccountAction(email);
    if (result?.error) {
      setError(result.error);
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen w-full flex flex-col justify-center items-center bg-[#0c0c0e] px-4 py-12">
      {/* Brand Icon & Heading */}
      <div className="w-full max-w-sm flex flex-col items-center mb-8 text-center">
        <div className="w-12 h-12 rounded-2xl bg-white text-zinc-950 flex items-center justify-center font-bold text-xl mb-3.5">
          A
        </div>
        <h1 className="text-2xl font-semibold tracking-tight text-white">
          Agency OS
        </h1>
        <p className="text-xs text-zinc-400 mt-1">
          Workforce, client projects, and operations workspace
        </p>
      </div>

      {/* Login Card (Borderless flat dark container) */}
      <div className="w-full max-w-sm bg-[#141416] border border-white/[0.04] rounded-2xl p-6 shadow-2xl space-y-4">
        <form onSubmit={handleSubmit} className="space-y-4">
          {error && (
            <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/20 text-xs text-rose-400">
              {error}
            </div>
          )}

          <div>
            <label className="block text-xs font-medium text-zinc-300 mb-1.5">
              Work Email
            </label>
            <div className="relative">
              <input
                type="email"
                name="email"
                required
                defaultValue="admin@agencyos.internal"
                className="w-full px-3 py-2 pl-9 text-xs rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-white placeholder:text-zinc-600 focus:outline-none focus:border-white/20 transition-colors"
                placeholder="name@agency.com"
              />
              <Mail className="absolute left-3 top-2.5 text-zinc-500" size={14} />
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-zinc-300 mb-1.5">
              Password
            </label>
            <div className="relative">
              <input
                type="password"
                name="password"
                required
                defaultValue="password123"
                className="w-full px-3 py-2 pl-9 text-xs rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-white placeholder:text-zinc-600 focus:outline-none focus:border-white/20 transition-colors"
                placeholder="••••••••"
              />
              <Lock className="absolute left-3 top-2.5 text-zinc-500" size={14} />
            </div>
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full py-2.5 px-4 rounded-lg bg-white text-zinc-950 font-medium text-xs hover:bg-zinc-200 transition-colors flex items-center justify-center gap-1.5 disabled:opacity-50"
          >
            <span>{loading ? "Signing in..." : "Continue to Workspace"}</span>
            <ArrowRight size={13} />
          </button>
        </form>

        <div className="pt-3 border-t border-white/[0.04]">
          <div className="text-[11px] text-zinc-500 text-center mb-2.5 font-medium">
            1-Click Interactive Role Login
          </div>

          <div className="grid grid-cols-3 gap-2">
            <button
              type="button"
              disabled={loading}
              onClick={() => handleDemoLogin("admin@agencyos.internal")}
              className="p-2 rounded-lg bg-[#1a1a1e] hover:bg-[#222226] border border-white/[0.04] text-center transition-colors disabled:opacity-50"
            >
              <div className="text-[10px] font-semibold text-white">Admin</div>
              <div className="text-[9px] text-zinc-500 font-mono">Marcus</div>
            </button>

            <button
              type="button"
              disabled={loading}
              onClick={() => handleDemoLogin("sarah.manager@agencyos.internal")}
              className="p-2 rounded-lg bg-[#1a1a1e] hover:bg-[#222226] border border-white/[0.04] text-center transition-colors disabled:opacity-50"
            >
              <div className="text-[10px] font-semibold text-white">Manager</div>
              <div className="text-[9px] text-zinc-500 font-mono">Sarah</div>
            </button>

            <button
              type="button"
              disabled={loading}
              onClick={() => handleDemoLogin("alex.rivera@agencyos.internal")}
              className="p-2 rounded-lg bg-[#1a1a1e] hover:bg-[#222226] border border-white/[0.04] text-center transition-colors disabled:opacity-50"
            >
              <div className="text-[10px] font-semibold text-white">Employee</div>
              <div className="text-[9px] text-zinc-500 font-mono">Alex</div>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
