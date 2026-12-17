import csv
import os
from collections import defaultdict

import matplotlib.pyplot as plt

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.chart import BarChart, Reference

INPUT_FILE = "results/transient_load_regulation_buck_raw.csv"
OUTPUT_FILE = "results/transient_load_regulation_buck_results.xlsx"
PLOT_FILE = "results/plots/transient_load_regulation_buck.png"

PALETTE = ["4472C4", "ED7D31", "70AD47", "FFC000", "7030A0", "C00000"]

os.makedirs("results/plots", exist_ok=True)

# events[target]["Undershoot" / "Overshoot"] = row
events = defaultdict(dict)

with open(INPUT_FILE, "r", newline="") as file:

    reader = csv.DictReader(file)

    for row in reader:

        over_txt = row["Overshoot voltage"].strip()
        under_txt = row["Undershoot voltage"].strip()

        # each CSV row belongs to exactly one event; the other column is blank
        if under_txt != "":
            event, value = "Undershoot", float(under_txt)
        elif over_txt != "":
            event, value = "Overshoot", float(over_txt)
        else:
            continue

        events[float(row["Target_Vout"])][event] = {
            "Input_Vin": float(row["Input_Vin"]),
            "Load_Current": abs(float(row["Load_Current"])),   # SMU sinks current (negative) -> magnitude
            "Value_mV": value
        }

if not events:
    raise ValueError("No measurement data found in CSV file.")

# SUMMARY PER TARGET VOLTAGE
#   Undershoot row : load stepped UP   (low -> high)
#   Overshoot row  : load stepped DOWN (high -> low)
summary = []

for target in sorted(events):

    u = events[target].get("Undershoot")
    o = events[target].get("Overshoot")

    summary.append({
        "Target_Vout": target,
        "Input_Vin": (u or o)["Input_Vin"],
        "Load_Low": o["Load_Current"] if o else None,
        "Load_High": u["Load_Current"] if u else None,
        "Undershoot_mV": u["Value_mV"] if u else None,
        "Overshoot_mV": o["Value_mV"] if o else None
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
    "Load Current After Step (A)",
    "Event",
    "Transient (mV)"
])

for cell in ws_raw[1]:
    cell.font = HEADER_FONT
    cell.fill = HEADER_FILL

for target in sorted(events):

    for event in ("Undershoot", "Overshoot"):

        d = events[target].get(event)

        if d:
            ws_raw.append([
                target,
                d["Input_Vin"],
                d["Load_Current"],
                event,
                d["Value_mV"]
            ])

# Summary sheet
ws_summary = wb.create_sheet("Summary")

ws_summary.append([
    "Target Vout (V)",           # A
    "Input Vin (V)",             # B
    "Load Low (A)",              # C
    "Load High (A)",             # D
    "Undershoot, load up (mV)",  # E
    "Overshoot, load down (mV)"  # F
])

for cell in ws_summary[1]:
    cell.font = HEADER_FONT
    cell.fill = HEADER_FILL

for r in summary:

    ws_summary.append([
        r["Target_Vout"],
        r["Input_Vin"],
        r["Load_Low"],
        r["Load_High"],
        r["Undershoot_mV"],
        r["Overshoot_mV"]
    ])

n = len(summary)

# CREATE EXCEL CHART: undershoot and overshoot for each target voltage

chart = BarChart()
chart.type = "col"
chart.title = "buck Load Transient Response"
chart.style = 13
chart.x_axis.title = "Target Vout (V)"
chart.y_axis.title = "Voltage excursion (mV)"
chart.height = 10
chart.width = 18
chart.x_axis.delete = False
chart.y_axis.delete = False

for col in (5, 6):
    chart.add_data(
        Reference(ws_summary, min_col=col, min_row=1, max_row=n + 1),
        titles_from_data=True
    )

chart.set_categories(Reference(ws_summary, min_col=1, min_row=2, max_row=n + 1))

for index, series in enumerate(chart.series):
    series.graphicalProperties.solidFill = PALETTE[index]
    series.graphicalProperties.line.solidFill = PALETTE[index]

ws_summary.add_chart(chart, "H2")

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

# PLOT: undershoot and overshoot per target voltage

nan = float("nan")
labels = [f"{r['Target_Vout']:g} V" for r in summary]
x = list(range(n))
w = 0.38

fig, ax = plt.subplots(figsize=(9, 6))

ax.bar([i - w / 2 for i in x],
       [nan if r["Undershoot_mV"] is None else r["Undershoot_mV"] for r in summary],
       w, color="#" + PALETTE[0], label="Undershoot (load up)")
ax.bar([i + w / 2 for i in x],
       [nan if r["Overshoot_mV"] is None else r["Overshoot_mV"] for r in summary],
       w, color="#" + PALETTE[1], label="Overshoot (load down)")

first = summary[0]
if first["Load_Low"] is not None and first["Load_High"] is not None:
    step_txt = f" ({first['Load_Low']:g} A <-> {first['Load_High']:g} A)"
else:
    step_txt = ""

ax.set_title("buck Load Transient Response" + step_txt)
ax.set_xlabel("Target Vout")
ax.set_ylabel("Voltage excursion (mV)")
ax.set_xticks(x)
ax.set_xticklabels(labels)
ax.grid(True, axis="y", linestyle="--", alpha=0.6)
ax.legend()

plt.tight_layout()

plt.savefig(PLOT_FILE, dpi=300)
plt.show()

print("\n========== LOAD TRANSIENT RESULTS ==========\n")


def fmt(value):
    return "n/a" if value is None else f"{value:.3f} mV"


for r in summary:

    print(
        f"Target Vout: {r['Target_Vout']:.3f} V | "
        f"Undershoot: {fmt(r['Undershoot_mV'])} | "
        f"Overshoot: {fmt(r['Overshoot_mV'])}"
    )

print("\nExcel file saved:", OUTPUT_FILE)
print("Plot saved:", PLOT_FILE)
