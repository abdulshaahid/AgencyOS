FYNDBIZ GLOBAL

# FYNDBIZ 360

## COMPLETE SOFTWARE REQUIREMENTS SPECIFICATION
| Field | Value |
| --- | --- |
| Document Type | Software Requirements Specification |
| Project | Proprietary CRM and Business Management Software |
| Company | FyndBiz Global |
| Platforms | Web Application, Android Application, iOS Application |
| Access Model | Custom Role-Based Access Control |
| Scope | CRM, Sales, HR, Finance, Projects, Academy, Recruitment, Reporting and BI |
| Version | 1.0 |
| Status | Initial Development Specification |

One Company • One CRM • Multiple Departments • Independent Pipelines • Centralised Management

## 1. PROJECT OBJECTIVE

FyndBiz Global intends to develop and own a centralised CRM and Business Management Software that connects all its business divisions through one integrated system.

- Centralised lead management.
- Department-wise sales pipelines.
- Customer and student management.
- Candidate and employer management.
- Academy and course management.
- IT project management.
- Employee and HR management.
- Finance and accounts management.
- Task and follow-up automation.
- Department-wise KPI tracking.
- CEO and COO management dashboards.
- Real-time reports and analytics.

The system must support multiple departments, teams, employees, business units and management levels. All business information must be accessible according to the permissions assigned to each user.

## 2. BUSINESS ORGANISATIONAL STRUCTURE

### 2.1 Main Organisation

FyndBiz Global is the parent business organisation within the application.

- Founder, Managing Director & CEO
- Executive Director & COO
- Other authorised directors and shareholders
- Central Department Heads
- Department Heads
- Team Leaders
- Employees and Executives

### 2.2 Department Structure

#### Department 1: FyndAds Digital Marketing

- FyndAds Digital Marketing Agency
- FyndAds Academy

#### Department 2: Fynd Tech

- IT & Software Solutions
- Fynd Tech Academy
- Department 3: FyndBiz Job Consultancy
- Department 4: FyndBiz Abroad Job Consultancy
- Department 5: Study Abroad Consultancy
- Department 6: India Education Consultancy
- Department 7: Central Sales & Marketing
- Department 8: Finance & Accounts

Organisational rule: FyndAds Academy must report under FyndAds. Fynd Tech Academy must report under Fynd Tech. Both academies must have independent employees, students, courses, batches, fees, KPIs and reports, while remaining under their respective parent departments.

## 3. PLATFORM REQUIREMENTS

### 3.1 Web Application

The web application should be the primary administrative and management platform.

- Desktop computers.
- Laptops.
- Tablets.
- Modern web browsers.

### 3.2 Mobile Application

Separate Android and iOS compatible applications or a shared cross-platform mobile application.

- Secure login.
- Employee dashboard.
- Lead creation and assignment.
- Call and meeting records.
- Follow-up reminders.
- Task management.
- Attendance and leave requests.
- Student and candidate records according to permissions.
- Payment status updates.
- Notifications.
- Daily activity reports.
- Management dashboards according to access level.

### 3.3 Synchronisation

All platforms must use the same central backend and database. Changes made on the web application must reflect on mobile and vice versa. The system must handle temporary network interruptions and safely synchronise supported mobile actions when connectivity returns.

## 4. USER ROLES AND PERMISSIONS

The software must implement Role-Based Access Control (RBAC), with additional data-level restrictions.

### 4.1 Main User Roles
| Role | Main Access |
| --- | --- |
| CEO | Full company-wide management |
| COO | All operational departments |
| Director / Shareholder | Explicitly authorised reports and records |
| Central Sales Head | Central sales and assigned leads |
| Finance Head | Finance, accounts and authorised reports |
| Department Head | Own department and sub-units |
| Team Leader | Assigned team |
| Sales Executive | Assigned leads and sales activities |
| Counsellor | Assigned student enquiries |
| Recruitment Executive | Assigned candidates and vacancies |
| Trainer | Assigned courses and batches |
| Project Manager | Assigned IT projects |
| Developer / Technical Staff | Assigned technical projects and tasks |
| HR Executive | Employee and HR records |
| Accounts Executive | Assigned finance transactions |
| Employee | Personal dashboard, attendance and assigned tasks |

### 4.2 Custom Permission Settings

- View, create, edit and delete access.
- Export, approve and assign access.
- Financial visibility.
- Report visibility.
- Department visibility.
- Employee visibility.
- Data transfer permissions.

Permissions should be configurable at module, record and field level wherever practical.

### 4.3 Data Visibility Rules

- CEO: all authorised company data.
- COO: operational data across departments.
- FyndAds Head: FyndAds Agency and FyndAds Academy.
- Fynd Tech Head: IT projects and Fynd Tech Academy.
- FyndAds Agency Team: agency clients and leads only.
- FyndAds Academy Team: academy students and courses only.
- Fynd Tech Academy Team: academy students and training records only.
- Finance Team: authorised financial records across divisions.
- Employees: their own assigned records.

The system must support cross-department collaboration through explicit sharing permissions without automatically granting unrestricted access.

## 5. CORE SOFTWARE MODULES

### Module 1: Lead Management

Purpose: Manage every business enquiry from initial generation to conversion or closure.

- Create new leads and import leads from Excel and CSV.
- Lead source tracking and duplicate detection.
- Automatic lead ID generation.
- Assign and reassign leads with permission.
- Department and sub-unit selection.
- Lead priority and status.
- Lead notes, call records and communication references.
- Follow-up scheduling and lead history.
- Lost reason tracking and lead conversion.

Mandatory fields: Lead ID, customer name, phone number, email, lead source, department, sub-unit, assigned employee, lead status, priority, created date, last contact date, next follow-up date, expected revenue, notes and lost reason.

### Module 2: Sales and Pipeline Management

Each department must have its own sales pipeline. Authorised administrators must be able to create and edit pipeline stages.

#### FyndAds Agency Pipeline

New Lead → Assigned → Contacted → Requirement Discussion → Meeting → Proposal → Negotiation → Agreement → Client Onboarding → Campaign Active → Review → Renewal / Upsell → Won / Lost.

#### FyndAds Academy Pipeline

New Enquiry → Assigned → Contacted → Counselling → Course Selected → Fee Shared → Follow-up → Registered → Payment Pending → Payment Completed → Admission Confirmed → Batch Allocated → Training → Assessment → Course Completed → Certificate Issued → Alumni Follow-up.

#### Fynd Tech IT & Software Pipeline

New Lead → Contacted → Requirement Analysis → Technical Discussion → Feasibility Review → Proposal → Negotiation → Agreement → Advance Payment → Project Assigned → Development → Testing → Client Review → Delivery → Final Payment → Closed → Support.

#### Fynd Tech Academy Pipeline

New Enquiry → Assigned → Contacted → Counselling → Course Selected → Syllabus / Fee Shared → Registration → Payment Pending → Payment Completed → Admission Confirmed → Batch Allocation → Trainer Allocation → Training → Assessment / Project → Course Completed → Certificate Issued → Placement Assistance.

#### FyndBiz Job Consultancy Pipeline

Candidate Enquiry → Contacted → Registered → Registration Fee Status → Profile Verification → Resume Approved → Job Matching → Employer Shortlisting → Interview Scheduled → Interview Attended → Selected / Rejected → Offer → Joining → Placement Follow-up.

#### FyndBiz Abroad Job Consultancy Pipeline

Candidate Enquiry → Contacted → Registered → Profile Verification → Document Collection → Eligibility Check → Vacancy Matching → Employer Submission → Interview → Selection → Offer Letter → Documentation → Visa Process → Visa Decision → Travel / Joining → Follow-up.

#### Study Abroad Consultancy Pipeline

New Enquiry → Contacted → Counselling → Country Selection → Course Selection → Institution Selection → Document Collection → Application Submitted → Application Follow-up → Offer Letter → Fee Payment → Visa Application → Visa Decision → Admission Confirmed → Pre-departure → Student Follow-up.

#### India Education Consultancy Pipeline

New Enquiry → Contacted → Counselling → Course Selection → Institution Selection → Eligibility Check → Document Collection → Application Submitted → Application Follow-up → Admission Offer → Fee Payment → Admission Confirmed → Student Onboarding → Follow-up.

### Module 3: Follow-up and Activity Management

- Call and meeting reminders.
- Email follow-up and WhatsApp activity records.
- Personal and department task management.
- Overdue follow-up alerts.
- Daily work planning and activity history.
- Follow-up completion reports.

Every active lead must have a next action and follow-up date. Suggested first-contact target: within 30 minutes during working hours, configurable by department.

### Module 4: Customer and Contact Management

- Customer profiles and contact history.
- Business accounts.
- Student, candidate and employer profiles.
- Communication history.
- Previous purchases and services.
- Outstanding balances, feedback and documents.

A person may have relationships with more than one division. The system must prevent unnecessary duplicate records while keeping division-specific transactions and access separate.

### Module 5: Academy Management

Two independent academy units: FyndAds Academy and Fynd Tech Academy.

- Course creation, categories, descriptions, fees and duration.
- Trainer and student management.
- Student registration and profiles.
- Batch creation and allocation.
- Attendance and timetable.
- Assignments, assessments and examination records.
- Certificates.
- Student fee tracking, instalments and refunds.
- Student performance, placement assistance and alumni database.

Each academy must have independent revenue, expense, student and performance reports.

### Module 6: Recruitment Management

- Candidate registration and profile.
- Resume, skills, experience and qualification management.
- Location preference and job category.
- Employer database and vacancy creation.
- Vacancy requirements and candidate-vacancy matching.
- Shortlisting, interview scheduling and feedback.
- Offer, joining and placement tracking.
- Candidate follow-up and employer relationship management.

Candidate registration fees and other charges must be recorded separately and must follow applicable legal and contractual requirements.

### Module 7: IT Project Management

- Client project creation, quotation and contract details.
- Advance payments.
- Project managers and developer assignment.
- Task allocation, milestones and deadlines.
- Development status, testing and QA.
- Bug tracking and client approval.
- Delivery, maintenance, support tickets and project profitability.

### Module 8: HR and Employee Management

- Employee profiles, IDs, department, team and designation.
- Joining date and employment status.
- Attendance, leave and shift management.
- Task allocation and performance reviews.
- Salary structure and payroll preparation.
- Salary payable, paid and pending status.
- Employee documents, resignation and exit clearance.

Sensitive employee records and payroll information must have restricted access.

### Module 9: Finance and Accounts

- Income, expenses, customer invoices and supplier bills.
- Receivables, payables, receipts and payment vouchers.
- Refunds and department-wise revenue and expenses.
- Salary payable and salary payments.
- Petty cash, bank and cash accounts.
- Budget management and financial approvals.
- Profit and loss, cash flow and collection reports.

Every transaction must be linked to its relevant department, business unit and source record where applicable. Financial records must maintain an audit trail. Posted transactions should not be silently deleted or overwritten. Corrections must use authorised reversals or adjustment entries.

The accounting design must be reviewed against applicable Indian accounting, GST, tax and statutory requirements before production.

### Module 10: Central Sales and Marketing

- Central lead generation and lead distribution.
- Marketing campaigns and campaign source tracking.
- Sales targets and sales team activities.
- Department lead allocation and campaign performance.
- Lead conversion reports, cost per lead and customer acquisition cost where data is available.

Central Sales must be able to support each division without taking ownership away from the assigned department unless authorised.

### Module 11: Reports and Analytics

- Daily, weekly and monthly department reports.
- Employee performance and sales conversion.
- Lead source performance and follow-up completion.
- Revenue collection and pending payments.
- Department expenses and academy admissions.
- Student fee collection and candidate placements.
- IT project status, employee attendance and salary pending.
- Budget versus actual and profit and loss.

Reports must support date, department, employee, team and business-unit filters.

### Module 12: Notifications and Automation

- New lead created: notify assigned employee.
- Lead assigned: notify department head.
- No contact within SLA: alert team leader.
- Follow-up due: send reminder.
- Follow-up overdue: escalate to department head.
- Proposal sent: create follow-up task.
- Deal won: notify Finance and Operations.
- Payment overdue: notify authorised accounts staff.
- New student admission: notify academy team.
- Interview scheduled: notify candidate owner.
- Project deadline approaching: notify project manager.
- Employee leave request: notify approving manager.

Notifications should be available inside the application and through authorised push, email or messaging integrations. All automation rules must be configurable.

## 6. DATABASE ARCHITECTURE

### 6.1 Recommended Architecture

Use a central relational database with logical separation of business data.

- Frontend Web: React or Next.js.
- Mobile: Flutter or React Native.
- Backend: NestJS / Node.js or Django.
- Database: PostgreSQL.
- Cache and background jobs: Redis.
- File storage: Secure object storage.
- API: REST API with documented OpenAPI specification.
- Authentication: Secure token-based authentication with refresh-token rotation.
- Hosting: Reputable cloud infrastructure.
- Reporting: SQL-based reporting layer and dashboard service.

The development team should validate the final stack against its experience, security requirements and expected scale.

### 6.2 Main Database Tables

#### Organisation and Access

- organisations
- departments
- business_units
- teams
- employees
- users
- roles
- permissions
- role_permissions
- user_roles
- user_department_access
- approval_rules

#### CRM

- leads
- contacts
- accounts
- lead_sources
- lead_assignments
- pipeline_definitions
- pipeline_stages
- lead_stage_history
- activities
- calls
- meetings
- followups
- notes
- attachments
- lead_tags

#### Sales

- deals
- quotations
- quotation_items
- contracts
- products_services
- sales_targets
- sales_commissions
- renewals

#### Academy

- academies
- courses
- course_modules
- trainers
- students
- student_enrolments
- batches
- batch_students
- attendance
- assessments
- assessment_results
- certificates
- student_fees
- fee_installments

#### Recruitment

- candidates
- candidate_documents
- employers
- vacancies
- vacancy_requirements
- candidate_applications
- interviews
- interview_feedback
- offers
- placements

#### Projects

- projects
- project_members
- project_tasks
- project_milestones
- project_issues
- project_deliverables
- support_tickets
- time_logs

#### HR

- employee_profiles
- attendance_records
- leave_requests
- shifts
- salary_structures
- payroll_periods
- payroll_records
- employee_reviews

#### Finance

- chart_of_accounts
- financial_accounts
- journal_entries
- journal_entry_lines
- invoices
- invoice_items
- receipts
- expenses
- expense_categories
- payments
- payment_allocations
- vendors
- budgets
- financial_approvals

#### System and Audit

- notifications
- notification_preferences
- tasks
- automation_rules
- audit_logs
- login_sessions
- api_keys
- integration_settings
- system_settings
- import_jobs
- export_jobs

### 6.3 Important Database Relationships

- One organisation has multiple departments.
- One department can have multiple business units and teams.
- One employee belongs to an assigned department and may have multiple permitted roles.
- One lead belongs to a department and optionally a business unit.
- One lead can have multiple activities and follow-ups.
- One lead can move through multiple pipeline stages.
- One customer can have multiple deals and invoices.
- One academy has multiple courses.
- One course can have multiple batches.
- One student can have multiple enrolments.
- One candidate can apply for multiple vacancies.
- One project can have multiple tasks and team members.
- One invoice can have multiple payment allocations.
- One department can have multiple budgets and financial transactions.

### 6.4 Database Design Rules

- Every main record must have a unique ID.
- Use organisation_id on organisation-owned data.
- Use department_id and business_unit_id where relevant.
- Use created_by, updated_by, created_at and updated_at.
- Store dates in UTC and display them in the user's local timezone.
- Use controlled status values rather than unrestricted text fields.
- Use foreign keys and database constraints.
- Keep financial transactions auditable.
- Do not store passwords in plain text.
- Store documents in protected file storage, not as unrestricted public links.
- Apply soft deletion only where suitable and legally permitted.
- Restrict access to personal and sensitive information.
- Maintain backups and recovery procedures.

## 7. APPLICATION SCREEN STRUCTURE

### 7.1 Main Navigation

1. Dashboard
2. Leads
3. Sales Pipeline
4. Contacts
5. Customers
6. Follow-ups
7. Tasks
8. Academy
9. Recruitment
10. Projects
11. HR
12. Finance
13. Central Sales
14. Reports
15. Notifications
16. Settings

Items should only appear where the logged-in user has permission.

### 7.2 CEO Dashboard

- Total and monthly company revenue.
- Department-wise revenue and total expenses.
- Operating result, cash and bank balances.
- Receivables, payables and salary payable.
- New leads and total conversions.
- Department target achievement and employee productivity.
- Academy admissions, recruitment placements and IT projects.
- Pending approvals.

### 7.3 COO Dashboard

- Department activity and employee attendance.
- Employee productivity, daily and pending tasks.
- Overdue follow-ups and department sales progress.
- Customer service issues and student admission progress.
- Candidate processing, project delivery status and operational issues.

### 7.4 Department Head Dashboard

- Department overview and sub-unit performance.
- Team members, new and assigned leads.
- Pipeline stages, follow-up status and meetings.
- Conversions, revenue and collections.
- Target versus actual, pending tasks and employee-wise performance.

### 7.5 Employee Dashboard

- My leads and customers / students / candidates.
- My tasks and today's follow-ups.
- Overdue follow-ups and meetings.
- Daily activity, my target and my performance.
- Attendance, leave balance where applicable, and notifications.

## 8. KPI AND PERFORMANCE MANAGEMENT

The system must allow separate monthly and quarterly targets for each department, sub-unit, team and employee. Suggested initial targets are to be reviewed after the first 30 days of baseline data collection.

#### FyndAds Agency

- New business leads.
- Qualified leads.
- Client meetings.
- Proposals.
- New paying clients.
- Revenue.
- Client retention.

#### FyndAds Academy

- Student enquiries.
- Counselling sessions.
- Registrations.
- Paid admissions.
- Fee collection.
- Course completion.
- Student satisfaction.

#### Fynd Tech

- IT leads.
- Technical meetings.
- Proposals.
- Projects won.
- Project revenue.
- On-time delivery.
- Client satisfaction.

#### Fynd Tech Academy

- Student enquiries.
- Registrations.
- Paid admissions.
- Batch occupancy.
- Attendance.
- Course completion.
- Student satisfaction.
- Placement assistance.

#### Job Consultancy

- Candidate registrations.
- Verified profiles.
- Employer leads.
- Vacancies.
- Interviews.
- Successful placements.

#### Abroad Job Consultancy

- Candidate registrations.
- Verified profiles.
- Verified vacancies.
- Employer submissions.
- Interviews.
- Offers.
- Successful joinings.

#### Study Abroad Consultancy

- Student enquiries.
- Counselling sessions.
- Applications.
- Offers.
- Visa outcomes.
- Confirmed admissions.

#### India Education Consultancy

- Student enquiries.
- Counselling sessions.
- Applications.
- Confirmed admissions.
- Fee collections.

### KPI Formula Examples

- Lead Conversion Rate = Converted Leads / Total Qualified Leads × 100
- Follow-up Completion = Completed Follow-ups / Due Follow-ups × 100
- Target Achievement = Actual Result / Assigned Target × 100
- Collection Efficiency = Amount Collected / Amount Due × 100
- Employee Task Completion = Completed Tasks / Assigned Tasks × 100

The CRM must support custom KPI definitions and avoid counting the same lead twice in consolidated company reports.

## 9. APPROVAL AND CONTROL SYSTEM

The system must support configurable approval workflows.

- Expense approval.
- Discount approval.
- Refund approval.
- Leave approval.
- Salary approval.
- Purchase approval.
- Quotation approval.
- Contract approval.
- Lead reassignment.
- Financial adjustments.

Each approval must record requester, approver, request date, amount if applicable, decision, decision date, comments and supporting documents.

Approval thresholds must be configurable by management and aligned with the company's formal delegation of authority.

## 10. SECURITY REQUIREMENTS

- Encrypted connections using HTTPS.
- Secure password hashing.
- Multi-factor authentication for privileged accounts.
- Role and record-level access control.
- Session expiry and login history.
- Failed login monitoring and audit trails.
- Secure file access.
- Database encryption and protected backups.
- API authentication and rate limiting.
- Input validation and protection against common web vulnerabilities.
- Secure mobile token storage and device/session revocation.
- Regular security testing.

Sensitive candidate, student, employee and financial data must only be accessible to authorised users.

The system must have a privacy notice, retention policy, consent management where applicable, and procedures for handling data access or deletion requests in accordance with applicable law.

## 11. INTEGRATIONS

Integrations should be implemented through secure APIs.

- WhatsApp Business Platform.
- Email services.
- SMS gateway.
- Payment gateway.
- Google Calendar.
- Google Workspace.
- Microsoft 365.
- Accounting or GST systems.
- Cloud file storage.
- Website enquiry forms.
- Meta lead forms.
- Telephony / call tracking.

Integration availability and commercial costs must be confirmed before implementation.

## 12. NON-FUNCTIONAL REQUIREMENTS

### Performance

- Standard screens should normally load within 2–3 seconds under expected operating conditions.
- Search and filters should be responsive.
- Reports should support background generation for large datasets.
- The application must support concurrent users according to the agreed deployment capacity.

### Availability

- Target monthly availability: 99.5%, excluding agreed maintenance.
- Monitoring and incident alerts.
- Automated backup scheduling.
- Disaster recovery plan.

### Scalability

The architecture must allow additional departments, business units, teams and employees without major redevelopment.

### Maintainability

- Documented APIs.
- Version-controlled source code.
- Automated tests.
- Development, staging and production environments.
- Technical documentation.
- Deployment procedures.

## 13. DEVELOPMENT PHASES

### Phase 1: Planning and UI/UX | 2–3 weeks

- Final business workflow.
- Department structure.
- Screen designs.
- User journey.
- Permission matrix.
- Database schema.
- Technical architecture.

### Phase 2: Core CRM | 4–6 weeks

- Login and user management.
- Department management and role permissions.
- Lead and pipeline management.
- Follow-ups, tasks and basic reports.

### Phase 3: Sales and Academy | 4–6 weeks

- Sales management.
- FyndAds Academy and Fynd Tech Academy.
- Course, student, batch and fee management.

### Phase 4: Recruitment and IT Projects | 3–5 weeks

- Candidate and vacancy management.
- Interview and placement tracking.
- IT project management.
- Task and milestone tracking.

### Phase 5: HR and Finance | 4–6 weeks

- Employee management, attendance and leave.
- Payroll preparation.
- Income, expenses, invoices and collections.
- Financial dashboards.

### Phase 6: Analytics and Integrations | 3–5 weeks

- CEO, COO and department dashboards.
- KPI reporting.
- Notifications and approved integrations.

### Phase 7: Testing and Deployment | 2–3 weeks

- Functional and security testing.
- User acceptance testing.
- Data migration.
- Employee training.
- Production deployment.

Indicative total: 22–34 weeks. This is a planning estimate, not a guaranteed delivery date. Final duration depends on team size, scope, integrations, data migration and testing requirements.

## 14. DEVELOPMENT TEAM REQUIREMENTS
| Role | Responsibility |
| --- | --- |
| Business Analyst | Business workflow and requirements |
| UI/UX Designer | Web and mobile screen design |
| Backend Developer | APIs and business logic |
| Frontend Developer | Web application |
| Mobile Developer | Android and iOS |
| Database Engineer | Database architecture |
| QA Engineer | Testing |
| DevOps Engineer | Hosting and deployment |
| Project Manager | Delivery and coordination |

A smaller team can combine roles, but security, testing and architecture responsibilities must still be covered.

## 15. SOURCE CODE AND OWNERSHIP

FyndBiz Global must retain ownership and administrative control of its proprietary software.

- Ownership of custom source code.
- Ownership of database schema and documentation.
- Repository access for FyndBiz Global.
- Cloud account and domain ownership.
- Deployment access.
- API and integration credentials.
- Intellectual property assignment.
- Confidentiality obligations.
- Third-party software and licence disclosures.
- Backup and handover procedures.
- Maintenance and support terms.
- Exit and transition assistance.

The software must not depend exclusively on a developer's personal cloud account, private repository or personal credentials.

## 16. ACCEPTANCE CRITERIA

1. Users can log in securely.
2. Roles and permissions work correctly.
3. Departments and sub-units are configured.
4. FyndAds Academy is separate from FyndAds Agency records.
5. Fynd Tech Academy is separate from Fynd Tech IT project records.
6. Every department has its own pipeline.
7. Leads can be assigned and reassigned with authorisation.
8. Follow-ups and reminders work.
9. Academy admissions and fees can be tracked.
10. Recruitment candidates and vacancies can be tracked.
11. IT projects and milestones can be tracked.
12. Finance entries are auditable.
13. CEO and COO dashboards show the correct consolidated information.
14. Department heads cannot access unauthorised records.
15. Mobile and web data synchronise correctly.
16. Backups and recovery have been tested.
17. Reports reconcile with underlying records.
18. Security testing and user acceptance testing are completed.

## 17. RECOMMENDED IMPLEMENTATION STRATEGY

Do not attempt to launch every module at once.

- Stage 1: Core CRM, Central Sales, FyndAds Agency and FyndAds Academy.
- Stage 2: Fynd Tech, Fynd Tech Academy and project management.
- Stage 3: Job Consultancy, Abroad Job Consultancy, Study Abroad and India Education.
- Stage 4: HR, Finance, payroll and advanced reporting.
- Stage 5: Integrations, automation, advanced analytics and mobile enhancements.

This approach allows FyndBiz Global to start using the software early, validate actual workflows and reduce the risk of building unnecessary features.

## FINAL PROJECT REQUIREMENT

FyndBiz 360 must become the single operational and management platform for FyndBiz Global.

The system must provide a unified company view while maintaining independent departmental operations, separate pipelines, individual team accountability, restricted data access and consolidated management reporting.

Core principle: One Company, One CRM, Multiple Departments, Independent Pipelines, Centralised Management.
