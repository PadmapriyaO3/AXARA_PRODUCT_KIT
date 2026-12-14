import csv
import os

import matplotlib.pyplot as plt

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.chart import BarChart, Reference

INPUT_FILE = "results/vmon_quiescent_current_raw.csv"
OUTPUT_FILE = "results/vmon_quiescent_current_results.xlsx"
PLOT_FILE = "results/plots/vmon_quiescent_current.png"

# PF5103 datasheet Table 59 (VMON electrical characteristics)
IQON_TYP_UA = 17        # block quiescent current when enabled, typ
IQON_MAX_UA = 30        # block quiescent current when enabled, max (no min)

os.makedirs("results/plots", exist_ok=True)

measurements = []

with open(INPUT_FILE, "r", newline="") as file:

    reader = csv.DictReader(file)

    for row in reader:

        vin = float(row["Input_Vin"])
        target = float(row["Target_Vout"])

        measurements.append({
            "Condition": f"Vin {vin:g} V, SW1 {target:g} V",
            "Input_Vin": vin,
            "Target_Vout": target,
            "VMON_ON_Current": float(row["VMON_ON_Current_uA"]),
            "VMON_OFF_Current": float(row["VMON_OFF_Current_uA"]),
            "IQON": float(row["IQON_uA"]),                       # as collected by the test script (On - Off)
            "IQON_Typ": IQON_TYP_UA,
            "IQON_Max": IQON_MAX_UA
        })

if not measurements:
    raise ValueError("No measurement data found in CSV file.")

wb = Workbook()

HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill(start_color="305496", end_color="305496", fill_type="solid")

# Results sheet
ws = wb.active
ws.title = "Results"

ws.append([
    "Condition",                        # A
    "Input Vin (V)",                    # B
    "Target Vout (V)",                  # C
    "VIN Current, VMON On (uA)",        # D
    "VIN Current, VMON Off (uA)",       # E
    "IQON (uA)",                        # F
    "Datasheet Typ (uA)",               # G
    "Datasheet Max (uA)"                # H
])

for cell in ws[1]:
    cell.font = HEADER_FONT
    cell.fill = HEADER_FILL

for row in measurements:

    ws.append([
        row["Condition"],
        row["Input_Vin"],
        row["Target_Vout"],
        row["VMON_ON_Current"],
        row["VMON_OFF_Current"],
        row["IQON"],
        row["IQON_Typ"],
        row["IQON_Max"]
    ])

last_row = ws.max_row

# CREATE EXCEL CHART: measured IQON against the datasheet typ / max

chart = BarChart()
chart.type = "col"
chart.title = "VMON Block Quiescent Current (IQON)"
chart.style = 13
chart.y_axis.title = "Current (uA)"
chart.x_axis.title = "Test condition"
chart.height = 10
chart.width = 18
chart.x_axis.delete = False
chart.y_axis.delete = False

chart.add_data(
    Reference(ws, min_col=6, max_col=8, min_row=1, max_row=last_row),   # F:H, titles from header
    titles_from_data=True
)
chart.set_categories(Reference(ws, min_col=1, min_row=2, max_row=last_row))

ws.add_chart(chart, "J2")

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

# PLOT: measured IQON against the datasheet typ / max

fig, ax = plt.subplots(figsize=(11, 6))

labels = [r["Condition"] for r in measurements]
positions = range(len(measurements))

bars = ax.bar(
    list(positions),
    [r["IQON"] for r in measurements],
    0.4, label="Measured IQON (On - Off)", color="#4472C4"
)

ax.bar_label(bars, fmt="%.2f", padding=2)

ax.axhline(IQON_TYP_UA, color="green", linestyle=":", linewidth=1.5, label=f"Datasheet typ ({IQON_TYP_UA} uA)")
ax.axhline(IQON_MAX_UA, color="red", linestyle="--", linewidth=1.5, label=f"Datasheet max ({IQON_MAX_UA} uA)")
ax.axhline(0, color="black", linewidth=0.8)

ax.set_xticks(list(positions))
ax.set_xticklabels(labels)
ax.set_title("PF5103 VMON Block Quiescent Current (IQON)")
ax.set_ylabel("Current (uA)")
ax.grid(True, axis="y", linestyle="--", alpha=0.6)
ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0))

plt.tight_layout()

plt.savefig(PLOT_FILE, dpi=300)
plt.show()

print("\n========== VMON QUIESCENT CURRENT (IQON) RESULTS ==========\n")

for r in measurements:

    print(
        f"Vin: {r['Input_Vin']:.3f} V | "
        f"SW1 Vout: {r['Target_Vout']:.3f} V | "
        f"I(VMON on): {r['VMON_ON_Current']:.3f} uA | "
        f"I(VMON off): {r['VMON_OFF_Current']:.3f} uA | "
        f"IQON: {r['IQON']:.3f} uA"
    )

print(f"\nDatasheet IQON: typ {IQON_TYP_UA} uA, max {IQON_MAX_UA} uA (no min).")

print("\nExcel file saved:", OUTPUT_FILE)
print("Plot saved:", PLOT_FILE)
