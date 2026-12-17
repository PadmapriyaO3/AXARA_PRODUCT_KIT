import csv
import os

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

INPUT_FILE = "results/ILPOFF_raw.csv"
OUTPUT_FILE = "results/ILPOFF_results.xlsx"

os.makedirs("results", exist_ok=True)

measurements = []

with open(INPUT_FILE, "r", newline="") as file:

    reader = csv.DictReader(file)

    for row in reader:

        measurements.append({
            "Input_Vin": float(row["Input_Vin"]),
            "Target_Vout": float(row["Target_Vout"]),
            "ILPOFF_mA": float(row["ILPOFF_mA"])
        })

if not measurements:
    raise ValueError("No measurement data found in CSV file.")

wb = Workbook()

HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill(start_color="305496", end_color="305496", fill_type="solid")

ws = wb.active
ws.title = "Results"

ws.append([
    "Input Vin (V)",
    "Target Vout (V)",
    "ILPOFF (mA)"
])

for cell in ws[1]:
    cell.font = HEADER_FONT
    cell.fill = HEADER_FILL

for row in measurements:

    ws.append([
        row["Input_Vin"],
        row["Target_Vout"],
        row["ILPOFF_mA"]
    ])

# FORMAT EXCEL SHEET

ws.freeze_panes = "A2"
ws.auto_filter.ref = ws.dimensions

for column in ws.columns:

    max_length = max(
        len(str(cell.value)) if cell.value is not None else 0
        for cell in column
    )

    ws.column_dimensions[
        column[0].column_letter
    ].width = min(max_length, 28) + 3

for row in ws.iter_rows(min_row=2):

    for cell in row:
        cell.alignment = Alignment(horizontal="center")


wb.save(OUTPUT_FILE)

print("\n========== ILPOFF RESULTS ==========\n")

for r in measurements:

    print(
        f"Vin: {r['Input_Vin']:.3f} V | "
        f"Target Vout: {r['Target_Vout']:.3f} V | "
        f"ILPOFF: {r['ILPOFF_mA']:.4f} mA"
    )

print("\nExcel file saved:", OUTPUT_FILE)
