"""Default chart of accounts for an Indian services company, GST rates and the account each automatic posting uses.

Loaded on first use (``ledger.ensure_chart``). Administrators can add accounts and rename these; accounts with a
``system_key`` can't be deleted because automatic postings use them.
"""

# code, name, type, kind, group, system_key, department code
CHART = [
    # Assets
    ("1100", "Cash in hand", "ASSET", "CASH", "Cash and bank", "cash", ""),
    ("1110", "Petty cash", "ASSET", "PETTY_CASH", "Cash and bank", "petty_cash", ""),
    ("1200", "Bank: current account", "ASSET", "BANK", "Cash and bank", "bank", ""),
    ("1210", "Payment gateway clearing", "ASSET", "BANK", "Cash and bank", "gateway", ""),
    ("1300", "Trade receivables", "ASSET", "RECEIVABLE", "Current assets", "ar", ""),
    ("1310", "TDS receivable", "ASSET", "TAX", "Current assets", "tds_receivable", ""),
    ("1320", "GST input: CGST", "ASSET", "TAX", "Current assets", "cgst_in", ""),
    ("1321", "GST input: SGST", "ASSET", "TAX", "Current assets", "sgst_in", ""),
    ("1322", "GST input: IGST", "ASSET", "TAX", "Current assets", "igst_in", ""),
    ("1330", "Employee advances", "ASSET", "GENERAL", "Current assets", "employee_advances", ""),
    ("1340", "Advances to suppliers", "ASSET", "GENERAL", "Current assets", "supplier_advances", ""),
    ("1500", "Computers and equipment", "ASSET", "GENERAL", "Fixed assets", "", ""),
    ("1510", "Furniture and fittings", "ASSET", "GENERAL", "Fixed assets", "", ""),
    # Liabilities
    ("2100", "Trade payables", "LIABILITY", "PAYABLE", "Current liabilities", "ap", ""),
    ("2110", "Customer advances", "LIABILITY", "GENERAL", "Current liabilities", "customer_advances", ""),
    ("2120", "Reimbursements payable", "LIABILITY", "GENERAL", "Current liabilities", "reimbursements_payable", ""),
    ("2200", "GST output: CGST", "LIABILITY", "TAX", "Duties and taxes", "cgst_out", ""),
    ("2201", "GST output: SGST", "LIABILITY", "TAX", "Duties and taxes", "sgst_out", ""),
    ("2202", "GST output: IGST", "LIABILITY", "TAX", "Duties and taxes", "igst_out", ""),
    ("2210", "TDS payable (vendors)", "LIABILITY", "TAX", "Duties and taxes", "tds_payable", ""),
    ("2300", "Salary payable", "LIABILITY", "GENERAL", "Payroll liabilities", "salary_payable", ""),
    ("2310", "PF payable", "LIABILITY", "GENERAL", "Payroll liabilities", "pf_payable", ""),
    ("2320", "ESI payable", "LIABILITY", "GENERAL", "Payroll liabilities", "esi_payable", ""),
    ("2330", "Professional tax payable", "LIABILITY", "GENERAL", "Payroll liabilities", "pt_payable", ""),
    ("2340", "TDS payable (salary)", "LIABILITY", "TAX", "Payroll liabilities", "tds_salary_payable", ""),
    ("2350", "Commission payable", "LIABILITY", "GENERAL", "Payroll liabilities", "commission_payable", ""),
    ("2360", "Partner and referral fees payable", "LIABILITY", "PAYABLE", "Current liabilities", "referral_payable", ""),
    # Equity
    ("3000", "Share capital", "EQUITY", "GENERAL", "Capital", "share_capital", ""),
    ("3100", "Retained earnings", "EQUITY", "GENERAL", "Reserves", "retained_earnings", ""),
    ("3200", "Opening balance equity", "EQUITY", "GENERAL", "Reserves", "opening_equity", ""),
    # Income
    ("4100", "Agency services", "INCOME", "GENERAL", "Revenue from operations", "income_agency", "FAD"),
    ("4200", "IT services", "INCOME", "GENERAL", "Revenue from operations", "income_it", "FT"),
    ("4300", "Academy course fees", "INCOME", "GENERAL", "Revenue from operations", "income_academy", ""),
    ("4400", "Recruitment fees", "INCOME", "GENERAL", "Revenue from operations", "income_recruitment", ""),
    ("4500", "Education consultancy fees", "INCOME", "GENERAL", "Revenue from operations", "income_admissions", ""),
    ("4600", "Commission from institutions", "INCOME", "GENERAL", "Revenue from operations", "income_commission", ""),
    ("4900", "Other income", "INCOME", "GENERAL", "Other income", "income_other", ""),
    ("4990", "Rounding off", "INCOME", "GENERAL", "Other income", "round_off", ""),
    # Expenses
    ("5100", "Salaries and wages", "EXPENSE", "GENERAL", "Employee costs", "salary_expense", ""),
    ("5110", "Employer PF contribution", "EXPENSE", "GENERAL", "Employee costs", "employer_pf", ""),
    ("5120", "Employer ESI contribution", "EXPENSE", "GENERAL", "Employee costs", "employer_esi", ""),
    ("5130", "Sales commission", "EXPENSE", "GENERAL", "Employee costs", "sales_commission", ""),
    ("5140", "Referral and partner fees", "EXPENSE", "GENERAL", "Selling costs", "referral_fees", ""),
    ("5200", "Rent", "EXPENSE", "GENERAL", "Operating expenses", "rent", ""),
    ("5210", "Electricity and utilities", "EXPENSE", "GENERAL", "Operating expenses", "utilities", ""),
    ("5220", "Internet and telephone", "EXPENSE", "GENERAL", "Operating expenses", "telecom", ""),
    ("5300", "Advertising and marketing", "EXPENSE", "GENERAL", "Operating expenses", "marketing", ""),
    ("5310", "Software and subscriptions", "EXPENSE", "GENERAL", "Operating expenses", "software", ""),
    ("5315", "Hosting and cloud", "EXPENSE", "GENERAL", "Direct costs", "hosting", ""),
    ("5320", "Travel and conveyance", "EXPENSE", "GENERAL", "Operating expenses", "travel", ""),
    ("5330", "Trainer fees", "EXPENSE", "GENERAL", "Direct costs", "trainer_fees", ""),
    ("5335", "Contractors and freelancers", "EXPENSE", "GENERAL", "Direct costs", "contractors", ""),
    ("5340", "Course material", "EXPENSE", "GENERAL", "Direct costs", "course_material", ""),
    ("5345", "Venue and events", "EXPENSE", "GENERAL", "Direct costs", "venue", ""),
    ("5350", "Professional fees", "EXPENSE", "GENERAL", "Operating expenses", "professional_fees", ""),
    ("5360", "Office supplies", "EXPENSE", "GENERAL", "Operating expenses", "office", ""),
    ("5365", "Hardware (expensed)", "EXPENSE", "GENERAL", "Operating expenses", "hardware", ""),
    ("5370", "Bank and gateway charges", "EXPENSE", "GENERAL", "Finance costs", "bank_charges", ""),
    ("5900", "Miscellaneous expenses", "EXPENSE", "GENERAL", "Operating expenses", "misc_expense", ""),
]

TAX_RATES = [("GST 0%", "0"), ("GST 5%", "5"), ("GST 12%", "12"), ("GST 18%", "18"), ("GST 28%", "28")]

# Income account per department code (agency/academy split by business unit kind below).
DEPARTMENT_INCOME = {"FAD": "income_agency", "FT": "income_it", "FJC": "income_recruitment", "FAJ": "income_recruitment",
                     "SAC": "income_admissions", "IEC": "income_admissions"}

ACADEMY_EXPENSE = {"TRAINER": "trainer_fees", "VENUE": "venue", "MARKETING": "marketing", "MATERIAL": "course_material",
                   "SOFTWARE": "software", "OTHER": "misc_expense"}
PROJECT_EXPENSE = {"SOFTWARE": "software", "HOSTING": "hosting", "CONTRACTOR": "contractors", "TRAVEL": "travel",
                   "HARDWARE": "hardware", "OTHER": "misc_expense"}

# GST included in fees collected by the divisions (not invoiced separately). SAC 999293 (commercial training),
# 998512 (recruitment), 998311 (consultancy), 998314 (IT). Configurable: ``finance.source_gst``.
SOURCE_GST = {"academy": 18, "projects": 18, "recruitment": 18, "admissions": 18}

ITEMS = [
    ("Digital marketing retainer", "998361", "18", "income_agency", "FAD"),
    ("Social media management", "998361", "18", "income_agency", "FAD"),
    ("Software development", "998314", "18", "income_it", "FT"),
    ("Annual maintenance (AMC)", "998713", "18", "income_it", "FT"),
    ("Course fee", "999293", "18", "income_academy", ""),
    ("Recruitment service fee", "998512", "18", "income_recruitment", ""),
    ("Admission counselling fee", "998311", "18", "income_admissions", ""),
]

# GST state codes (for place of supply).
STATES = {
    "01": "Jammu and Kashmir", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh", "05": "Uttarakhand",
    "06": "Haryana", "07": "Delhi", "08": "Rajasthan", "09": "Uttar Pradesh", "10": "Bihar", "11": "Sikkim",
    "12": "Arunachal Pradesh", "13": "Nagaland", "14": "Manipur", "15": "Mizoram", "16": "Tripura", "17": "Meghalaya",
    "18": "Assam", "19": "West Bengal", "20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh", "23": "Madhya Pradesh",
    "24": "Gujarat", "26": "Dadra and Nagar Haveli and Daman and Diu", "27": "Maharashtra", "29": "Karnataka",
    "30": "Goa", "31": "Lakshadweep", "32": "Kerala", "33": "Tamil Nadu", "34": "Puducherry",
    "35": "Andaman and Nicobar Islands", "36": "Telangana", "37": "Andhra Pradesh", "38": "Ladakh", "96": "Outside India (export)",
    "97": "Other territory",
}
