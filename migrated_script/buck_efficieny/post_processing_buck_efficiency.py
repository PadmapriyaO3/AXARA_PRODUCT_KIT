
import csv
import os
from math import lgamma
from pathlib import Path
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.chart import ScatterChart, Series, Reference
from openpyxl.chart.marker import Marker
from openpyxl.chart.shapes import GraphicalProperties


PALETTE = ["4472C4", "ED7D31", "70AD47", "FFC000", "7030A0", "C00000"]


def post_process(context, logger):

    measurement_data = context.get("measurement_data")

    results_dir = Path(
        os.environ.get("AXARA_RESULTS_DIR", r"C:\Axa\Results")
    )

    INPUT_FILE = results_dir / "efficiency_buck_raw.csv"
    OUTPUT_FILE = results_dir / "efficiency_buck_results.xlsx"
    PLOT_FILE = results_dir / "plots" / "efficiency_buck.png"

    os.makedirs(results_dir / "plots", exist_ok=True)

    measurements = []

    for row in measurement_data:

        measurements.append({
            "Target_Vout": float(row["Target_Vout"]),
            "Input_Vin": float(row["Input_Vin"]),
            "Input_Iin": float(row["Input_Iin"]),
            "Measured_Vout": float(row["Measured_Vout"]),
            "Iout": float(row["Iout"]),
            "Efficiency": float(row["Efficiency"])
        })

    if not measurements:
        logger.error("No measurement data found.")

    # Save raw measurements
    with open(INPUT_FILE, "w", newline="") as file:

        fieldnames = [
            "Target_Vout",
            "Input_Vin",
            "Input_Iin",
            "Measured_Vout",
            "Iout",
            "Efficiency"
        ]

        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(measurements)

    logger.info(f"Raw measurements saved: {INPUT_FILE}")

    grouped_data = defaultdict(list)

    for row in measurements:
        grouped_data[row["Target_Vout"]].append(row)

    for target in grouped_data:
        grouped_data[target].sort(
            key=lambda x: x["Iout"]
        )

    summary = []

    for target, data in sorted(grouped_data.items()):

        if len(data) < 2:
            logger.error(
                f"Need at least two load points for target {target} V."
            )

        peak = max(data, key=lambda x: x["Efficiency"])
        effs = [row["Efficiency"] for row in data]

        summary.append({
            "Target_Vout": target,
            "Load_Min": data[0]["Iout"],
            "Load_Max": data[-1]["Iout"],
            "Eff_Min_Load": data[0]["Efficiency"],
            "Eff_Max_Load": data[-1]["Efficiency"],
            "Peak_Eff": peak["Efficiency"],
            "Peak_Eff_Load": peak["Iout"],
            "Avg_Eff": sum(effs) / len(effs)
        })

    wb = Workbook()

    # Raw data sheet
    ws_raw = wb.active
    ws_raw.title = "Raw Data"

    headers = [
        "Target Vout (V)",
        "Input Vin (V)",
        "Input Iin (A)",
        "Measured Vout (V)",
        "Load Current (A)",
        "Efficiency (%)"
    ]

    ws_raw.append(headers)

    for cell in ws_raw[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(
            start_color="305496",
            end_color="305496",
            fill_type="solid"
        )

    # Rows are written grouped by target
    row_ranges = {}
    excel_row = 2

    for target, data in sorted(grouped_data.items()):

        first_row = excel_row

        for row in data:

            ws_raw.append([
                row["Target_Vout"],
                row["Input_Vin"],
                row["Input_Iin"],
                row["Measured_Vout"],
                row["Iout"],
                row["Efficiency"]
            ])

            excel_row += 1

        row_ranges[target] = (first_row, excel_row - 1)

    # Summary sheet
    ws_summary = wb.create_sheet("Summary")

    summary_headers = [
        "Target Vout (V)",
        "Load Min (A)",
        "Load Max (A)",
        "Efficiency @ Load Min (%)",
        "Efficiency @ Load Max (%)",
        "Peak Efficiency (%)",
        "Load at Peak Efficiency (A)",
        "Average Efficiency (%)"
    ]

    ws_summary.append(summary_headers)

    for cell in ws_summary[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(
            start_color="305496",
            end_color="305496",
            fill_type="solid"
        )

    for row in summary:

        ws_summary.append([
            row["Target_Vout"],
            row["Load_Min"],
            row["Load_Max"],
            row["Eff_Min_Load"],
            row["Eff_Max_Load"],
            row["Peak_Eff"],
            row["Peak_Eff_Load"],
            row["Avg_Eff"]
        ])

    # Create Excel chart
    chart = ScatterChart()

    chart.title = "buck Efficiency vs Load Current"
    chart.style = 13
    chart.x_axis.title = "Load Current (A)"
    chart.y_axis.title = "Efficiency (%)"
    chart.height = 10
    chart.width = 18
    chart.x_axis.delete = False
    chart.y_axis.delete = False

    for index, target in enumerate(sorted(grouped_data)):

        first_row, last_row = row_ranges[target]

        x_values = Reference(
            ws_raw,
            min_col=5,
            min_row=first_row,
            max_row=last_row
        )

        y_values = Reference(
            ws_raw,
            min_col=6,
            min_row=first_row,
            max_row=last_row
        )

        series = Series(
            y_values,
            x_values,
            title=f"Target Vout = {target} V"
        )

        color = PALETTE[index % len(PALETTE)]

        series.graphicalProperties.line.solidFill = color
        series.graphicalProperties.line.width = 25000

        series.marker = Marker(symbol="circle", size=6)
        series.marker.graphicalProperties = GraphicalProperties(
            solidFill=color
        )
        series.marker.graphicalProperties.line.solidFill = color

        chart.series.append(series)

    ws_summary.add_chart(chart, "L2")

    # Format Excel sheets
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

    # Plot: efficiency vs load current
    fig, ax = plt.subplots(figsize=(10, 6))

    for index, (target, data) in enumerate(sorted(grouped_data.items())):

        load = [row["Iout"] for row in data]
        eff = [row["Efficiency"] for row in data]

        color = "#" + PALETTE[index % len(PALETTE)]

        ax.plot(
            load,
            eff,
            marker="o",
            linewidth=2,
            color=color,
            label=f"Target Vout = {target} V"
        )

    ax.set_title("buck Efficiency vs Load Current")
    ax.set_xlabel("Load Current (A)")
    ax.set_ylabel("Efficiency (%)")
    ax.grid(True, linestyle="--", alpha=0.6)
    ax.legend()

    plt.tight_layout()
    plt.savefig(PLOT_FILE, dpi=300)
    plt.close(fig)

    logger.info("========== EFFICIENCY RESULTS ==========")

    for row in summary:

        logger.info(
            f"Target Vout: {row['Target_Vout']:.3f} V | "
            f"Peak Efficiency: {row['Peak_Eff']:.3f} % "
            f"@ {row['Peak_Eff_Load']:.3f} A | "
            f"Average Efficiency: {row['Avg_Eff']:.3f} %"
        )

    logger.info(f"Excel file saved: {OUTPUT_FILE}")
    logger.info(f"Plot saved: {PLOT_FILE}")
