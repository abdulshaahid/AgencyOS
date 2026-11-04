"use client";

import React, { useState } from "react";
import {
  CalendarCheck2,
  Clock,
  Play,
  Square,
  Plus,
  Check,
  X,
  AlertCircle,
  FileSpreadsheet,
  Users,
} from "lucide-react";
import {
  formatDate,
  formatTime,
  formatMinutesToDuration,
} from "@/lib/utils";
import { checkInAction, checkOutAction, submitLeaveRequestAction } from "@/lib/attendance/actions";
import { reviewLeaveRequestAction } from "@/lib/attendance/leaveActions";
import { Role, ApprovalStatus, LeaveType } from "@prisma/client";

interface AttendanceViewProps {
  data: any;
  currentUser: {
    id: string;
    role: Role;
    name: string;
  };
}

export function AttendanceView({ data, currentUser }: AttendanceViewProps) {
  const { todayRecord: initialToday, myHistory, allTodayRecords, allHistory, leaveRequests } = data;

  const [todayRecord, setTodayRecord] = useState(initialToday);
  const [attLoading, setAttLoading] = useState(false);
  const [attError, setAttError] = useState<string | null>(null);
  const [showLeaveModal, setShowLeaveModal] = useState(false);

  // Leave form state
  const [leaveType, setLeaveType] = useState<LeaveType>(LeaveType.CASUAL);
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [reason, setReason] = useState("");
  const [leaveLoading, setLeaveLoading] = useState(false);

  const [activeTab, setActiveTab] = useState<"my_attendance" | "team_attendance" | "leaves">(
    currentUser.role === Role.EMPLOYEE ? "my_attendance" : "team_attendance"
  );

  const isAdmin = currentUser.role === Role.ADMIN;
  const isManager = currentUser.role === Role.MANAGER;

  const isCheckedIn = todayRecord && !todayRecord.checkOut;
  const isShiftCompleted = todayRecord && todayRecord.checkOut;

  const handleCheckIn = async () => {
    setAttLoading(true);
    setAttError(null);
    const res = await checkInAction();
    if (res?.error) {
      setAttError(res.error);
    } else if (res?.record) {
      setTodayRecord(res.record);
    }
    setAttLoading(false);
  };

  const handleCheckOut = async () => {
    setAttLoading(true);
    setAttError(null);
    const res = await checkOutAction();
    if (res?.error) {
      setAttError(res.error);
    } else {
      setTodayRecord((prev: any) => ({
        ...prev,
        checkOut: new Date(),
      }));
    }
    setAttLoading(false);
  };

  const handleLeaveSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLeaveLoading(true);

    const formData = new FormData();
    formData.append("leaveType", leaveType);
    formData.append("startDate", startDate);
    formData.append("endDate", endDate);
    formData.append("reason", reason);

    const res = await submitLeaveRequestAction(formData);
    if (res?.error) {
      alert(res.error);
      setLeaveLoading(false);
    } else {
      setShowLeaveModal(false);
      setLeaveLoading(false);
      window.location.reload();
    }
  };

  const handleReviewLeave = async (requestId: string, status: "APPROVED" | "REJECTED") => {
    const notes = prompt(`Enter ${status.toLowerCase()} notes:`);
    const res = await reviewLeaveRequestAction(requestId, status, notes || undefined);
    if ((res as any)?.error) {
      alert((res as any).error);
    } else {
      window.location.reload();
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-white">
            Attendance & Shifts
          </h1>
          <p className="text-xs text-zinc-400 mt-1">
            Independent shift check-in, historical logs, and leave management.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => setShowLeaveModal(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#1a1a1e] border border-white/[0.04] text-white text-xs font-medium hover:bg-[#222226] transition-colors"
          >
            <Plus size={14} />
            <span>Request Leave</span>
          </button>
        </div>
      </div>

      {/* Quick Shift Clock In / Clock Out Card */}
      <div className="p-5 rounded-2xl bg-[#141416] border border-white/[0.04] flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="text-xs text-zinc-400 font-medium">Today's Shift Tracker</div>
          <div className="text-lg font-semibold text-white mt-1 flex items-center gap-2">
            <span
              className={`w-2.5 h-2.5 rounded-full ${
                isCheckedIn ? "bg-emerald-400 animate-pulse" : isShiftCompleted ? "bg-zinc-500" : "bg-amber-400"
              }`}
            />
            <span>
              {isCheckedIn
                ? `Shift Active (Checked in at ${formatTime(todayRecord.checkIn)})`
                : isShiftCompleted
                ? `Shift Completed (Total ${formatMinutesToDuration(todayRecord.totalMinutes)})`
                : "Shift Not Started"}
            </span>
          </div>
          {attError && <div className="text-xs text-rose-400 mt-1">{attError}</div>}
        </div>

        <div className="flex items-center gap-2">
          {!isCheckedIn && !isShiftCompleted && (
            <button
              onClick={handleCheckIn}
              disabled={attLoading}
              className="px-4 py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-zinc-950 text-xs font-medium flex items-center gap-1.5 transition-colors disabled:opacity-50"
            >
              <Play size={13} fill="currentColor" />
              <span>Check In</span>
            </button>
          )}

          {isCheckedIn && (
            <button
              onClick={handleCheckOut}
              disabled={attLoading}
              className="px-4 py-2 rounded-lg bg-rose-500/10 border border-rose-500/20 text-rose-400 hover:bg-rose-500/20 text-xs font-medium flex items-center gap-1.5 transition-colors disabled:opacity-50"
            >
              <Square size={13} fill="currentColor" />
              <span>Check Out</span>
            </button>
          )}
        </div>
      </div>

      {/* Tabs (Image 4 pill style) */}
      <div className="flex items-center gap-1 p-1 rounded-lg bg-[#141416] border border-white/[0.04] text-xs w-fit">
        <button
          onClick={() => setActiveTab("my_attendance")}
          className={`px-3 py-1.5 rounded-md font-medium transition-colors ${
            activeTab === "my_attendance"
              ? "bg-[#222226] text-white"
              : "text-zinc-500 hover:text-white"
          }`}
        >
          My Attendance History
        </button>

        {(isAdmin || isManager) && (
          <button
            onClick={() => setActiveTab("team_attendance")}
            className={`px-3 py-1.5 rounded-md font-medium transition-colors ${
              activeTab === "team_attendance"
                ? "bg-[#222226] text-white"
                : "text-zinc-500 hover:text-white"
            }`}
          >
            Today's Team Roster
          </button>
        )}

        <button
          onClick={() => setActiveTab("leaves")}
          className={`px-3 py-1.5 rounded-md font-medium transition-colors ${
            activeTab === "leaves"
              ? "bg-[#222226] text-white"
              : "text-zinc-500 hover:text-white"
          }`}
        >
          Leave Requests ({leaveRequests?.length || 0})
        </button>
      </div>

      {/* Tab: My Attendance */}
      {activeTab === "my_attendance" && (
        <div className="rounded-2xl bg-[#141416] border border-white/[0.04] overflow-hidden">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#111113] text-zinc-400 text-[11px] border-b border-white/[0.04]">
              <tr>
                <th className="py-3 px-4 font-normal">Date</th>
                <th className="py-3 px-3 font-normal">Check In</th>
                <th className="py-3 px-3 font-normal">Check Out</th>
                <th className="py-3 px-3 font-normal font-mono text-center">Total Hours</th>
                <th className="py-3 px-4 font-normal text-right">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.03]">
              {myHistory.map((rec: any) => (
                <tr key={rec.id} className="hover:bg-white/[0.02]">
                  <td className="py-3 px-4 font-mono text-zinc-300">
                    {formatDate(rec.date)}
                  </td>
                  <td className="py-3 px-3 font-mono text-zinc-400">
                    {formatTime(rec.checkIn)}
                  </td>
                  <td className="py-3 px-3 font-mono text-zinc-400">
                    {formatTime(rec.checkOut)}
                  </td>
                  <td className="py-3 px-3 font-mono text-center text-emerald-400 font-medium">
                    {formatMinutesToDuration(rec.totalMinutes)}
                  </td>
                  <td className="py-3 px-4 text-right">
                    <span className="inline-flex items-center gap-1.5 text-emerald-400 text-[11px]">
                      <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
                      {rec.status}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Tab: Team Roster */}
      {activeTab === "team_attendance" && (
        <div className="rounded-2xl bg-[#141416] border border-white/[0.04] overflow-hidden">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#111113] text-zinc-400 text-[11px] border-b border-white/[0.04]">
              <tr>
                <th className="py-3 px-4 font-normal">Employee</th>
                <th className="py-3 px-3 font-normal">Department</th>
                <th className="py-3 px-3 font-normal">Check In</th>
                <th className="py-3 px-3 font-normal">Check Out</th>
                <th className="py-3 px-4 font-normal text-right">Shift Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.03]">
              {allTodayRecords.map((rec: any) => (
                <tr key={rec.id} className="hover:bg-white/[0.02]">
                  <td className="py-3 px-4">
                    <div className="flex items-center gap-2">
                      <div className="w-6 h-6 rounded-full overflow-hidden bg-zinc-800 text-[10px] font-bold flex items-center justify-center text-zinc-300">
                        {rec.employee?.user?.avatar ? (
                          <img src={rec.employee.user.avatar} alt={rec.employee.user.name} className="w-full h-full object-cover" />
                        ) : (
                          rec.employee?.user?.name?.charAt(0) || "U"
                        )}
                      </div>
                      <span className="font-medium text-white">{rec.employee?.user?.name}</span>
                    </div>
                  </td>
                  <td className="py-3 px-3 text-zinc-400">
                    {rec.employee?.department?.name || "Operations"}
                  </td>
                  <td className="py-3 px-3 font-mono text-zinc-400">
                    {formatTime(rec.checkIn)}
                  </td>
                  <td className="py-3 px-3 font-mono text-zinc-400">
                    {formatTime(rec.checkOut)}
                  </td>
                  <td className="py-3 px-4 text-right">
                    <span className="inline-flex items-center gap-1.5 text-[11px] text-emerald-400">
                      <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
                      {rec.checkOut ? "Completed" : "Active Shift"}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Tab: Leave Requests */}
      {activeTab === "leaves" && (
        <div className="rounded-2xl bg-[#141416] border border-white/[0.04] overflow-hidden">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#111113] text-zinc-400 text-[11px] border-b border-white/[0.04]">
              <tr>
                <th className="py-3 px-4 font-normal">Employee</th>
                <th className="py-3 px-3 font-normal">Leave Type</th>
                <th className="py-3 px-3 font-normal">Duration</th>
                <th className="py-3 px-3 font-normal">Reason</th>
                <th className="py-3 px-3 font-normal">Status</th>
                <th className="py-3 px-4 font-normal text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.03]">
              {leaveRequests.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-8 text-center text-zinc-500">
                    No leave requests found
                  </td>
                </tr>
              ) : (
                leaveRequests.map((req: any) => (
                  <tr key={req.id} className="hover:bg-white/[0.02]">
                    <td className="py-3 px-4 font-medium text-white">
                      {req.employee?.user?.name}
                    </td>
                    <td className="py-3 px-3">
                      <span className="px-2 py-0.5 rounded text-[10px] uppercase font-mono bg-white/[0.06] text-zinc-300">
                        {req.leaveType}
                      </span>
                    </td>
                    <td className="py-3 px-3 font-mono text-zinc-400">
                      {formatDate(req.startDate)} — {formatDate(req.endDate)}
                    </td>
                    <td className="py-3 px-3 text-zinc-400 max-w-xs truncate">
                      {req.reason}
                    </td>
                    <td className="py-3 px-3">
                      <span
                        className={`text-[10px] uppercase font-mono px-2 py-0.5 rounded font-medium ${
                          req.status === "APPROVED"
                            ? "bg-emerald-500/10 text-emerald-400"
                            : req.status === "REJECTED"
                            ? "bg-rose-500/10 text-rose-400"
                            : "bg-amber-500/10 text-amber-400"
                        }`}
                      >
                        {req.status}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-right">
                      {(isAdmin || isManager) && req.status === "PENDING" ? (
                        <div className="flex items-center justify-end gap-1.5">
                          <button
                            onClick={() => handleReviewLeave(req.id, "APPROVED")}
                            className="px-2.5 py-1 rounded-md bg-emerald-500 hover:bg-emerald-400 text-zinc-950 font-medium text-[11px]"
                          >
                            Approve
                          </button>
                          <button
                            onClick={() => handleReviewLeave(req.id, "REJECTED")}
                            className="px-2.5 py-1 rounded-md bg-rose-500/10 border border-rose-500/20 text-rose-400 hover:bg-rose-500/20 font-medium text-[11px]"
                          >
                            Reject
                          </button>
                        </div>
                      ) : (
                        <span className="text-zinc-600 text-[11px]">—</span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}

      {/* Leave Request Modal */}
      {showLeaveModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
          <div className="w-full max-w-lg bg-[#141416] rounded-2xl border border-white/[0.08] shadow-2xl p-6 max-h-[90vh] overflow-y-auto text-xs">
            <div className="flex items-center justify-between mb-4">
              <div>
                <h2 className="text-base font-semibold text-white">
                  Request Leave / Time Off
                </h2>
                <p className="text-xs text-zinc-400 mt-0.5">
                  Submit a formal request for planned absence or medical leave.
                </p>
              </div>
              <button
                onClick={() => setShowLeaveModal(false)}
                className="p-1 rounded-md text-zinc-500 hover:text-white hover:bg-white/[0.06]"
              >
                <X size={16} />
              </button>
            </div>

            <form onSubmit={handleLeaveSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                  Leave Type *
                </label>
                <select
                  value={leaveType}
                  onChange={(e) => setLeaveType(e.target.value as LeaveType)}
                  className="w-full px-3 py-2 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-zinc-300 focus:outline-none focus:border-white/20"
                >
                  <option value={LeaveType.CASUAL}>Casual Leave</option>
                  <option value={LeaveType.SICK}>Sick / Medical Leave</option>
                  <option value={LeaveType.ANNUAL}>Paid Annual Leave</option>
                  <option value={LeaveType.UNPAID}>Unpaid Leave</option>
                </select>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                <div>
                  <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                    Start Date *
                  </label>
                  <input
                    type="date"
                    required
                    value={startDate}
                    onChange={(e) => setStartDate(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-zinc-300 focus:outline-none focus:border-white/20"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                    End Date *
                  </label>
                  <input
                    type="date"
                    required
                    value={endDate}
                    onChange={(e) => setEndDate(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-zinc-300 focus:outline-none focus:border-white/20"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                  Reason / Notes *
                </label>
                <textarea
                  rows={3}
                  required
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder="Explain absence reason or handover arrangement..."
                  className="w-full p-3 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-zinc-200 placeholder:text-zinc-600 focus:outline-none focus:border-white/20 text-xs"
                />
              </div>

              <div className="pt-4 flex items-center justify-end gap-2 border-t border-white/[0.06]">
                <button
                  type="button"
                  onClick={() => setShowLeaveModal(false)}
                  className="px-3.5 py-1.5 rounded-lg border border-white/[0.06] text-zinc-400 hover:text-white hover:bg-white/[0.04]"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={leaveLoading}
                  className="px-4 py-1.5 rounded-lg bg-white text-zinc-950 font-medium hover:bg-zinc-200 transition-colors disabled:opacity-50"
                >
                  {leaveLoading ? "Submitting..." : "Submit Leave Request"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
