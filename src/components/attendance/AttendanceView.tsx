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
  getStatusColor,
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

  const handleReviewLeave = async (leaveId: string, status: ApprovalStatus) => {
    const comment = prompt("Optional manager comments for employee:");
    if (comment === null) return;
    await reviewLeaveRequestAction(leaveId, status, comment);
    window.location.reload();
  };

  return (
    <div className="space-y-8">
      {/* Header & Check-in Controller */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-[#EAEAEA] dark:border-[#303030]">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#202020] dark:text-neutral-100">
            Attendance & Leave Operations
          </h1>
          <p className="text-xs text-[#888888] mt-1">
            Server-validated daily check-ins, shift duration recording, and paid time off requests.
          </p>
        </div>

        {/* Daily Shift Widget */}
        <div className="flex items-center gap-3 bg-[#FAFAF9] dark:bg-[#1E1E1E] p-3 rounded-lg border border-[#EAEAEA] dark:border-[#303030]">
          <div className="text-left">
            <div className="text-[11px] font-medium text-[#888888] uppercase tracking-wider">
              Today's Shift
            </div>
            <div className="text-xs font-semibold text-[#202020] dark:text-neutral-200">
              {isCheckedIn
                ? `Checked in at ${formatTime(todayRecord.checkIn)}`
                : isShiftCompleted
                ? `Shift Complete (${formatMinutesToDuration(todayRecord.durationMinutes)})`
                : "Not checked in"}
            </div>
          </div>

          {!isCheckedIn && !isShiftCompleted && (
            <button
              onClick={handleCheckIn}
              disabled={attLoading}
              className="px-3 py-1.5 rounded-md bg-[#2CCB8F] hover:bg-[#24b07a] text-white text-xs font-medium flex items-center gap-1.5 shadow-xs transition-colors disabled:opacity-50"
            >
              <Play size={12} fill="currentColor" />
              <span>Check In</span>
            </button>
          )}

          {isCheckedIn && (
            <button
              onClick={handleCheckOut}
              disabled={attLoading}
              className="px-3 py-1.5 rounded-md bg-rose-600 hover:bg-rose-700 text-white text-xs font-medium flex items-center gap-1.5 shadow-xs transition-colors disabled:opacity-50"
            >
              <Square size={12} fill="currentColor" />
              <span>Check Out</span>
            </button>
          )}

          {isShiftCompleted && (
            <span className="text-[11px] font-medium text-emerald-700 dark:text-emerald-400 bg-emerald-50 dark:bg-emerald-950/40 px-2 py-1 rounded">
              Completed ✓
            </span>
          )}
        </div>
      </div>

      {attError && (
        <div className="p-2.5 rounded-md bg-red-50 text-red-700 border border-red-200 text-xs">
          {attError}
        </div>
      )}

      {/* Tabs */}
      <div className="flex items-center justify-between border-b border-[#EAEAEA] dark:border-[#303030] pb-px">
        <div className="flex items-center gap-1 text-xs font-medium">
          {(isAdmin || isManager) && (
            <button
              onClick={() => setActiveTab("team_attendance")}
              className={`px-3.5 py-2 border-b-2 font-medium transition-colors ${
                activeTab === "team_attendance"
                  ? "border-[#202020] dark:border-white text-[#202020] dark:text-white"
                  : "border-transparent text-[#888888] hover:text-[#202020] dark:hover:text-white"
              }`}
            >
              Company Attendance ({allTodayRecords.length} today)
            </button>
          )}

          <button
            onClick={() => setActiveTab("my_attendance")}
            className={`px-3.5 py-2 border-b-2 font-medium transition-colors ${
              activeTab === "my_attendance"
                ? "border-[#202020] dark:border-white text-[#202020] dark:text-white"
                : "border-transparent text-[#888888] hover:text-[#202020] dark:hover:text-white"
            }`}
          >
            My Attendance History
          </button>

          <button
            onClick={() => setActiveTab("leaves")}
            className={`px-3.5 py-2 border-b-2 font-medium transition-colors flex items-center gap-1.5 ${
              activeTab === "leaves"
                ? "border-[#202020] dark:border-white text-[#202020] dark:text-white"
                : "border-transparent text-[#888888] hover:text-[#202020] dark:hover:text-white"
            }`}
          >
            <span>Leave Requests</span>
            <span className="text-[10px] font-mono px-1.5 py-0.2 rounded-full bg-black/5 dark:bg-white/10">
              {leaveRequests.length}
            </span>
          </button>
        </div>

        <button
          onClick={() => setShowLeaveModal(true)}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#202020] dark:bg-white text-white dark:text-[#202020] text-xs font-medium hover:opacity-90 transition-opacity shadow-xs"
        >
          <Plus size={13} />
          <span>Request Leave</span>
        </button>
      </div>

      {/* Tab 1: Company Attendance (Managers / Admin) */}
      {activeTab === "team_attendance" && (
        <div className="space-y-4">
          <div className="rounded-xl border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] overflow-hidden">
            <div className="px-5 py-3.5 border-b border-[#EAEAEA] dark:border-[#303030] flex items-center justify-between">
              <h2 className="text-xs font-semibold text-[#202020] dark:text-neutral-100 uppercase tracking-wider">
                Today's Company Attendance Check-ins
              </h2>
              <span className="text-[11px] text-[#888888]">
                {formatDate(new Date(), "EEEE, MMMM d, yyyy")}
              </span>
            </div>

            <table className="w-full text-xs text-left">
              <thead className="bg-[#FAFAF9] dark:bg-[#171717] text-[#888888] uppercase text-[10px] border-b border-[#EAEAEA] dark:border-[#303030]">
                <tr>
                  <th className="py-2.5 px-4 font-medium">Employee</th>
                  <th className="py-2.5 px-3 font-medium">Department</th>
                  <th className="py-2.5 px-3 font-medium font-mono">Check-In</th>
                  <th className="py-2.5 px-3 font-medium font-mono">Check-Out</th>
                  <th className="py-2.5 px-3 font-medium font-mono">Duration</th>
                  <th className="py-2.5 px-4 font-medium text-right">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
                {allTodayRecords.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="py-8 text-center text-xs text-[#888888]">
                      No employee check-ins recorded yet today.
                    </td>
                  </tr>
                ) : (
                  allTodayRecords.map((att: any) => (
                    <tr key={att.id} className="hover:bg-black/2 dark:hover:bg-white/2">
                      <td className="py-3 px-4">
                        <div className="flex items-center gap-2.5">
                          <div className="w-7 h-7 rounded-full overflow-hidden bg-neutral-200 dark:bg-neutral-800 flex items-center justify-center font-bold text-xs flex-shrink-0">
                            {att.employee.user.avatar ? (
                              <img src={att.employee.user.avatar} alt={att.employee.user.name} className="w-full h-full object-cover" />
                            ) : (
                              att.employee.user.name.charAt(0)
                            )}
                          </div>
                          <div>
                            <div className="font-semibold text-neutral-800 dark:text-neutral-100">
                              {att.employee.user.name}
                            </div>
                            <div className="text-[10px] text-[#888888] font-mono">
                              {att.employee.employeeId}
                            </div>
                          </div>
                        </div>
                      </td>

                      <td className="py-3 px-3 text-[#666666] dark:text-[#999999]">
                        {att.employee.department?.name || "General"}
                      </td>

                      <td className="py-3 px-3 font-mono text-[#888888]">
                        {formatTime(att.checkIn)}
                      </td>

                      <td className="py-3 px-3 font-mono text-[#888888]">
                        {att.checkOut ? formatTime(att.checkOut) : "Active"}
                      </td>

                      <td className="py-3 px-3 font-mono text-[#2CCB8F] font-semibold">
                        {att.checkOut ? formatMinutesToDuration(att.durationMinutes) : "In Progress"}
                      </td>

                      <td className="py-3 px-4 text-right">
                        <span className={`text-[9px] uppercase px-2 py-0.5 rounded border font-semibold ${getStatusColor(att.status)}`}>
                          {att.status}
                        </span>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Tab 2: My Attendance History */}
      {activeTab === "my_attendance" && (
        <div className="rounded-xl border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] overflow-hidden">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#FAFAF9] dark:bg-[#171717] text-[#888888] uppercase text-[10px] border-b border-[#EAEAEA] dark:border-[#303030]">
              <tr>
                <th className="py-2.5 px-4 font-medium">Date</th>
                <th className="py-2.5 px-3 font-medium font-mono">Check-In</th>
                <th className="py-2.5 px-3 font-medium font-mono">Check-Out</th>
                <th className="py-2.5 px-3 font-medium font-mono">Duration</th>
                <th className="py-2.5 px-3 font-medium">Status</th>
                <th className="py-2.5 px-4 font-medium text-right">Notes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
              {myHistory.map((att: any) => (
                <tr key={att.id} className="hover:bg-black/2 dark:hover:bg-white/2">
                  <td className="py-3 px-4 font-semibold text-neutral-800 dark:text-neutral-200">
                    {formatDate(att.date, "EEE, MMM d, yyyy")}
                  </td>
                  <td className="py-3 px-3 font-mono text-[#888888]">{formatTime(att.checkIn)}</td>
                  <td className="py-3 px-3 font-mono text-[#888888]">{att.checkOut ? formatTime(att.checkOut) : "Active"}</td>
                  <td className="py-3 px-3 font-mono font-bold text-[#2CCB8F]">{formatMinutesToDuration(att.durationMinutes)}</td>
                  <td className="py-3 px-3">
                    <span className={`text-[9px] uppercase px-2 py-0.5 rounded border font-semibold ${getStatusColor(att.status)}`}>
                      {att.status}
                    </span>
                  </td>
                  <td className="py-3 px-4 text-right text-[#888888]">{att.notes || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Tab 3: Leaves */}
      {activeTab === "leaves" && (
        <div className="rounded-xl border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] overflow-hidden">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#FAFAF9] dark:bg-[#171717] text-[#888888] uppercase text-[10px] border-b border-[#EAEAEA] dark:border-[#303030]">
              <tr>
                <th className="py-2.5 px-4 font-medium">Employee</th>
                <th className="py-2.5 px-3 font-medium">Leave Type</th>
                <th className="py-2.5 px-3 font-medium font-mono">Dates</th>
                <th className="py-2.5 px-3 font-medium">Reason</th>
                <th className="py-2.5 px-3 font-medium">Status</th>
                {(isAdmin || isManager) && (
                  <th className="py-2.5 px-4 font-medium text-right">Manager Action</th>
                )}
              </tr>
            </thead>
            <tbody className="divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
              {leaveRequests.map((leave: any) => (
                <tr key={leave.id} className="hover:bg-black/2 dark:hover:bg-white/2">
                  <td className="py-3 px-4">
                    <div className="font-semibold text-neutral-800 dark:text-neutral-100">
                      {leave.employee?.user?.name}
                    </div>
                    <div className="text-[10px] text-[#888888]">
                      {leave.employee?.department?.name}
                    </div>
                  </td>

                  <td className="py-3 px-3">
                    <span className="font-mono text-[10px] px-2 py-0.5 rounded bg-black/5 dark:bg-white/10 text-neutral-700 dark:text-neutral-300 font-semibold">
                      {leave.leaveType}
                    </span>
                  </td>

                  <td className="py-3 px-3 font-mono text-[#888888]">
                    {formatDate(leave.startDate)} - {formatDate(leave.endDate)}
                  </td>

                  <td className="py-3 px-3 text-neutral-700 dark:text-neutral-300">
                    {leave.reason}
                  </td>

                  <td className="py-3 px-3">
                    <span className={`text-[9px] uppercase px-2 py-0.5 rounded border font-semibold ${getStatusColor(leave.status)}`}>
                      {leave.status}
                    </span>
                  </td>

                  {(isAdmin || isManager) && (
                    <td className="py-3 px-4 text-right">
                      {leave.status === "PENDING" ? (
                        <div className="flex items-center justify-end gap-1.5">
                          <button
                            onClick={() => handleReviewLeave(leave.id, ApprovalStatus.APPROVED)}
                            className="px-2.5 py-1 text-xs bg-emerald-600 hover:bg-emerald-700 text-white rounded font-medium"
                          >
                            Approve
                          </button>
                          <button
                            onClick={() => handleReviewLeave(leave.id, ApprovalStatus.REJECTED)}
                            className="px-2.5 py-1 text-xs border border-rose-300 text-rose-700 hover:bg-rose-50 rounded font-medium"
                          >
                            Reject
                          </button>
                        </div>
                      ) : (
                        <span className="text-[11px] text-[#888888]">
                          Reviewed by {leave.reviewedBy?.name || "Manager"}
                        </span>
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Request Leave Modal */}
      {showLeaveModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-xs p-4">
          <div className="w-full max-w-md bg-white dark:bg-[#202020] rounded-xl border border-[#EAEAEA] dark:border-[#303030] shadow-2xl p-6 text-xs">
            <h2 className="text-base font-semibold text-[#202020] dark:text-neutral-100 mb-1">
              Submit Leave Request
            </h2>
            <p className="text-xs text-[#888888] mb-4">
              Apply for planned annual, sick, or casual leave.
            </p>

            <form onSubmit={handleLeaveSubmit} className="space-y-3.5">
              <div>
                <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                  Leave Type *
                </label>
                <select
                  value={leaveType}
                  onChange={(e) => setLeaveType(e.target.value as LeaveType)}
                  className="w-full px-3 py-2 rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                >
                  <option value={LeaveType.CASUAL}>Casual Leave</option>
                  <option value={LeaveType.SICK}>Sick Leave</option>
                  <option value={LeaveType.ANNUAL}>Annual Vacation</option>
                  <option value={LeaveType.UNPAID}>Unpaid Leave</option>
                </select>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    Start Date *
                  </label>
                  <input
                    type="date"
                    required
                    value={startDate}
                    onChange={(e) => setStartDate(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    End Date *
                  </label>
                  <input
                    type="date"
                    required
                    value={endDate}
                    onChange={(e) => setEndDate(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                  Reason & Coverage Plan *
                </label>
                <textarea
                  rows={3}
                  required
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder="e.g. Taking 3 days for personal family commitments. Task deliverables are aligned with Sarah."
                  className="w-full px-3 py-2 rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                />
              </div>

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowLeaveModal(false)}
                  className="px-3 py-1.5 rounded-lg border border-[#EAEAEA] dark:border-[#303030] text-neutral-700 dark:text-neutral-300 hover:bg-black/5 dark:hover:bg-white/5"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={leaveLoading}
                  className="px-3.5 py-1.5 rounded-lg bg-[#202020] text-white dark:bg-white dark:text-[#202020] font-medium hover:opacity-90 disabled:opacity-50"
                >
                  {leaveLoading ? "Submitting..." : "Send Request"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
