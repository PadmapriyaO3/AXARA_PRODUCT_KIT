import csv
import os
import statistics
from collections import defaultdict

import matplotlib.pyplot as plt

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.chart import BarChart, Reference

INPUT_FILE = "results/power_up_sequence_test_raw.csv"
OUTPUT_FILE = "results/power_up_sequence_test_results.xlsx"
PLOT_FILE = "results/plots/power_up_sequence_test.png"

SIMULTANEOUS_MS = 0.05      # turn-off start times closer than this are treated as simultaneous
GAP_TOL_PCT = 10            # measured gap must be within this % of (slot gap x time base)
GAP_TOL_MIN_MS = 0.05       # ... or within this absolute value (needed when the expected gap is 0)

PALETTE = ["4472C4", "ED7D31", "70AD47", "FFC000", "7030A0", "C00000"]

os.makedirs("results/plots", exist_ok=True)


def slot_number(code):
    """SWx_SEQ code -> slot number (0x01 = slot 0, 0x02 = slot 1 ...); None if the rail is off (0x00)."""
    return None if code == 0 else code - 1


measurements = []

with open(INPUT_FILE, "r", newline="") as file:

    reader = csv.DictReader(file)

    for row in reader:

        measurements.append({
            "Input_Vin": float(row["Input_Vin"]),
            "SW1_Code": int(row["SW1_Slot_Code"], 0),
            "SW2_Code": int(row["SW2_Slot_Code"], 0),
            "TBase_ms": float(row["SEQ_TBASE_ms"]),
            "SW1_Off_ms": float(row["SW1_Off_ms"]),
            "SW2_Off_ms": float(row["SW2_Off_ms"]),
            "Gap_ms": float(row["Gap_ms"]),
            "Observed_Order": row["Observed_Order"]
        })

if not measurements:
    raise ValueError("No measurement data found in CSV file.")

# one group per test condition (Vin, SW1 slot, SW2 slot, time base)
measurements.sort(key=lambda x: (x["Input_Vin"], x["SW1_Code"], x["SW2_Code"], x["TBase_ms"]))

grouped_data = defaultdict(list)

for row in measurements:

    grouped_data[(row["Input_Vin"], row["SW1_Code"], row["SW2_Code"], row["TBase_ms"])].append(row)

summary = []

for (vin, code1, code2, tbase), data in grouped_data.items():

    off1 = statistics.mean(r["SW1_Off_ms"] for r in data)    # mean if a condition was run more than once
    off2 = statistics.mean(r["SW2_Off_ms"] for r in data)
    gap = abs(off1 - off2)

    # power-down runs in REVERSE order: the rail with the higher slot turns off first
    if code1 == code2:
        expected_order = "simultaneous"
    else:
        expected_order = "SW1 first" if code1 > code2 else "SW2 first"

    if gap < SIMULTANEOUS_MS:
        observed_order = "simultaneous"
    else:
        observed_order = "SW1 first" if off1 < off2 else "SW2 first"

    expected_gap = abs(code1 - code2) * tbase
    gap_error_ms = gap - expected_gap
    gap_error_pct = (gap_error_ms / expected_gap * 100) if expected_gap > 0 else None

    order_ok = observed_order == expected_order
    gap_ok = abs(gap_error_ms) <= max(GAP_TOL_PCT / 100 * expected_gap, GAP_TOL_MIN_MS)

    s1, s2 = slot_number(code1), slot_number(code2)

    summary.append({
        "Condition": f"Vin {vin:g} V | SW1 slot {'off' if s1 is None else s1}, SW2 slot {'off' if s2 is None else s2} | {tbase:g} ms",
        "Input_Vin": vin,
        "SW1_Slot": s1,
        "SW2_Slot": s2,
        "TBase_ms": tbase,
        "SW1_Off_ms": off1,
        "SW2_Off_ms": off2,
        "Gap_ms": gap,
        "Expected_Gap_ms": expected_gap,
        "Gap_Error_pct": gap_error_pct,
        "Expected_Order": expected_order,
        "Observed_Order": observed_order,
        "Order_Result": "PASS" if order_ok else "FAIL",
        "Gap_Result": "PASS" if gap_ok else "FAIL"
    })

wb = Workbook()

HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill(start_color="305496", end_color="305496", fill_type="solid")

# Raw data sheet
ws_raw = wb.active
ws_raw.title = "Raw Data"

ws_raw.append([
    "Input Vin (V)",
    "SW1 Slot Code",
    "SW2 Slot Code",
    "SEQ_TBASE (ms)",
    "SW1 Turn-off (ms)",
    "SW2 Turn-off (ms)",
    "Gap (ms)",
    "Observed Order"
])

for cell in ws_raw[1]:
    cell.font = HEADER_FONT
    cell.fill = HEADER_FILL

for row in measurements:

    ws_raw.append([
        row["Input_Vin"],
        f"0x{row['SW1_Code']:02X}",
        f"0x{row['SW2_Code']:02X}",
        row["TBase_ms"],
        row["SW1_Off_ms"],
        row["SW2_Off_ms"],
        row["Gap_ms"],
        row["Observed_Order"]
    ])

# Summary sheet
ws_summary = wb.create_sheet("Summary")

ws_summary.append([
    "Condition",                     # A
    "Input Vin (V)",                 # B
    "SW1 Slot",                      # C
    "SW2 Slot",                      # D
    "SEQ_TBASE (ms)",                # E
    "SW1 Turn-off (ms)",             # F
    "SW2 Turn-off (ms)",             # G
    "Measured Gap (ms)",             # H
    "Expected Gap (ms)",             # I
    "Gap Error (%)",                 # J
    "Expected Order",                # K
    "Observed Order",                # L
    "Order Result",                  # M
    "Gap Result"                     # N
])

for cell in ws_summary[1]:
    cell.font = HEADER_FONT
    cell.fill = HEADER_FILL

for r in summary:

    ws_summary.append([
        r["Condition"],
        r["Input_Vin"],
        "off" if r["SW1_Slot"] is None else r["SW1_Slot"],
        "off" if r["SW2_Slot"] is None else r["SW2_Slot"],
        r["TBase_ms"],
        r["SW1_Off_ms"],
        r["SW2_Off_ms"],
        r["Gap_ms"],
        r["Expected_Gap_ms"],
        r["Gap_Error_pct"] if r["Gap_Error_pct"] is not None else "n/a",
        r["Expected_Order"],
        r["Observed_Order"],
        r["Order_Result"],
        r["Gap_Result"]
    ])

n = len(summary)

# CREATE EXCEL CHARTS

def add_bar_chart(title, y_title, min_col, max_col, anchor):

    chart = BarChart()
    chart.type = "col"
    chart.title = title
    chart.style = 13
    chart.x_axis.title = "Test condition"
    chart.y_axis.title = y_title
    chart.height = 10
    chart.width = 18
    chart.x_axis.delete = False
    chart.y_axis.delete = False

    chart.add_data(
        Reference(ws_summary, min_col=min_col, max_col=max_col, min_row=1, max_row=n + 1),
        titles_from_data=True
    )
    chart.set_categories(Reference(ws_summary, min_col=1, min_row=2, max_row=n + 1))

    # one colour per series
    for index, series in enumerate(chart.series):
        series.graphicalProperties.solidFill = PALETTE[index % len(PALETTE)]
        series.graphicalProperties.line.solidFill = PALETTE[index % len(PALETTE)]

    ws_summary.add_chart(chart, anchor)


add_bar_chart("Power-down: Turn-off Start After PWRON Falls", "Time (ms)", 6, 7, "P2")
add_bar_chart("Power-down: Measured vs Expected Gap", "Gap (ms)", 8, 9, "P24")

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
        ].width = min(max_length, 40) + 3

    for row in ws.iter_rows(min_row=2):

        for cell in row:
            cell.alignment = Alignment(horizontal="center")


wb.save(OUTPUT_FILE)

# PLOT: turn-off times and measured vs expected gap per condition

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6))

positions = list(range(n))
width = 0.35
labels = [r["Condition"] for r in summary]

for ax, series_list, ylabel, title in [
    (ax1,
     [("SW1", [r["SW1_Off_ms"] for r in summary]), ("SW2", [r["SW2_Off_ms"] for r in summary])],
     "Turn-off start after PWRON falls (ms)",
     "Power-down Turn-off Start"),
    (ax2,
     [("Measured", [r["Gap_ms"] for r in summary]), ("Expected", [r["Expected_Gap_ms"] for r in summary])],
     "Gap between SW1 and SW2 (ms)",
     "Measured vs Expected Gap"),
]:

    for index, (name, values) in enumerate(series_list):

        offset = (index - 0.5) * width
        bars = ax.bar(
            [p + offset for p in positions], values, width=width,
            color="#" + PALETTE[index % len(PALETTE)], label=name
        )

        for bar, value in zip(bars, values):
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height(),
                f"{value:.2f}",
                ha="center",
                va="bottom"
            )

    ax.set_xticks(positions)
    ax.set_xticklabels(labels, rotation=20, ha="right")
    ax.set_title(title)
    ax.set_xlabel("Test condition")
    ax.set_ylabel(ylabel)
    ax.grid(True, axis="y", linestyle="--", alpha=0.6)
    ax.legend()

plt.tight_layout()

plt.savefig(PLOT_FILE, dpi=300)
plt.show()

print("\n========== POWER-UP / POWER-DOWN SEQUENCE RESULTS ==========\n")

for r in summary:

    gap_err = "n/a" if r["Gap_Error_pct"] is None else f"{r['Gap_Error_pct']:+.1f} %"

    print(
        f"Vin: {r['Input_Vin']:.3f} V | "
        f"SW1 off: {r['SW1_Off_ms']:.3f} ms | "
        f"SW2 off: {r['SW2_Off_ms']:.3f} ms | "
        f"Gap: {r['Gap_ms']:.3f} ms (expected {r['Expected_Gap_ms']:.3f} ms, error {gap_err}) | "
        f"Order: {r['Observed_Order']} (expected {r['Expected_Order']}) {r['Order_Result']} | "
        f"Gap: {r['Gap_Result']}"
    )

print("\nExcel file saved:", OUTPUT_FILE)
print("Plot saved:", PLOT_FILE)
