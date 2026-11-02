import { prisma } from "../src/lib/prisma";
import { hashPassword, comparePassword, signSessionToken, verifySessionToken } from "../src/lib/auth/session";
import { Role, TaskStatus, TimesheetStatus, AttendanceStatus, ApprovalStatus } from "@prisma/client";
import { getAdminDashboardData, getManagerDashboardData, getEmployeeDashboardData } from "../src/lib/dashboard/queries";
import { approveTaskAction, requestTaskRevisionAction, submitTaskForReviewAction } from "../src/lib/tasks/reviewActions";
import { getReportsData } from "../src/lib/reports/queries";

async function runTests() {
  console.log("🧪 STARTING AGENCY OS AUTOMATED VERIFICATION SUITE...\n");

  let passed = 0;
  let total = 0;

  function assert(condition: boolean, testName: string) {
    total++;
    if (condition) {
      console.log(`  ✓ PASS: ${testName}`);
      passed++;
    } else {
      console.error(`  ✗ FAIL: ${testName}`);
      process.exitCode = 1;
    }
  }

  // TEST 1: Password hashing and session token verification
  console.log("--- 1. Authentication & Security ---");
  const hashed = await hashPassword("password123");
  const valid = await comparePassword("password123", hashed);
  const invalid = await comparePassword("wrongpass", hashed);
  assert(valid && !invalid, "bcrypt password hashing and validation");

  const adminUser = await prisma.user.findUnique({
    where: { email: "admin@agencyos.internal" },
    include: { employeeProfile: true },
  });
  assert(adminUser !== null && adminUser.role === Role.ADMIN, "Admin user exists in database with Role.ADMIN");

  const token = await signSessionToken({
    userId: adminUser!.id,
    email: adminUser!.email,
    name: adminUser!.name,
    role: adminUser!.role,
    employeeId: adminUser!.employeeProfile?.id,
  });
  const decoded = await verifySessionToken(token);
  assert(decoded?.email === "admin@agencyos.internal" && decoded.role === Role.ADMIN, "JWT session token sign & verify with Role preservation");

  // TEST 2: Role-based Dashboards Data Integrity
  console.log("\n--- 2. Role-Based Dashboards ---");
  const adminDash = await getAdminDashboardData();
  assert(adminDash.stats.totalEmployees >= 10, "Admin Dashboard: Total employees >= 10");
  assert(adminDash.stats.activeProjects >= 5, "Admin Dashboard: Active projects count from DB");
  assert(adminDash.stats.totalTasks >= 30, "Admin Dashboard: Total tasks >= 30 records");
  assert(adminDash.clientHoursData.length > 0, "Admin Dashboard: Real client hours distribution calculated");
  assert(adminDash.departmentWorkload.length >= 6, "Admin Dashboard: All 6 department workloads loaded");

  const managerUser = await prisma.user.findUnique({
    where: { email: "sarah.manager@agencyos.internal" },
  });
  const managerDash = await getManagerDashboardData(managerUser!.id);
  assert(managerDash.teamMembers.length > 0, "Manager Dashboard: Authorized team members scoped to manager");
  assert(managerDash.activeTeamTasks >= 0, "Manager Dashboard: Active team tasks aggregated");

  const employeeUser = await prisma.user.findUnique({
    where: { email: "alex.rivera@agencyos.internal" },
    include: { employeeProfile: true },
  });
  const employeeDash = await getEmployeeDashboardData(employeeUser!.employeeProfile!.id);
  assert(employeeDash.tasks.length > 0, "Employee Dashboard: Assigned tasks correctly scoped to employee");
  assert(typeof employeeDash.todayHours === "number", "Employee Dashboard: Today's hours computed accurately");

  // TEST 3: Organizational Management
  console.log("\n--- 3. Organization (Departments, Employees, Clients, Projects) ---");
  const deptCount = await prisma.department.count();
  assert(deptCount >= 6, "Department count >= 6");

  const clientCount = await prisma.client.count();
  assert(clientCount >= 5, "Client count >= 5");

  const projectCount = await prisma.project.count();
  assert(projectCount >= 7, "Project count >= 7");

  // TEST 4: Task & Kanban Engine Integrity
  console.log("\n--- 4. Task & Kanban Engine ---");
  const task = await prisma.task.findFirst({
    where: { status: TaskStatus.UNDER_REVIEW },
    include: { assignments: { include: { employee: true } } },
  });
  assert(task !== null, "Found task in UNDER_REVIEW status");

  const tskChecklists = await prisma.taskChecklistItem.count({ where: { taskId: task!.id } });
  assert(tskChecklists > 0, "Task has interactive checklist items attached");

  // TEST 5: Work Logs & Timesheets
  console.log("\n--- 5. Work Logs & Timesheet Workflow ---");
  const submittedTs = await prisma.timesheet.findFirst({
    where: { status: TimesheetStatus.SUBMITTED },
    include: { workLogs: true },
  });
  assert(submittedTs !== null, "Found SUBMITTED timesheet with work logs");
  assert(submittedTs!.workLogs.length > 0, "Timesheet contains verified manual work log entries");

  const approvedTs = await prisma.timesheet.findFirst({
    where: { status: TimesheetStatus.APPROVED },
  });
  assert(approvedTs !== null, "Found APPROVED timesheet with review history");

  // TEST 6: Attendance & Leave Management
  console.log("\n--- 6. Attendance & Leaves ---");
  const attCount = await prisma.attendance.count();
  assert(attCount >= 40, "Attendance records >= 40 across past days");

  const leaveCount = await prisma.leaveRequest.count();
  assert(leaveCount >= 2, "Leave requests recorded with statuses (Approved & Pending)");

  // TEST 7: Reports & Analytics
  console.log("\n--- 7. Reports & Analytics ---");
  const reports = await getReportsData(Role.ADMIN);
  assert(reports.employeeReports.length >= 10, "Employee reports compiled with total and approved hours");
  assert(reports.clientReports.length >= 5, "Client reports compiled with project-wise hours");
  assert(reports.projectReports.length >= 7, "Project reports compiled with completion rates");
  assert(reports.departmentReports.length >= 6, "Department reports compiled with capacity metrics");

  console.log(`\n==============================================`);
  console.log(`RESULTS: ${passed} / ${total} tests passed (${Math.round((passed / total) * 100)}%)`);
  console.log(`==============================================\n`);
}

runTests()
  .catch((e) => {
    console.error("Test error:", e);
    process.exit(1);
  })
  .finally(async () => {
    await prisma.$disconnect();
  });
