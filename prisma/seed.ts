import { PrismaClient, Role, EmploymentStatus, ProjectStatus, Priority, TaskStatus, TimesheetStatus, AttendanceStatus, LeaveType, ApprovalStatus } from "@prisma/client";
import bcrypt from "bcryptjs";

const prisma = new PrismaClient();

async function main() {
  console.log("🌱 Cleaning existing data...");
  await prisma.activityLog.deleteMany({});
  await prisma.notification.deleteMany({});
  await prisma.attendanceCorrection.deleteMany({});
  await prisma.attendance.deleteMany({});
  await prisma.leaveRequest.deleteMany({});
  await prisma.taskReviewHistory.deleteMany({});
  await prisma.taskAttachment.deleteMany({});
  await prisma.taskComment.deleteMany({});
  await prisma.taskChecklistItem.deleteMany({});
  await prisma.workLog.deleteMany({});
  await prisma.timesheet.deleteMany({});
  await prisma.taskAssignment.deleteMany({});
  await prisma.task.deleteMany({});
  await prisma.projectDepartment.deleteMany({});
  await prisma.project.deleteMany({});
  await prisma.client.deleteMany({});
  await prisma.employee.deleteMany({});
  await prisma.department.deleteMany({});
  await prisma.user.deleteMany({});

  console.log("🔑 Hashing default password...");
  const passwordHash = await bcrypt.hash("password123", 10);

  // 1. Create Departments
  console.log("🏢 Creating departments...");
  const deptData = [
    { name: "Web Development", description: "Full-stack web and cloud applications engineering." },
    { name: "UI/UX & Graphic Design", description: "Product design, brand identities, and visual assets." },
    { name: "Social Media Marketing", description: "Organic growth, community engagement, and viral campaigns." },
    { name: "Performance Marketing", description: "PPC, Google Ads, Meta Ads, and ROAS optimization." },
    { name: "Video Production & Editing", description: "Motion graphics, reels, commercials, and podcasts." },
    { name: "SEO & Content Strategy", description: "Technical SEO, blog content, and organic visibility." },
  ];

  const departments: Record<string, any> = {};
  for (const d of deptData) {
    departments[d.name] = await prisma.department.create({ data: d });
  }

  // 2. Create Users & Employees
  console.log("👥 Creating users and employees...");
  // 1 Admin
  const adminUser = await prisma.user.create({
    data: {
      email: "admin@agencyos.internal",
      name: "Marcus Vance",
      passwordHash,
      role: Role.ADMIN,
      avatar: "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=150&auto=format&fit=crop&q=80",
    },
  });

  const adminEmployee = await prisma.employee.create({
    data: {
      userId: adminUser.id,
      employeeId: "EMP-001",
      phone: "+1 (555) 019-2831",
      designation: "Managing Director & Founder",
      employmentStatus: EmploymentStatus.FULL_TIME,
      departmentId: departments["Web Development"].id,
      joiningDate: new Date("2023-01-15"),
      hourlyRate: 150,
    },
  });

  // 2 Managers
  const mgr1User = await prisma.user.create({
    data: {
      email: "sarah.manager@agencyos.internal",
      name: "Sarah Chen",
      passwordHash,
      role: Role.MANAGER,
      avatar: "https://images.unsplash.com/photo-1580489944761-15a19d654956?w=150&auto=format&fit=crop&q=80",
    },
  });

  const mgr1Employee = await prisma.employee.create({
    data: {
      userId: mgr1User.id,
      employeeId: "EMP-002",
      phone: "+1 (555) 014-9922",
      designation: "Head of Engineering",
      employmentStatus: EmploymentStatus.FULL_TIME,
      departmentId: departments["Web Development"].id,
      reportingManagerId: adminEmployee.id,
      joiningDate: new Date("2023-03-01"),
      hourlyRate: 95,
    },
  });

  // Update Web Dev dept head
  await prisma.department.update({
    where: { id: departments["Web Development"].id },
    data: { headId: mgr1User.id },
  });

  const mgr2User = await prisma.user.create({
    data: {
      email: "david.manager@agencyos.internal",
      name: "David Ross",
      passwordHash,
      role: Role.MANAGER,
      avatar: "https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=150&auto=format&fit=crop&q=80",
    },
  });

  const mgr2Employee = await prisma.employee.create({
    data: {
      userId: mgr2User.id,
      employeeId: "EMP-003",
      phone: "+1 (555) 018-4411",
      designation: "Creative & Marketing Director",
      employmentStatus: EmploymentStatus.FULL_TIME,
      departmentId: departments["UI/UX & Graphic Design"].id,
      reportingManagerId: adminEmployee.id,
      joiningDate: new Date("2023-04-15"),
      hourlyRate: 90,
    },
  });

  await prisma.department.update({
    where: { id: departments["UI/UX & Graphic Design"].id },
    data: { headId: mgr2User.id },
  });

  // 8 Employees
  const employeeSeedData = [
    {
      name: "Alex Rivera",
      email: "alex.rivera@agencyos.internal",
      empId: "EMP-004",
      dept: "Web Development",
      designation: "Senior Frontend Engineer",
      mgrId: mgr1Employee.id,
      rate: 70,
      avatar: "https://images.unsplash.com/photo-1500648767791-00dcc994a43e?w=150&auto=format&fit=crop&q=80",
    },
    {
      name: "Elena Rostova",
      email: "elena.rostova@agencyos.internal",
      empId: "EMP-005",
      dept: "Web Development",
      designation: "Backend & Cloud Engineer",
      mgrId: mgr1Employee.id,
      rate: 68,
      avatar: "https://images.unsplash.com/photo-1573496359142-b8d87734a5a2?w=150&auto=format&fit=crop&q=80",
    },
    {
      name: "Liam O'Connor",
      email: "liam.oconnor@agencyos.internal",
      empId: "EMP-006",
      dept: "UI/UX & Graphic Design",
      designation: "Product Designer",
      mgrId: mgr2Employee.id,
      rate: 65,
      avatar: "https://images.unsplash.com/photo-1492562080023-ab3db95bfbce?w=150&auto=format&fit=crop&q=80",
    },
    {
      name: "Maya Patel",
      email: "maya.patel@agencyos.internal",
      empId: "EMP-007",
      dept: "UI/UX & Graphic Design",
      designation: "Visual & Brand Designer",
      mgrId: mgr2Employee.id,
      rate: 60,
      avatar: "https://images.unsplash.com/photo-1544005313-94ddf0286df2?w=150&auto=format&fit=crop&q=80",
    },
    {
      name: "Jordan Taylor",
      email: "jordan.taylor@agencyos.internal",
      empId: "EMP-008",
      dept: "Social Media Marketing",
      designation: "Social Media Strategist",
      mgrId: mgr2Employee.id,
      rate: 55,
      avatar: "https://images.unsplash.com/photo-1517841905240-472988babdf9?w=150&auto=format&fit=crop&q=80",
    },
    {
      name: "Chloe Bennett",
      email: "chloe.bennett@agencyos.internal",
      empId: "EMP-009",
      dept: "Performance Marketing",
      designation: "Paid Ads Specialist",
      mgrId: mgr2Employee.id,
      rate: 65,
      avatar: "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=150&auto=format&fit=crop&q=80",
    },
    {
      name: "Noah Kim",
      email: "noah.kim@agencyos.internal",
      empId: "EMP-010",
      dept: "Video Production & Editing",
      designation: "Motion Designer & Video Editor",
      mgrId: mgr2Employee.id,
      rate: 60,
      avatar: "https://images.unsplash.com/photo-1506794778202-cad84cf45f1d?w=150&auto=format&fit=crop&q=80",
    },
    {
      name: "Zoe Martinez",
      email: "zoe.martinez@agencyos.internal",
      empId: "EMP-011",
      dept: "SEO & Content Strategy",
      designation: "Content & Copy Lead",
      mgrId: mgr2Employee.id,
      rate: 52,
      avatar: "https://images.unsplash.com/photo-1517841905240-472988babdf9?w=150&auto=format&fit=crop&q=80",
    },
  ];

  const employees: Record<string, any> = {
    admin: adminEmployee,
    sarah: mgr1Employee,
    david: mgr2Employee,
  };

  for (const e of employeeSeedData) {
    const user = await prisma.user.create({
      data: {
        email: e.email,
        name: e.name,
        passwordHash,
        role: Role.EMPLOYEE,
        avatar: e.avatar,
      },
    });

    const emp = await prisma.employee.create({
      data: {
        userId: user.id,
        employeeId: e.empId,
        phone: "+1 (555) 012-" + Math.floor(1000 + Math.random() * 9000),
        designation: e.designation,
        employmentStatus: EmploymentStatus.FULL_TIME,
        departmentId: departments[e.dept].id,
        reportingManagerId: e.mgrId,
        joiningDate: new Date("2023-06-01"),
        hourlyRate: e.rate,
      },
      include: { user: true },
    });

    employees[e.empId] = emp;
  }

  // 3. Create 5 Clients
  console.log("🤝 Creating clients...");
  const clientData = [
    {
      name: "Acme Fintech Solutions",
      companyName: "Acme Financial Inc.",
      contactPerson: "Jonathan Sterling",
      email: "j.sterling@acmefintech.io",
      phone: "+1 (415) 890-1200",
      website: "https://acmefintech.io",
      address: "500 Howard St, San Francisco, CA",
      status: "ACTIVE",
      notes: "High value enterprise client. Fast turnaround expected for marketing and web overhaul.",
      accountManagerId: mgr1User.id,
    },
    {
      name: "Lumina Health & Wellness",
      companyName: "Lumina Brands LLC",
      contactPerson: "Claire Dupont",
      email: "claire@luminahealth.co",
      phone: "+1 (212) 440-9988",
      website: "https://luminahealth.co",
      address: "120 Broadway, New York, NY",
      status: "ACTIVE",
      notes: "Consumer health D2C brand. Focus on Instagram, TikTok, and Meta Ad conversions.",
      accountManagerId: mgr2User.id,
    },
    {
      name: "Apex HyperScale Cloud",
      companyName: "Apex Cloud Networks",
      contactPerson: "Dr. Vikram Sethi",
      email: "vikram@apexcloud.net",
      phone: "+1 (206) 771-3321",
      website: "https://apexcloud.net",
      address: "400 Pine St, Seattle, WA",
      status: "ACTIVE",
      notes: "Cloud infrastructure SaaS. Technical content, developer documentation, and dashboard UI.",
      accountManagerId: adminUser.id,
    },
    {
      name: "Velocita Urban Mobility",
      companyName: "Velocita Motors Corp",
      contactPerson: "Alessandra Rossi",
      email: "alessandra@velocitamobility.com",
      phone: "+1 (310) 902-8811",
      website: "https://velocitamobility.com",
      address: "10250 Constellation Blvd, Los Angeles, CA",
      status: "ACTIVE",
      notes: "EV micromobility startup preparing for Series B product rollout.",
      accountManagerId: mgr2User.id,
    },
    {
      name: "Solace Hospitality Group",
      companyName: "Solace Boutique Hotels",
      contactPerson: "Julian Mercer",
      email: "julian@solacehotels.com",
      phone: "+1 (305) 551-7700",
      website: "https://solacehotels.com",
      address: "1100 Collins Ave, Miami Beach, FL",
      status: "ACTIVE",
      notes: "Luxury lifestyle resort chain. High-end video production and brand aesthetic.",
      accountManagerId: mgr2User.id,
    },
  ];

  const clients: Record<string, any> = {};
  for (const c of clientData) {
    clients[c.name] = await prisma.client.create({ data: c });
  }

  // 4. Create Projects
  console.log("📁 Creating projects...");
  const projectData = [
    {
      name: "Customer Portal Redesign",
      clientKey: "Acme Fintech Solutions",
      managerId: mgr1User.id,
      status: ProjectStatus.ACTIVE,
      priority: Priority.HIGH,
      estimatedHours: 240,
      budget: 35000,
      startDate: new Date("2026-09-01"),
      deadline: new Date("2026-12-15"),
      description: "Modernizing the customer self-service web portal with Next.js and Tailwind.",
      departments: ["Web Development", "UI/UX & Graphic Design"],
    },
    {
      name: "Q4 Growth & Acquisition Campaign",
      clientKey: "Acme Fintech Solutions",
      managerId: mgr2User.id,
      status: ProjectStatus.ACTIVE,
      priority: Priority.URGENT,
      estimatedHours: 120,
      budget: 18000,
      startDate: new Date("2026-10-01"),
      deadline: new Date("2026-11-30"),
      description: "High-intent PPC search and LinkedIn Ads campaign for high-net-worth investors.",
      departments: ["Performance Marketing", "Social Media Marketing"],
    },
    {
      name: "D2C Brand Refresh & Packaging",
      clientKey: "Lumina Health & Wellness",
      managerId: mgr2User.id,
      status: ProjectStatus.ACTIVE,
      priority: Priority.MEDIUM,
      estimatedHours: 160,
      budget: 22000,
      startDate: new Date("2026-09-15"),
      deadline: new Date("2026-11-20"),
      description: "Complete redesign of packaging labels and visual identity for new organic supplement line.",
      departments: ["UI/UX & Graphic Design", "Video Production & Editing"],
    },
    {
      name: "Black Friday Social Video Series",
      clientKey: "Lumina Health & Wellness",
      managerId: mgr2User.id,
      status: ProjectStatus.ACTIVE,
      priority: Priority.HIGH,
      estimatedHours: 90,
      budget: 14000,
      startDate: new Date("2026-10-15"),
      deadline: new Date("2026-11-25"),
      description: "15 high-energy short-form video reels showcasing testimonials and product unboxing.",
      departments: ["Video Production & Editing", "Social Media Marketing"],
    },
    {
      name: "Developer Documentation Hub",
      clientKey: "Apex HyperScale Cloud",
      managerId: mgr1User.id,
      status: ProjectStatus.ACTIVE,
      priority: Priority.MEDIUM,
      estimatedHours: 180,
      budget: 28000,
      startDate: new Date("2026-08-01"),
      deadline: new Date("2026-12-01"),
      description: "Interactive documentation portal with code playgrounds and API references.",
      departments: ["Web Development", "SEO & Content Strategy"],
    },
    {
      name: "E-Scooter Companion Mobile Web App",
      clientKey: "Velocita Urban Mobility",
      managerId: mgr1User.id,
      status: ProjectStatus.ACTIVE,
      priority: Priority.HIGH,
      estimatedHours: 280,
      budget: 42000,
      startDate: new Date("2026-09-01"),
      deadline: new Date("2026-12-31"),
      description: "PWA app allowing riders to locate chargers, monitor battery levels, and unlock bikes.",
      departments: ["Web Development", "UI/UX & Graphic Design"],
    },
    {
      name: "Winter Escape Promotional Campaign",
      clientKey: "Solace Hospitality Group",
      managerId: mgr2User.id,
      status: ProjectStatus.ACTIVE,
      priority: Priority.MEDIUM,
      estimatedHours: 140,
      budget: 20000,
      startDate: new Date("2026-10-01"),
      deadline: new Date("2026-11-30"),
      description: "Cinematic drone video ads and targeted Meta campaigns for winter resort getaways.",
      departments: ["Video Production & Editing", "Performance Marketing"],
    },
  ];

  const projects: Record<string, any> = {};
  for (const p of projectData) {
    const createdProject = await prisma.project.create({
      data: {
        name: p.name,
        clientId: clients[p.clientKey].id,
        projectManagerId: p.managerId,
        status: p.status,
        priority: p.priority,
        estimatedHours: p.estimatedHours,
        budget: p.budget,
        startDate: p.startDate,
        deadline: p.deadline,
        description: p.description,
        departments: {
          create: p.departments.map((dName) => ({
            departmentId: departments[dName].id,
          })),
        },
      },
    });
    projects[p.name] = createdProject;
  }

  // 5. Create 32 Tasks across all statuses
  console.log("📝 Creating tasks with assignments and checklists...");
  const rawTasks = [
    // Customer Portal Redesign
    {
      code: "TSK-101",
      title: "Design Figma Component Library & Design Tokens",
      proj: "Customer Portal Redesign",
      dept: "UI/UX & Graphic Design",
      priority: Priority.HIGH,
      status: TaskStatus.COMPLETED,
      est: 35,
      assignees: ["EMP-006", "EMP-007"],
      desc: "Establish cohesive typography, input styles, buttons, and responsive grid layout in Figma.",
    },
    {
      code: "TSK-102",
      title: "Implement Authentication & Multi-Factor Login Flow",
      proj: "Customer Portal Redesign",
      dept: "Web Development",
      priority: Priority.URGENT,
      status: TaskStatus.COMPLETED,
      est: 28,
      assignees: ["EMP-004", "EMP-005"],
      desc: "Setup NextAuth with OAuth providers and TOTP two-factor verification.",
    },
    {
      code: "TSK-103",
      title: "Develop Portfolio Dashboard & Financial Chart Widgets",
      proj: "Customer Portal Redesign",
      dept: "Web Development",
      priority: Priority.HIGH,
      status: TaskStatus.IN_PROGRESS,
      est: 40,
      assignees: ["EMP-004"],
      desc: "Interactive Recharts line and bar graphs showing asset allocation and weekly profit trends.",
    },
    {
      code: "TSK-104",
      title: "Wire Transaction History Table with Server Pagination",
      proj: "Customer Portal Redesign",
      dept: "Web Development",
      priority: Priority.MEDIUM,
      status: TaskStatus.UNDER_REVIEW,
      est: 20,
      assignees: ["EMP-005"],
      desc: "Support filtering by date range, transaction type, and CSV export.",
    },
    {
      code: "TSK-105",
      title: "Security & Penetration Audit of API Endpoints",
      proj: "Customer Portal Redesign",
      dept: "Web Development",
      priority: Priority.HIGH,
      status: TaskStatus.ASSIGNED,
      est: 24,
      assignees: ["EMP-005"],
      desc: "Run vulnerability scans and rate limit checks across all financial transaction endpoints.",
    },
    {
      code: "TSK-106",
      title: "User Profile Settings & Notification Preferences UI",
      proj: "Customer Portal Redesign",
      dept: "UI/UX & Graphic Design",
      priority: Priority.LOW,
      status: TaskStatus.BACKLOG,
      est: 16,
      assignees: ["EMP-006"],
      desc: "Manage email notifications, SMS alerts, and personal details.",
    },

    // Q4 Growth & Acquisition Campaign
    {
      code: "TSK-107",
      title: "Conduct High-Net-Worth Keyword Research & Competitor Analysis",
      proj: "Q4 Growth & Acquisition Campaign",
      dept: "Performance Marketing",
      priority: Priority.HIGH,
      status: TaskStatus.COMPLETED,
      est: 18,
      assignees: ["EMP-009"],
      desc: "Identify top conversion keywords with high intent across Google Ads and Bing.",
    },
    {
      code: "TSK-108",
      title: "Draft Ad Copy Variations for LinkedIn Sponsored InMail",
      proj: "Q4 Growth & Acquisition Campaign",
      dept: "SEO & Content Strategy",
      priority: Priority.MEDIUM,
      status: TaskStatus.UNDER_REVIEW,
      est: 12,
      assignees: ["EMP-011"],
      desc: "Write 6 distinct hooks targeting family office managers and fintech executives.",
    },
    {
      code: "TSK-109",
      title: "Setup Google Ads Search Campaigns & Negative Keyword Lists",
      proj: "Q4 Growth & Acquisition Campaign",
      dept: "Performance Marketing",
      priority: Priority.URGENT,
      status: TaskStatus.IN_PROGRESS,
      est: 22,
      assignees: ["EMP-009"],
      desc: "Configure bidding strategies, conversion pixel tracking, and custom UTM parameters.",
    },
    {
      code: "TSK-110",
      title: "Weekly Conversion Optimization & Retargeting Setup",
      proj: "Q4 Growth & Acquisition Campaign",
      dept: "Performance Marketing",
      priority: Priority.MEDIUM,
      status: TaskStatus.ASSIGNED,
      est: 15,
      assignees: ["EMP-009"],
      desc: "Review cost-per-lead and optimize ad creative schedules.",
    },

    // D2C Brand Refresh & Packaging
    {
      code: "TSK-111",
      title: "Design Bottle Label Packaging Prototypes (3 Flavors)",
      proj: "D2C Brand Refresh & Packaging",
      dept: "UI/UX & Graphic Design",
      priority: Priority.URGENT,
      status: TaskStatus.REVISION_REQUIRED,
      est: 30,
      assignees: ["EMP-007"],
      desc: "Create print-ready vector dielines with CMYK specifications and foil-stamp callouts.",
    },
    {
      code: "TSK-112",
      title: "3D Product Renderings for E-commerce PDP Page",
      proj: "D2C Brand Refresh & Packaging",
      dept: "UI/UX & Graphic Design",
      priority: Priority.HIGH,
      status: TaskStatus.IN_PROGRESS,
      est: 25,
      assignees: ["EMP-006", "EMP-007"],
      desc: "Render high-resolution 4K product visuals on clean neutral backgrounds.",
    },
    {
      code: "TSK-113",
      title: "Write Brand Story & Product Benefit Copy",
      proj: "D2C Brand Refresh & Packaging",
      dept: "SEO & Content Strategy",
      priority: Priority.MEDIUM,
      status: TaskStatus.COMPLETED,
      est: 14,
      assignees: ["EMP-011"],
      desc: "Craft compelling brand narrative emphasizing clean ingredients and clinical testing.",
    },
    {
      code: "TSK-114",
      title: "Brand Style Guide Documentation (Colors, Type, Imagery)",
      proj: "D2C Brand Refresh & Packaging",
      dept: "UI/UX & Graphic Design",
      priority: Priority.LOW,
      status: TaskStatus.BACKLOG,
      est: 20,
      assignees: ["EMP-006"],
      desc: "Comprehensive 24-page brand book for external agency partners.",
    },

    // Black Friday Social Video Series
    {
      code: "TSK-115",
      title: "Storyboard 15 Short-Form TikTok & Instagram Reels",
      proj: "Black Friday Social Video Series",
      dept: "Video Production & Editing",
      priority: Priority.HIGH,
      status: TaskStatus.COMPLETED,
      est: 20,
      assignees: ["EMP-010"],
      desc: "Visual script detailing shot list, hook pacing, on-screen text, and audio cues.",
    },
    {
      code: "TSK-116",
      title: "Video Editing: Fast-Cut Lifestyle & Unboxing Reel #1-5",
      proj: "Black Friday Social Video Series",
      dept: "Video Production & Editing",
      priority: Priority.URGENT,
      status: TaskStatus.UNDER_REVIEW,
      est: 26,
      assignees: ["EMP-010"],
      desc: "Add energetic transitions, dynamic captions, and royalty-free trending beat.",
    },
    {
      code: "TSK-117",
      title: "Motion Graphics Lower Thirds & Discount Banner Overlays",
      proj: "Black Friday Social Video Series",
      dept: "Video Production & Editing",
      priority: Priority.MEDIUM,
      status: TaskStatus.IN_PROGRESS,
      est: 18,
      assignees: ["EMP-010"],
      desc: "Create After Effects motion graphic templates for 40% OFF sale badges.",
    },
    {
      code: "TSK-118",
      title: "Influencer Content Splicing & Social Repurposing",
      proj: "Black Friday Social Video Series",
      dept: "Social Media Marketing",
      priority: Priority.LOW,
      status: TaskStatus.ASSIGNED,
      est: 16,
      assignees: ["EMP-008"],
      desc: "Cut raw influencer footage into 9:16 vertical stories with swipe-up CTAs.",
    },

    // Developer Documentation Hub
    {
      code: "TSK-119",
      title: "Nextra / Starlight Markdown Engine Integration",
      proj: "Developer Documentation Hub",
      dept: "Web Development",
      priority: Priority.HIGH,
      status: TaskStatus.COMPLETED,
      est: 24,
      assignees: ["EMP-004"],
      desc: "Configure MDX syntax highlighting, copyable code blocks, and search indexing.",
    },
    {
      code: "TSK-120",
      title: "Write Getting Started & SDK Quickstart Guides",
      proj: "Developer Documentation Hub",
      dept: "SEO & Content Strategy",
      priority: Priority.HIGH,
      status: TaskStatus.IN_PROGRESS,
      est: 28,
      assignees: ["EMP-011"],
      desc: "Step-by-step tutorial for Node.js, Python, and Go SDK installation and API calls.",
    },
    {
      code: "TSK-121",
      title: "OpenAPI Specification Interactive Sandbox",
      proj: "Developer Documentation Hub",
      dept: "Web Development",
      priority: Priority.MEDIUM,
      status: TaskStatus.ASSIGNED,
      est: 22,
      assignees: ["EMP-005"],
      desc: "Embed Swagger/Scalar interactive endpoint tester for real-time authentication checks.",
    },
    {
      code: "TSK-122",
      title: "Technical SEO Audit & Sitemap Automation",
      proj: "Developer Documentation Hub",
      dept: "SEO & Content Strategy",
      priority: Priority.LOW,
      status: TaskStatus.BACKLOG,
      est: 10,
      assignees: ["EMP-011"],
      desc: "Verify canonical tags, OpenGraph previews, and automated XML sitemap generation.",
    },

    // E-Scooter Companion Mobile Web App
    {
      code: "TSK-123",
      title: "Mapbox GL Fleet Tracking & Geospatial Clustering",
      proj: "E-Scooter Companion Mobile Web App",
      dept: "Web Development",
      priority: Priority.URGENT,
      status: TaskStatus.IN_PROGRESS,
      est: 38,
      assignees: ["EMP-004", "EMP-005"],
      desc: "High-performance vector tile rendering of scooter locations and geofenced zones.",
    },
    {
      code: "TSK-124",
      title: "Bluetooth Low Energy (Web BLE) Unlock Protocol Prototype",
      proj: "E-Scooter Companion Mobile Web App",
      dept: "Web Development",
      priority: Priority.HIGH,
      status: TaskStatus.UNDER_REVIEW,
      est: 32,
      assignees: ["EMP-005"],
      desc: "Handshake encryption and command sending over Web Bluetooth API.",
    },
    {
      code: "TSK-125",
      title: "Mobile Ride Screen & Speedometer UI",
      proj: "E-Scooter Companion Mobile Web App",
      dept: "UI/UX & Graphic Design",
      priority: Priority.HIGH,
      status: TaskStatus.COMPLETED,
      est: 22,
      assignees: ["EMP-006"],
      desc: "Dark mode high-contrast ride dashboard showing speed, battery percent, and trip elapsed time.",
    },
    {
      code: "TSK-126",
      title: "Apple Pay & Google Pay Mobile Checkout Integration",
      proj: "E-Scooter Companion Mobile Web App",
      dept: "Web Development",
      priority: Priority.MEDIUM,
      status: TaskStatus.ASSIGNED,
      est: 20,
      assignees: ["EMP-004"],
      desc: "Instant wallet top-up using Payment Request API.",
    },
    {
      code: "TSK-127",
      title: "Offline PWA Service Worker & Caching Strategy",
      proj: "E-Scooter Companion Mobile Web App",
      dept: "Web Development",
      priority: Priority.LOW,
      status: TaskStatus.BACKLOG,
      est: 15,
      assignees: ["EMP-004"],
      desc: "Ensure seamless recovery when riders enter underground garages or cellular dead zones.",
    },

    // Winter Escape Promotional Campaign
    {
      code: "TSK-128",
      title: "Aerial 4K Drone Footage Color Grading & Stabilization",
      proj: "Winter Escape Promotional Campaign",
      dept: "Video Production & Editing",
      priority: Priority.HIGH,
      status: TaskStatus.COMPLETED,
      est: 22,
      assignees: ["EMP-010"],
      desc: "DaVinci Resolve color grading to produce warm luxury aesthetic over snowy mountain chalets.",
    },
    {
      code: "TSK-129",
      title: "Meta Ads Dynamic Creative Setup (Carousel & Stories)",
      proj: "Winter Escape Promotional Campaign",
      dept: "Performance Marketing",
      priority: Priority.HIGH,
      status: TaskStatus.IN_PROGRESS,
      est: 18,
      assignees: ["EMP-009"],
      desc: "A/B test 5 imagery hooks and 3 headline variants targeting travel enthusiasts in the Northeast.",
    },
    {
      code: "TSK-130",
      title: "Curate Luxury Travel Influencer Collaboration List",
      proj: "Winter Escape Promotional Campaign",
      dept: "Social Media Marketing",
      priority: Priority.MEDIUM,
      status: TaskStatus.UNDER_REVIEW,
      est: 14,
      assignees: ["EMP-008"],
      desc: "Outreach list of 25 vetted travel creators with authentic engagement metrics.",
    },
    {
      code: "TSK-131",
      title: "Landing Page CRO Audit & Speed Optimization",
      proj: "Winter Escape Promotional Campaign",
      dept: "Web Development",
      priority: Priority.MEDIUM,
      status: TaskStatus.REVISION_REQUIRED,
      est: 16,
      assignees: ["EMP-004"],
      desc: "Audit booking engine page load speed and improve mobile conversion funnels.",
    },
    {
      code: "TSK-132",
      title: "Post-Campaign Analytics & ROAS Attribution Report",
      proj: "Winter Escape Promotional Campaign",
      dept: "Performance Marketing",
      priority: Priority.LOW,
      status: TaskStatus.BACKLOG,
      est: 12,
      assignees: ["EMP-009"],
      desc: "Full breakdown of booking revenue attributed to paid channels vs organic.",
    },
  ];

  const tasksMap: Record<string, any> = {};

  for (const t of rawTasks) {
    const task = await prisma.task.create({
      data: {
        taskId: t.code,
        title: t.title,
        description: t.desc,
        projectId: projects[t.proj].id,
        departmentId: departments[t.dept].id,
        priority: t.priority,
        status: t.status,
        estimatedHours: t.est,
        startDate: new Date("2026-10-15"),
        dueDate: new Date("2026-11-15"),
        createdById: mgr1User.id,
        assignments: {
          create: t.assignees.map((empCode) => ({
            employeeId: employees[empCode].id,
          })),
        },
        checklist: {
          create: [
            { title: "Review requirements and client brief", isCompleted: true, sortOrder: 1 },
            { title: "Produce initial draft or technical implementation", isCompleted: t.status !== TaskStatus.BACKLOG && t.status !== TaskStatus.ASSIGNED, sortOrder: 2 },
            { title: "Conduct self-review & QA checks", isCompleted: t.status === TaskStatus.COMPLETED || t.status === TaskStatus.UNDER_REVIEW, sortOrder: 3 },
            { title: "Manager final review & client sign-off", isCompleted: t.status === TaskStatus.COMPLETED, sortOrder: 4 },
          ],
        },
      },
    });
    tasksMap[t.code] = task;

    // Add comments to some tasks
    if (t.status === TaskStatus.UNDER_REVIEW) {
      await prisma.taskComment.create({
        data: {
          taskId: task.id,
          userId: employees[t.assignees[0]].userId,
          content: "I have completed all core deliverables and verified against the checklist. Submitting for your review!",
        },
      });
      await prisma.taskReviewHistory.create({
        data: {
          taskId: task.id,
          reviewerId: mgr1User.id,
          action: "SUBMITTED",
          comments: "Ready for managerial review.",
        },
      });
    } else if (t.status === TaskStatus.REVISION_REQUIRED) {
      await prisma.taskComment.create({
        data: {
          taskId: task.id,
          userId: mgr2User.id,
          content: "Great initial version! However, the client requested higher contrast on the brand primary logo and tighter margins on mobile. Please revise.",
        },
      });
      await prisma.taskReviewHistory.create({
        data: {
          taskId: task.id,
          reviewerId: mgr2User.id,
          action: "REVISION_REQUESTED",
          comments: "Need adjustments to mobile margins and color contrast.",
        },
      });
    } else if (t.status === TaskStatus.COMPLETED) {
      await prisma.taskReviewHistory.create({
        data: {
          taskId: task.id,
          reviewerId: mgr1User.id,
          action: "APPROVED",
          comments: "Approved! Exceptional work delivered ahead of schedule.",
        },
      });
    }
  }

  // 6. Create Timesheets and Work Logs
  console.log("⏱️ Creating work logs and timesheets...");
  // Create current week timesheet for Alex Rivera (EMP-004)
  const currentWeekStart = new Date("2026-10-26T00:00:00.000Z");
  const currentWeekEnd = new Date("2026-11-01T23:59:59.000Z");

  const alexTimesheet = await prisma.timesheet.create({
    data: {
      employeeId: employees["EMP-004"].id,
      weekStartDate: currentWeekStart,
      weekEndDate: currentWeekEnd,
      status: TimesheetStatus.SUBMITTED,
      submittedAt: new Date("2026-11-01T17:30:00.000Z"),
    },
  });

  const previousWeekStart = new Date("2026-10-19T00:00:00.000Z");
  const previousWeekEnd = new Date("2026-10-25T23:59:59.000Z");

  const alexApprovedTimesheet = await prisma.timesheet.create({
    data: {
      employeeId: employees["EMP-004"].id,
      weekStartDate: previousWeekStart,
      weekEndDate: previousWeekEnd,
      status: TimesheetStatus.APPROVED,
      submittedAt: new Date("2026-10-25T18:00:00.000Z"),
      reviewedById: mgr1User.id,
      reviewedAt: new Date("2026-10-26T09:30:00.000Z"),
      managerComment: "All hours logged accurately. Great velocity on the frontend widgets.",
    },
  });

  // Create work logs for Alex
  const alexLogs = [
    {
      taskId: tasksMap["TSK-102"].id,
      date: new Date("2026-10-20"),
      hours: 6,
      minutes: 30,
      desc: "Implemented TOTP two-factor QR generation and verification handlers.",
      timesheetId: alexApprovedTimesheet.id,
    },
    {
      taskId: tasksMap["TSK-102"].id,
      date: new Date("2026-10-21"),
      hours: 7,
      minutes: 0,
      desc: "Configured NextAuth session cookies with strict SameSite protection.",
      timesheetId: alexApprovedTimesheet.id,
    },
    {
      taskId: tasksMap["TSK-103"].id,
      date: new Date("2026-10-27"),
      hours: 5,
      minutes: 30,
      desc: "Built Recharts area charts for portfolio balance over time.",
      timesheetId: alexTimesheet.id,
    },
    {
      taskId: tasksMap["TSK-103"].id,
      date: new Date("2026-10-28"),
      hours: 6,
      minutes: 0,
      desc: "Added date interval switching (1W, 1M, 1Y) and currency formatting tooltips.",
      timesheetId: alexTimesheet.id,
    },
    {
      taskId: tasksMap["TSK-123"].id,
      date: new Date("2026-10-29"),
      hours: 7,
      minutes: 30,
      desc: "Integrated Mapbox GL JS map canvas and custom vehicle pins.",
      timesheetId: alexTimesheet.id,
    },
  ];

  for (const log of alexLogs) {
    await prisma.workLog.create({
      data: {
        employeeId: employees["EMP-004"].id,
        taskId: log.taskId,
        workDate: log.date,
        hours: log.hours,
        minutes: log.minutes,
        description: log.desc,
        timesheetId: log.timesheetId,
      },
    });
  }

  // Add work logs for other employees so dashboard charts have rich multi-department data
  const extraLogs = [
    { emp: "EMP-005", task: "TSK-104", date: new Date("2026-10-28"), hours: 6, mins: 30, desc: "Created Postgres indexes for transaction timestamps and customer IDs." },
    { emp: "EMP-006", task: "TSK-101", date: new Date("2026-10-22"), hours: 8, mins: 0, desc: "Constructed complete Notion-style typography scale and UI tokens." },
    { emp: "EMP-007", task: "TSK-111", date: new Date("2026-10-29"), hours: 7, mins: 0, desc: "Drafted prototype bottle labels for Raspberry Lemon flavor." },
    { emp: "EMP-008", task: "TSK-118", date: new Date("2026-10-30"), hours: 5, mins: 45, desc: "Curated influencer UGC reels and edited for TikTok ad formats." },
    { emp: "EMP-009", task: "TSK-109", date: new Date("2026-10-29"), hours: 6, mins: 15, desc: "Configured Google Ads negative search keyword lists." },
    { emp: "EMP-010", task: "TSK-116", date: new Date("2026-10-28"), hours: 7, mins: 30, desc: "Edited 5 unboxing reels with fast beat synchronization." },
    { emp: "EMP-011", task: "TSK-120", date: new Date("2026-10-27"), hours: 6, mins: 0, desc: "Drafted step-by-step API quickstart guides." },
  ];

  for (const l of extraLogs) {
    await prisma.workLog.create({
      data: {
        employeeId: employees[l.emp].id,
        taskId: tasksMap[l.task].id,
        workDate: l.date,
        hours: l.hours,
        minutes: l.mins,
        description: l.desc,
      },
    });
  }

  // 7. Create Attendance Records for the last 5 business days
  console.log("📅 Creating attendance records...");
  const pastDays = [
    { date: "2026-10-26", checkIn: "08:58", checkOut: "17:35", status: AttendanceStatus.PRESENT },
    { date: "2026-10-27", checkIn: "09:02", checkOut: "18:05", status: AttendanceStatus.PRESENT },
    { date: "2026-10-28", checkIn: "09:22", checkOut: "17:50", status: AttendanceStatus.LATE },
    { date: "2026-10-29", checkIn: "08:55", checkOut: "17:30", status: AttendanceStatus.PRESENT },
    { date: "2026-10-30", checkIn: "09:01", checkOut: "17:45", status: AttendanceStatus.PRESENT },
    { date: "2026-11-02", checkIn: "08:50", checkOut: null, status: AttendanceStatus.PRESENT }, // Today
  ];

  for (const day of pastDays) {
    for (const empCode of ["EMP-004", "EMP-005", "EMP-006", "EMP-007", "EMP-008", "EMP-009", "EMP-010", "EMP-011"]) {
      const emp = employees[empCode];
      const checkInDate = new Date(`${day.date}T${day.checkIn}:00.000Z`);
      const checkOutDate = day.checkOut ? new Date(`${day.date}T${day.checkOut}:00.000Z`) : null;
      const duration = checkOutDate ? Math.round((checkOutDate.getTime() - checkInDate.getTime()) / (1000 * 60)) : 0;

      await prisma.attendance.create({
        data: {
          employeeId: emp.id,
          date: new Date(`${day.date}T00:00:00.000Z`),
          checkIn: checkInDate,
          checkOut: checkOutDate,
          durationMinutes: duration,
          status: day.status,
          notes: day.status === AttendanceStatus.LATE ? "Traffic delay on bay bridge" : null,
        },
      });
    }
  }

  // 8. Create Leave Requests
  console.log("🏖️ Creating leave requests...");
  await prisma.leaveRequest.create({
    data: {
      employeeId: employees["EMP-006"].id,
      leaveType: LeaveType.ANNUAL,
      startDate: new Date("2026-11-16"),
      endDate: new Date("2026-11-20"),
      reason: "Family vacation planned in advance.",
      status: ApprovalStatus.APPROVED,
      reviewedById: mgr2User.id,
      reviewedAt: new Date("2026-10-25"),
      managerComment: "Approved. All design deliveries are scheduled accordingly.",
    },
  });

  await prisma.leaveRequest.create({
    data: {
      employeeId: employees["EMP-004"].id,
      leaveType: LeaveType.CASUAL,
      startDate: new Date("2026-11-10"),
      endDate: new Date("2026-11-10"),
      reason: "Personal appointment.",
      status: ApprovalStatus.PENDING,
    },
  });

  // 9. Create In-App Notifications
  console.log("🔔 Creating notifications...");
  await prisma.notification.create({
    data: {
      userId: mgr1User.id,
      title: "Timesheet Submitted",
      message: "Alex Rivera submitted a timesheet for the week of Oct 26 - Nov 01 for review.",
      type: "TIMESHEET",
      link: "/timesheets",
      isRead: false,
    },
  });

  await prisma.notification.create({
    data: {
      userId: mgr1User.id,
      title: "Task Under Review",
      message: "Elena Rostova submitted 'Wire Transaction History Table' for review.",
      type: "TASK",
      link: "/projects",
      isRead: false,
    },
  });

  await prisma.notification.create({
    data: {
      userId: employees["EMP-004"].userId,
      title: "Timesheet Approved",
      message: "Your timesheet for week Oct 19 - Oct 25 has been approved by Sarah Chen.",
      type: "TIMESHEET",
      link: "/timesheets",
      isRead: true,
    },
  });

  await prisma.notification.create({
    data: {
      userId: employees["EMP-007"].userId,
      title: "Revision Requested",
      message: "David Ross requested revisions on 'Design Bottle Label Packaging Prototypes'.",
      type: "TASK",
      link: "/my-tasks",
      isRead: false,
    },
  });

  console.log("✅ Seed completed successfully!");
}

main()
  .catch((e) => {
    console.error(e);
    process.exit(1);
  })
  .finally(async () => {
    await prisma.$disconnect();
  });

