#!/usr/bin/env python3
"""Build the lead-list spreadsheet.

Usage:
    python build_leads_xlsx.py leads.json output.xlsx

leads.json is a list of objects, one per contact, with these keys (missing keys become blank):
    company, website, industry, employees, revenue, company_phone, buying_signal,
    name, title, email, primary_phone, phone_type, linkedin, location, criteria_check

Rows are numbered and grouped by company in the order given.
"""
import json
import sys

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

COLUMNS = [
    ("#", None, 5),
    ("Company", "company", 26),
    ("Website", "website", 28),
    ("Industry", "industry", 22),
    ("Employees", "employees", 11),
    ("Revenue", "revenue", 16),
    ("Company Phone", "company_phone", 18),
    ("Buying Signal", "buying_signal", 34),
    ("Contact Name", "name", 22),
    ("Designation", "title", 30),
    ("Verified Email", "email", 32),
    ("Primary Phone", "primary_phone", 18),
    ("Phone Type", "phone_type", 16),
    ("LinkedIn", "linkedin", 50),
    ("Contact Location", "location", 18),
    ("Criteria Check", "criteria_check", 40),
]


def main(src, dst):
    with open(src) as f:
        leads = json.load(f)
    wb = Workbook()
    ws = wb.active
    ws.title = "Qualified Leads"
    ws.append([c[0] for c in COLUMNS])
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E78")
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    for i, lead in enumerate(leads, 1):
        ws.append([i] + [lead.get(key, "") for _, key, _ in COLUMNS[1:]])
    for idx, (_, _, width) in enumerate(COLUMNS, 1):
        ws.column_dimensions[ws.cell(1, idx).column_letter].width = width
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    wb.save(dst)
    print(f"Wrote {len(leads)} rows to {dst}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
