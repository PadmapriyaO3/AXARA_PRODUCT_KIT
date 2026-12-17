import csv
import os
import statistics
from collections import defaultdict

import matplotlib.pyplot as plt

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.chart import BarChart, Reference
from openpyxl.chart.series import DataPoint

INPUT_FILE = "results/ldo_startup_overshoot_raw.csv"
OUTPUT_FILE = "results/ldo_startup_overshoot_results.xlsx"
PLOT_FILE = "results/plots/ldo_startup_overshoot.png"

PALETTE = ["4472C4", "ED7D31", "70AD47", "FFC000", "7030A0", "C00000"]

os.makedirs("results/plots", exist_ok=True)

measurements = []

with open(INPUT_FILE, "r", newline="") as file:

    reader = csv.DictReader(file)

    for row in reader:

        measurements.append({
            "Target_Vout": float(row["Target_Vout"]),
            "Input_Vin": float(row["Input_Vin"]),
            "Overshoot_mV": float(row["Overshoot_mV"]),
            "Measured V_out": float(row["Measured V_out"])
        })

if not measurements:
    raise ValueError("No measurement data found in CSV file.")

# overshoot in mV and as % of target Vout
for row in measurements:
    row["Measured V_out"] = row["Measured V_out"]
    row["Overshoot_mV"] = row["Overshoot_mV"]
    row["Overshoot_pct"] = row["Overshoot_mV"] / (row["Measured V_out"]*1000) * 100

# one group per test condition (Vin, target Vout), sorted by Vin
measurements.sort(key=lambda x: (x["Input_Vin"], x["Target_Vout"]))

grouped_data = defaultdict(list)

for row in measurements:

    grouped_data[(row["Input_Vin"], row["Target_Vout"])].append(row)

summary = []

for (vin, target), data in grouped_data.items():

    summary.append({
        "Condition": f"Vin {vin:g} V -> Vout {target:g} V",
        "Input_Vin": vin,
        "Target_Vout": target,
        "Measured V_out": statistics.mean(r["Measured V_out"] for r in data),
        "Overshoot_mV": statistics.mean(r["Overshoot_mV"] for r in data),   # mean if a condition was run more than once
        "Overshoot_pct": statistics.mean(r["Overshoot_pct"] for r in data)
    })

wb = Workbook()

HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill(start_color="305496", end_color="305496", fill_type="solid")

# Summary sheet
ws_summary = wb.active
ws_summary.title = "Summary"

ws_summary.append([
    "Condition",                 # A
    "Input Vin (V)",             # B
    "Target Vout (V)",           # C
    "Measured Vout (V)",            #D
    "Overshoot (mV)",            # E
    "Overshoot (%)"              # F
])

for cell in ws_summary[1]:
    cell.font = HEADER_FONT
    cell.fill = HEADER_FILL

for r in summary:

    ws_summary.append([
        r["Condition"],
        r["Input_Vin"],
        r["Target_Vout"],
        r["Measured V_out"],
        r["Overshoot_mV"],
        r["Overshoot_pct"]
    ])

n = len(summary)

# FORMAT EXCEL SHEETS

for ws in [ws_summary]:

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

print("\n========== LDO STARTUP OVERSHOOT RESULTS ==========\n")

for r in summary:

    print(
        f"Vin: {r['Input_Vin']:.3f} V | "
        f"Target Vout: {r['Target_Vout']:.3f} V | "
        f"Measured Vout: {r['Measured V_out']:.3f} V | "
        f"Overshoot: {r['Overshoot_mV']:.3f} mV ({r['Overshoot_pct']:.2f} %)"
    )

print("\nExcel file saved:", OUTPUT_FILE)

