"use client";

import React, { useState } from "react";
import { loginAction, switchDemoAccountAction } from "@/lib/auth/actions";
import { ShieldCheck, UserCheck, Briefcase, ArrowRight, Lock, Mail, Sparkles } from "lucide-react";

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
    <div className="min-h-screen w-full flex flex-col justify-center items-center bg-[#FAFAF9] dark:bg-[#171717] px-4 py-12">
      {/* Brand Icon & Heading */}
      <div className="w-full max-w-sm flex flex-col items-center mb-8 text-center">
        <div className="w-12 h-12 rounded-xl bg-[#202020] dark:bg-white text-white dark:text-[#202020] flex items-center justify-center font-bold text-xl shadow-xs mb-3">
          A
        </div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#202020] dark:text-neutral-100">
          Agency OS
        </h1>
        <p className="text-xs text-[#888888] mt-1">
          Workforce, project, and operations workspace
        </p>
      </div>

      {/* Login Card */}
      <div className="w-full max-w-sm bg-white dark:bg-[#202020] border border-[#EAEAEA] dark:border-[#303030] rounded-xl p-6 shadow-xs">
        <form onSubmit={handleSubmit} className="space-y-4">
          {error && (
            <div className="p-2.5 rounded-md bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-900 text-xs text-red-700 dark:text-red-400">
              {error}
            </div>
          )}

          <div>
            <label className="block text-xs font-medium text-[#202020] dark:text-neutral-300 mb-1">
              Work Email
            </label>
            <div className="relative">
              <input
                type="email"
                name="email"
                required
                defaultValue="admin@agencyos.internal"
                className="w-full px-3 py-2 pl-9 text-xs rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] text-[#202020] dark:text-white focus:outline-none focus:border-[#202020] dark:focus:border-white transition-colors"
                placeholder="name@agency.com"
              />
              <Mail className="absolute left-3 top-2.5 text-[#888888]" size={14} />
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-[#202020] dark:text-neutral-300 mb-1">
              Password
            </label>
            <div className="relative">
              <input
                type="password"
                name="password"
                required
                defaultValue="password123"
                className="w-full px-3 py-2 pl-9 text-xs rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] text-[#202020] dark:text-white focus:outline-none focus:border-[#202020] dark:focus:border-white transition-colors"
                placeholder="••••••••"
              />
              <Lock className="absolute left-3 top-2.5 text-[#888888]" size={14} />
            </div>
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full py-2 px-4 rounded-lg bg-[#202020] hover:bg-neutral-800 dark:bg-white dark:hover:bg-neutral-200 text-white dark:text-[#202020] font-medium text-xs transition-colors flex items-center justify-center gap-1.5 shadow-xs disabled:opacity-50"
          >
            <span>{loading ? "Signing in..." : "Continue to Workspace"}</span>
            <ArrowRight size={13} />
          </button>
        </form>

        <div className="relative my-6">
          <div className="absolute inset-0 flex items-center">
            <div className="w-full border-t border-[#EAEAEA] dark:border-[#303030]" />
          </div>
          <div className="relative flex justify-center text-[10px] uppercase tracking-wider text-[#888888]">
            <span className="bg-white dark:bg-[#202020] px-2 font-medium">Demo 1-Click Access</span>
          </div>
        </div>

        {/* 1-Click Role Switcher */}
        <div className="space-y-2">
          <button
            type="button"
            disabled={loading}
            onClick={() => handleDemoLogin("admin@agencyos.internal")}
            className="w-full flex items-center justify-between p-2 rounded-lg border border-[#EAEAEA] dark:border-[#303030] hover:bg-[#FAFAF9] dark:hover:bg-[#191919] text-left transition-colors text-xs group"
          >
            <div className="flex items-center gap-2.5">
              <div className="w-7 h-7 rounded-md bg-purple-100 dark:bg-purple-950/60 text-purple-700 dark:text-purple-300 flex items-center justify-center">
                <ShieldCheck size={14} />
              </div>
              <div>
                <div className="font-semibold text-neutral-800 dark:text-neutral-200">
                  Administrator
                </div>
                <div className="text-[10px] text-[#888888]">Marcus Vance (Full Access)</div>
              </div>
            </div>
            <span className="text-[10px] text-[#888888] group-hover:text-[#202020] dark:group-hover:text-white font-medium">
              Enter →
            </span>
          </button>

          <button
            type="button"
            disabled={loading}
            onClick={() => handleDemoLogin("sarah.manager@agencyos.internal")}
            className="w-full flex items-center justify-between p-2 rounded-lg border border-[#EAEAEA] dark:border-[#303030] hover:bg-[#FAFAF9] dark:hover:bg-[#191919] text-left transition-colors text-xs group"
          >
            <div className="flex items-center gap-2.5">
              <div className="w-7 h-7 rounded-md bg-blue-100 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300 flex items-center justify-center">
                <UserCheck size={14} />
              </div>
              <div>
                <div className="font-semibold text-neutral-800 dark:text-neutral-200">
                  Engineering Manager
                </div>
                <div className="text-[10px] text-[#888888]">Sarah Chen (Team & Approvals)</div>
              </div>
            </div>
            <span className="text-[10px] text-[#888888] group-hover:text-[#202020] dark:group-hover:text-white font-medium">
              Enter →
            </span>
          </button>

          <button
            type="button"
            disabled={loading}
            onClick={() => handleDemoLogin("alex.rivera@agencyos.internal")}
            className="w-full flex items-center justify-between p-2 rounded-lg border border-[#EAEAEA] dark:border-[#303030] hover:bg-[#FAFAF9] dark:hover:bg-[#191919] text-left transition-colors text-xs group"
          >
            <div className="flex items-center gap-2.5">
              <div className="w-7 h-7 rounded-md bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 flex items-center justify-center">
                <Briefcase size={14} />
              </div>
              <div>
                <div className="font-semibold text-neutral-800 dark:text-neutral-200">
                  Senior Employee
                </div>
                <div className="text-[10px] text-[#888888]">Alex Rivera (Tasks, Logs, Attendance)</div>
              </div>
            </div>
            <span className="text-[10px] text-[#888888] group-hover:text-[#202020] dark:group-hover:text-white font-medium">
              Enter →
            </span>
          </button>
        </div>
      </div>

      <div className="text-center mt-6 text-[11px] text-[#888888]">
        Credentials: <code className="bg-black/5 dark:bg-white/10 px-1 py-0.5 rounded">password123</code> for all seed users
      </div>
    </div>
  );
}

