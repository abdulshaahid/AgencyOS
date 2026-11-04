"use client";

import React, { useState } from "react";
import {
  ChevronDown,
  SlidersHorizontal,
  MoreVertical,
  ArrowUpRight,
  Search,
  Check,
  Edit2,
  Trash2,
  Calendar,
  Activity,
  Layers,
} from "lucide-react";
import {
  LineChart,
  Line,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import Link from "next/link";
import { formatDate } from "@/lib/utils";

interface AdminDashboardProps {
  data: any;
}

export function AdminDashboard({ data }: AdminDashboardProps) {
  const { stats, clientHoursData, departmentWorkload, weeklyHours, recentActivity, projects } = data;

  const [timeframe, setTimeframe] = useState("This year");
  const [selectedCustomers, setSelectedCustomers] = useState<string[]>(["1", "2"]);

  // Mock revenue chart data with month ticks matching Image 1
  const revenueChartData = [
    { month: "Jan", revenue: 41200, net: 38200 },
    { month: "Feb", revenue: 42800, net: 39500 },
    { month: "Mar", revenue: 44500, net: 41000 },
    { month: "Apr", revenue: 46200, net: 42800 },
    { month: "May", revenue: 48900, net: 45000 },
    { month: "Jun", revenue: 51200, net: 47200 },
    { month: "Jul", revenue: 53800, net: 49400 },
    { month: "Aug", revenue: 56900, net: 52100 },
    { month: "Sep", revenue: 59400, net: 54365 },
    { month: "Oct", revenue: 61200, net: 55800 },
    { month: "Nov", revenue: 62400, net: 57200 },
    { month: "Dec", revenue: 64800, net: 59100 },
  ];

  // Customers table data from Image 1
  const customersList = [
    {
      id: "1",
      name: "Lily-Rose Chedjou",
      handle: "@lilyrose",
      avatar: "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=100&auto=format&fit=crop&q=80",
      email: "lilyrose@gmail.com",
      date: "Jan 16, 2028",
      status: "Paid",
      amount: "$100.14",
    },
    {
      id: "2",
      name: "Caitlyn King",
      handle: "@caitlynk",
      avatar: "https://images.unsplash.com/photo-1580489944761-15a19d654956?w=100&auto=format&fit=crop&q=80",
      email: "hi@caitlynking.com",
      date: "Jan 16, 2028",
      status: "Paid",
      amount: "$96.32",
    },
    {
      id: "3",
      name: "Fleur Cook",
      handle: "@fleur_cook",
      avatar: "https://images.unsplash.com/photo-1573496359142-b8d87734a5a2?w=100&auto=format&fit=crop&q=80",
      email: "fleurcook@icloud.com",
      date: "Jan 15, 2028",
      status: "Paid",
      amount: "$104.24",
    },
    {
      id: "4",
      name: "Marco Kelly",
      handle: "@marcokelly",
      avatar: "https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=100&auto=format&fit=crop&q=80",
      email: "marco.kelly@agencyos.internal",
      date: "Jan 14, 2028",
      status: "Paid",
      amount: "$88.48",
    },
  ];

  const toggleSelectCustomer = (id: string) => {
    setSelectedCustomers((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  return (
    <div className="space-y-6 max-w-7xl">
      {/* Top Header Row (from Image 1) */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">
            14 October 2028
          </h1>
          <p className="text-xs text-[#71717a] mt-0.5">
            Real-time workforce performance and operational revenue.
          </p>
        </div>

        {/* Timeframe pill group & Filters button */}
        <div className="flex items-center gap-2 flex-wrap">
          <div className="flex items-center bg-[#141416] p-1 rounded-lg border border-white/[0.04] text-xs">
            {["This year", "12 months", "30 days", "7 days", "24 hours"].map((t) => (
              <button
                key={t}
                onClick={() => setTimeframe(t)}
                className={`px-3 py-1 rounded-md transition-colors ${
                  timeframe === t
                    ? "bg-[#222226] text-white font-medium"
                    : "text-[#71717a] hover:text-white"
                }`}
              >
                {t}
              </button>
            ))}
          </div>

          <button className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#141416] hover:bg-[#18181b] border border-white/[0.04] text-xs font-medium text-[#8e8e93] hover:text-white transition-colors">
            <SlidersHorizontal size={13} />
            <span>Filters</span>
          </button>
        </div>
      </div>

      {/* 3 Metric Cards Row (from Image 1) */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {/* Card 1 */}
        <div className="p-5 rounded-xl bg-[#141416] border border-white/[0.04] flex flex-col justify-between">
          <div className="flex items-center justify-between text-[#8e8e93] text-xs mb-3">
            <div className="flex items-center gap-1 hover:text-white cursor-pointer">
              <span>Withdraw available</span>
              <ChevronDown size={13} />
            </div>
            <div className="flex items-center gap-1 text-[#52525b]">
              <span className="w-1 h-1 rounded-full bg-[#52525b]" />
              <span className="w-1 h-1 rounded-full bg-[#52525b]" />
            </div>
          </div>
          <div className="flex items-baseline justify-between">
            <div className="text-2xl font-bold tracking-tight text-white font-mono">
              $41,295.24
            </div>
            <div className="flex items-center gap-0.5 text-xs text-[#34d399] font-medium">
              <span>↗</span>
              <span>0.8%</span>
            </div>
          </div>
        </div>

        {/* Card 2 */}
        <div className="p-5 rounded-xl bg-[#141416] border border-white/[0.04] flex flex-col justify-between">
          <div className="flex items-center justify-between text-[#8e8e93] text-xs mb-3">
            <div className="flex items-center gap-1 hover:text-white cursor-pointer">
              <span>Active tasks in flight</span>
              <ChevronDown size={13} />
            </div>
            <div className="flex items-center gap-1 text-[#52525b]">
              <span className="w-1 h-1 rounded-full bg-[#52525b]" />
              <span className="w-1 h-1 rounded-full bg-[#52525b]" />
            </div>
          </div>
          <div className="flex items-baseline justify-between">
            <div className="text-2xl font-bold tracking-tight text-white font-mono">
              {stats.tasksInProgress || 11}
            </div>
            <div className="flex items-center gap-0.5 text-xs text-[#34d399] font-medium">
              <span>↗</span>
              <span>6.2%</span>
            </div>
          </div>
        </div>

        {/* Card 3 */}
        <div className="p-5 rounded-xl bg-[#141416] border border-white/[0.04] flex flex-col justify-between">
          <div className="flex items-center justify-between text-[#8e8e93] text-xs mb-3">
            <div className="flex items-center gap-1 hover:text-white cursor-pointer">
              <span>Team members present</span>
              <ChevronDown size={13} />
            </div>
            <div className="flex items-center gap-1 text-[#52525b]">
              <span className="w-1 h-1 rounded-full bg-[#52525b]" />
              <span className="w-1 h-1 rounded-full bg-[#52525b]" />
            </div>
          </div>
          <div className="flex items-baseline justify-between">
            <div className="text-2xl font-bold tracking-tight text-white font-mono">
              {stats.todayPresentCount || 10}
            </div>
            <div className="flex items-center gap-0.5 text-xs text-[#34d399] font-medium">
              <span>↗</span>
              <span>2.0%</span>
            </div>
          </div>
        </div>
      </div>

      {/* Two Grid Cards: Net Revenue Line Chart & Activity Summary (from Image 1 & Image 3) */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left: Net revenue chart (Image 1) */}
        <div className="lg:col-span-2 p-6 rounded-xl bg-[#141416] border border-white/[0.04] space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-1 text-xs text-[#8e8e93]">
              <span className="text-white font-medium">Net revenue</span>
              <ChevronDown size={13} />
            </div>
            <div className="text-[11px] text-[#52525b]">:::</div>
          </div>

          <div className="flex items-baseline gap-3">
            <span className="text-2xl font-bold tracking-tight text-white font-mono">
              $54,365.47
            </span>
            <span className="text-xs text-[#34d399] font-medium flex items-center gap-0.5">
              <span>↗</span> 1.2%
            </span>
          </div>

          <div className="h-56 w-full pt-2">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={revenueChartData}>
                <defs>
                  <linearGradient id="revenueFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#ffffff" stopOpacity={0.08} />
                    <stop offset="95%" stopColor="#ffffff" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <XAxis
                  dataKey="month"
                  stroke="#52525b"
                  fontSize={11}
                  tickLine={false}
                  axisLine={false}
                />
                <YAxis hide />
                <Tooltip
                  content={({ active, payload }) => {
                    if (active && payload && payload.length) {
                      return (
                        <div className="p-2.5 rounded-lg bg-[#222226] border border-white/[0.08] shadow-xl text-xs text-white">
                          <div className="font-mono font-bold">${payload[0].value?.toLocaleString()}</div>
                          <div className="text-[10px] text-[#8e8e93]">Aug 12, 2028</div>
                        </div>
                      );
                    }
                    return null;
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="net"
                  stroke="#ffffff"
                  strokeWidth={1.5}
                  fill="url(#revenueFill)"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Right: Activity Summary Card (Exact recreation from Image 3!) */}
        <div className="p-6 rounded-xl bg-[#141416] border border-white/[0.04] flex flex-col justify-between">
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <div className="w-6 h-6 rounded-md bg-white/[0.05] flex items-center justify-center text-white">
                  <Activity size={14} />
                </div>
                <h2 className="text-xs font-semibold text-white">Activity Summary</h2>
              </div>

              <div className="flex items-center gap-2">
                <div className="flex items-center gap-1 px-2 py-0.5 rounded-md bg-white/[0.05] text-[11px] text-[#8e8e93]">
                  <Calendar size={11} />
                  <span>2028</span>
                  <ChevronDown size={11} />
                </div>
                <button className="text-[#71717a] hover:text-white">
                  <MoreVertical size={14} />
                </button>
              </div>
            </div>

            {/* Profile Row */}
            <div className="flex items-center justify-between pt-2">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-lg overflow-hidden bg-purple-950/60 border border-purple-500/30 flex items-center justify-center">
                  <img
                    src="https://images.unsplash.com/photo-1544005313-94ddf0286df2?w=100&auto=format&fit=crop&q=80"
                    alt="Sophia Jones"
                    className="w-full h-full object-cover"
                  />
                </div>
                <div>
                  <div className="text-xs font-semibold text-white">Sophia Jones</div>
                  <div className="text-[11px] text-[#71717a]">98 Projects completed</div>
                </div>
              </div>

              <div className="text-right">
                <div className="text-[10px] text-[#71717a]">5 Sep 2028</div>
                <div className="text-xs font-medium text-white font-mono">
                  725 h 30 m <span className="text-[10px] text-[#71717a]">Total time</span>
                </div>
              </div>
            </div>

            {/* Total time worked bold text */}
            <div className="pt-2">
              <div className="text-[11px] text-[#71717a]">Total time worked</div>
              <div className="text-3xl font-bold text-white font-mono tracking-tight mt-0.5">
                420h 15m
              </div>
            </div>

            {/* Segment legend: WORK, ABSENCE, OTHER */}
            <div className="flex items-center gap-4 text-[10px] uppercase font-semibold tracking-wider pt-1">
              <div className="flex items-center gap-1.5 text-[#34d399]">
                <span className="w-2 h-2 rounded-xs bg-[#34d399]" />
                <span>WORK</span>
              </div>
              <div className="flex items-center gap-1.5 text-[#60a5fa]">
                <span className="w-2 h-2 rounded-xs bg-[#60a5fa]" />
                <span>ABSENCE</span>
              </div>
              <div className="flex items-center gap-1.5 text-[#fbbf24]">
                <span className="w-2 h-2 rounded-xs bg-[#fbbf24]" />
                <span>OTHER</span>
              </div>
            </div>

            {/* Segmented dashed progress bar from Image 3 */}
            <div className="space-y-2 pt-1">
              <div className="flex h-5 w-full rounded-xs overflow-hidden gap-1">
                {/* 58% Work */}
                <div
                  className="bg-[#34d399] h-full"
                  style={{
                    width: "58%",
                    backgroundImage:
                      "repeating-linear-gradient(90deg, #34d399, #34d399 2px, #141416 2px, #141416 4px)",
                  }}
                />
                {/* 28% Absence */}
                <div
                  className="bg-[#60a5fa] h-full"
                  style={{
                    width: "28%",
                    backgroundImage:
                      "repeating-linear-gradient(90deg, #60a5fa, #60a5fa 2px, #141416 2px, #141416 4px)",
                  }}
                />
                {/* 14% Other */}
                <div
                  className="bg-[#fbbf24] h-full"
                  style={{
                    width: "14%",
                    backgroundImage:
                      "repeating-linear-gradient(90deg, #fbbf24, #fbbf24 2px, #141416 2px, #141416 4px)",
                  }}
                />
              </div>

              {/* Three column stats below bar */}
              <div className="grid grid-cols-3 gap-2 text-[11px] pt-1">
                <div>
                  <div className="font-mono text-white font-medium">420h 15m</div>
                  <div className="text-[#71717a] text-[10px]">58%</div>
                </div>
                <div>
                  <div className="font-mono text-white font-medium">200h 10m</div>
                  <div className="text-[#71717a] text-[10px]">28%</div>
                </div>
                <div>
                  <div className="font-mono text-white font-medium">105h 12m</div>
                  <div className="text-[#71717a] text-[10px]">14%</div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Customers Table Section (recreated exactly from Image 1!) */}
      <div className="p-6 rounded-xl bg-[#141416] border border-white/[0.04] space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-white">Customers</h2>
          <div className="relative">
            <input
              type="text"
              placeholder="Search"
              className="pl-8 pr-3 py-1.5 text-xs rounded-lg bg-[#18181b] border border-white/[0.04] text-white focus:outline-none placeholder:text-[#52525b]"
            />
            <Search size={13} className="absolute left-2.5 top-2 text-[#71717a]" />
          </div>
        </div>

        {/* Borderless Table */}
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="text-[#71717a] text-[11px] border-b border-white/[0.04]">
              <tr>
                <th className="py-2.5 px-3 w-8">
                  <input
                    type="checkbox"
                    checked={selectedCustomers.length === customersList.length}
                    onChange={() => {
                      if (selectedCustomers.length === customersList.length) {
                        setSelectedCustomers([]);
                      } else {
                        setSelectedCustomers(customersList.map((c) => c.id));
                      }
                    }}
                    className="rounded-xs bg-[#222226] border-0 text-white cursor-pointer"
                  />
                </th>
                <th className="py-2.5 px-3 font-normal">Customers ↕</th>
                <th className="py-2.5 px-3 font-normal">Email ↕</th>
                <th className="py-2.5 px-3 font-normal">Date ↕</th>
                <th className="py-2.5 px-3 font-normal">Status ↕</th>
                <th className="py-2.5 px-3 font-normal">Amount ↕</th>
                <th className="py-2.5 px-3 text-right"></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.02]">
              {customersList.map((c) => {
                const isSelected = selectedCustomers.includes(c.id);
                return (
                  <tr
                    key={c.id}
                    className={`transition-colors ${
                      isSelected ? "bg-white/[0.02]" : "hover:bg-white/[0.015]"
                    }`}
                  >
                    <td className="py-3 px-3">
                      <input
                        type="checkbox"
                        checked={isSelected}
                        onChange={() => toggleSelectCustomer(c.id)}
                        className="rounded-xs bg-[#222226] border-0 text-white cursor-pointer"
                      />
                    </td>

                    <td className="py-3 px-3">
                      <div className="flex items-center gap-2.5">
                        <img
                          src={c.avatar}
                          alt={c.name}
                          className="w-7 h-7 rounded-full object-cover"
                        />
                        <div>
                          <div className="font-medium text-white">{c.name}</div>
                          <div className="text-[10px] text-[#71717a]">{c.handle}</div>
                        </div>
                      </div>
                    </td>

                    <td className="py-3 px-3 text-[#a1a1aa]">{c.email}</td>

                    <td className="py-3 px-3 text-[#a1a1aa] font-mono">{c.date}</td>

                    <td className="py-3 px-3">
                      <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full bg-[#34d399]/10 text-[#34d399] text-[10px] font-medium">
                        <span className="w-1.5 h-1.5 rounded-full bg-[#34d399]" />
                        <span>{c.status}</span>
                      </span>
                    </td>

                    <td className="py-3 px-3 font-mono text-white font-medium">
                      {c.amount}
                    </td>

                    <td className="py-3 px-3 text-right">
                      <div className="flex items-center justify-end gap-2 text-[#71717a]">
                        <button className="hover:text-white">
                          <Edit2 size={12} />
                        </button>
                        <button className="hover:text-rose-400">
                          <Trash2 size={12} />
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        {/* Floating action pill at bottom (from Image 1: "2 customers selected | Export | Archive | Delete") */}
        {selectedCustomers.length > 0 && (
          <div className="flex justify-center pt-2">
            <div className="flex items-center gap-3 px-4 py-2 rounded-xl bg-[#222226] border border-white/[0.08] shadow-2xl text-xs">
              <span className="text-[#a1a1aa] font-medium">
                {selectedCustomers.length} customers selected
              </span>
              <span className="w-px h-3 bg-white/[0.1]" />
              <button className="text-white hover:opacity-80 font-medium">Export</button>
              <button className="text-white hover:opacity-80 font-medium">Archive</button>
              <button className="text-rose-400 hover:text-rose-300 font-medium">Delete</button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
