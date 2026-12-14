import csv
import os
import statistics
from collections import defaultdict
from itertools import groupby

import matplotlib.pyplot as plt

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.chart import ScatterChart, Reference, Series

INPUT_FILE = "results/buck_dvs_ramp_rate_raw.csv"
OUTPUT_FILE = "results/buck_dvs_ramp_rate_results.xlsx"
PLOT_FILE = "results/plots/buck_dvs_ramp_rate.png"

# Programmed SW_RAMP settings (mV/us), in the order they are run in the test script.
# Only used if the raw CSV has no "Ramp_Setting" column (setting inferred from row order).
RAMP_ORDER = [7.8, 15.6, 3.9, 1.95]

PALETTE = ["4472C4", "ED7D31", "70AD47", "FFC000", "7030A0", "C00000"]

os.makedirs("results/plots", exist_ok=True)

measurements = []
counters = defaultdict(int)

with open(INPUT_FILE, "r", newline="") as file:

    reader = csv.DictReader(file)
    has_setting = "Ramp_Setting" in (reader.fieldnames or [])

    for row in reader:

        vin = float(row["Input_Vin"])
        target = float(row["Target_Vout"])

        if has_setting:
            setting = float(row["Ramp_Setting"])
        else:
            index = counters[(vin, target)]
            setting = RAMP_ORDER[index % len(RAMP_ORDER)]
            counters[(vin, target)] += 1

        measurements.append({
            "Target_Vout": target,
            "Input_Vin": vin,
            "Ramp_Setting": setting,
            "Measured_Vout": float(row["Measured_Vout"]),
            "Ramp_Rate": float(row["Ramp rate"])
        })

if not measurements:
    raise ValueError("No measurement data found in CSV file.")

if not has_setting:
    print("WARNING: no 'Ramp_Setting' column in CSV - programmed ramp rate inferred from row order "
          f"{RAMP_ORDER}. This is wrong if any point was skipped (scope did not trigger).\n")

# errors vs. target / programmed setting
for row in measurements:
    row["Vout_Error_mV"] = (row["Measured_Vout"] - row["Target_Vout"]) * 1000
    row["Ramp_Error_pct"] = (row["Ramp_Rate"] - row["Ramp_Setting"]) / row["Ramp_Setting"] * 100

# one group per test condition (Vin, target Vout, ramp setting), sorted by Vin, Vout, ramp
measurements.sort(key=lambda x: (x["Input_Vin"], x["Target_Vout"], x["Ramp_Setting"]))

grouped_data = defaultdict(list)

for row in measurements:

    grouped_data[(row["Input_Vin"], row["Target_Vout"], row["Ramp_Setting"])].append(row)

summary = []

for (vin, target, setting), data in grouped_data.items():

    summary.append({
        "Condition": f"Vin {vin:g} V -> Vout {target:g} V",
        "Input_Vin": vin,
        "Target_Vout": target,
        "Ramp_Setting": setting,
        "Measured_Vout": statistics.mean(r["Measured_Vout"] for r in data),   # mean if a condition was run more than once
        "Vout_Error_mV": statistics.mean(r["Vout_Error_mV"] for r in data),
        "Ramp_Rate": statistics.mean(r["Ramp_Rate"] for r in data),
        "Ramp_Error_pct": statistics.mean(r["Ramp_Error_pct"] for r in data)
    })

wb = Workbook()

HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill(start_color="305496", end_color="305496", fill_type="solid")

# Raw data sheet
ws_raw = wb.active
ws_raw.title = "Raw Data"

ws_raw.append([
    "Target Vout (V)",
    "Input Vin (V)",
    "Programmed Ramp (mV/us)",
    "Measured Vout (V)",
    "Vout Error (mV)",
    "Actual Ramp Rate (mV/us)",
    "Ramp Error (%)"
])

for cell in ws_raw[1]:
    cell.font = HEADER_FONT
    cell.fill = HEADER_FILL

for row in measurements:

    ws_raw.append([
        row["Target_Vout"],
        row["Input_Vin"],
        row["Ramp_Setting"],
        row["Measured_Vout"],
        row["Vout_Error_mV"],
        row["Ramp_Rate"],
        row["Ramp_Error_pct"]
    ])

# Summary sheet
ws_summary = wb.create_sheet("Summary")

ws_summary.append([
    "Condition",                    # A
    "Input Vin (V)",                # B
    "Target Vout (V)",              # C
    "Programmed Ramp (mV/us)",      # D
    "Measured Vout (V)",            # E
    "Vout Error (mV)",              # F
    "Actual Ramp Rate (mV/us)",     # G
    "Ramp Error (%)"                # H
])

for cell in ws_summary[1]:
    cell.font = HEADER_FONT
    cell.fill = HEADER_FILL

# rows of each (Vin, Vout) condition are contiguous -> one chart series per condition
blocks = []

for (vin, target), rows in groupby(summary, key=lambda r: (r["Input_Vin"], r["Target_Vout"])):

    rows = list(rows)
    first_row = ws_summary.max_row + 1

    for r in rows:

        ws_summary.append([
            r["Condition"],
            r["Input_Vin"],
            r["Target_Vout"],
            r["Ramp_Setting"],
            r["Measured_Vout"],
            r["Vout_Error_mV"],
            r["Ramp_Rate"],
            r["Ramp_Error_pct"]
        ])

    blocks.append((rows[0]["Condition"], first_row, ws_summary.max_row))

# CREATE EXCEL CHARTS: actual ramp rate and ramp error vs programmed ramp setting

def add_chart(title, y_col, y_title, anchor):

    chart = ScatterChart()
    chart.title = title
    chart.style = 13
    chart.x_axis.title = "Programmed ramp rate (mV/us)"
    chart.y_axis.title = y_title
    chart.height = 10
    chart.width = 18
    chart.x_axis.delete = False
    chart.y_axis.delete = False

    for index, (label, first_row, last_row) in enumerate(blocks):

        series = Series(
            Reference(ws_summary, min_col=y_col, min_row=first_row, max_row=last_row),
            Reference(ws_summary, min_col=4, min_row=first_row, max_row=last_row),
            title=label
        )

        color = PALETTE[index % len(PALETTE)]
        series.marker.symbol = "circle"
        series.marker.size = 7
        series.marker.graphicalProperties.solidFill = color
        series.marker.graphicalProperties.line.solidFill = color
        series.graphicalProperties.line.solidFill = color

        chart.series.append(series)

    ws_summary.add_chart(chart, anchor)


add_chart("Actual vs Programmed DVS Ramp Rate", 7, "Actual ramp rate (mV/us)", "K2")
add_chart("DVS Ramp Rate Error", 8, "Ramp error (%)", "K24")

# FORMAT EXCEL SHEETS

for ws in [ws_raw, ws_summary]:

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

# PLOT: actual ramp rate and ramp error vs programmed ramp rate per condition

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6))

all_settings = sorted({r["Ramp_Setting"] for r in summary})

ax1.plot(all_settings, all_settings, "k--", linewidth=1, label="Ideal")

for index, (label, first_row, last_row) in enumerate(blocks):

    rows = [r for r in summary if r["Condition"] == label]
    rows.sort(key=lambda r: r["Ramp_Setting"])

    color = "#" + PALETTE[index % len(PALETTE)]

    ax1.plot(
        [r["Ramp_Setting"] for r in rows],
        [r["Ramp_Rate"] for r in rows],
        marker="o", color=color, label=label
    )

    ax2.plot(
        [r["Ramp_Setting"] for r in rows],
        [r["Ramp_Error_pct"] for r in rows],
        marker="o", color=color, label=label
    )

ax1.set_title("Actual vs Programmed DVS Ramp Rate")
ax1.set_xlabel("Programmed ramp rate (mV/us)")
ax1.set_ylabel("Actual ramp rate (mV/us)")

ax2.axhline(0, color="black", linewidth=0.8)
ax2.set_title("DVS Ramp Rate Error")
ax2.set_xlabel("Programmed ramp rate (mV/us)")
ax2.set_ylabel("Ramp error (%)")

for ax in (ax1, ax2):
    ax.grid(True, linestyle="--", alpha=0.6)
    ax.legend()

plt.tight_layout()

plt.savefig(PLOT_FILE, dpi=300)
plt.show()

print("\n========== BUCK DVS RAMP RATE RESULTS ==========\n")

for r in summary:

    print(
        f"Vin: {r['Input_Vin']:.3f} V | "
        f"Target Vout: {r['Target_Vout']:.3f} V | "
        f"Programmed: {r['Ramp_Setting']:g} mV/us | "
        f"Actual: {r['Ramp_Rate']:.3f} mV/us ({r['Ramp_Error_pct']:+.1f} %) | "
        f"Final Vout: {r['Measured_Vout']:.4f} V ({r['Vout_Error_mV']:+.1f} mV)"
    )

print("\nExcel file saved:", OUTPUT_FILE)
print("Plot saved:", PLOT_FILE)
