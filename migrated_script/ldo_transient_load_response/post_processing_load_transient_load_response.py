
import csv
import os
import statistics

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt

from pathlib import Path
from collections import defaultdict

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.chart import BarChart, Reference
from openpyxl.chart.series import DataPoint


def post_process(context, logger):

    results_dir = Path(
        os.environ.get("AXARA_RESULTS_DIR", r"C:\Axa\Results")
    )

    plots_dir = results_dir / "plots"
    plots_dir.mkdir(parents=True, exist_ok=True)

    INPUT_FILE = results_dir / "ldo_transient_load_response_raw.csv"
    OUTPUT_FILE = results_dir / "ldo_transient_load_response_results.xlsx"
    PLOT_FILE = plots_dir / "ldo_transient_load_response.png"

    measurement_data = context.get("measurement_data")

    LOAD_START_MA = 10

    DRIVER_UNIT_TO_MV = 1000

    PALETTE = [
        "4472C4",
        "ED7D31",
        "70AD47",
        "FFC000",
        "7030A0",
        "C00000"
    ]

    fieldnames = [
        "Target_Vout",
        "Input_Vin",
        "Load_Current",
        "Measured_Vout",
        "Undershoot voltage"
    ]

    # Save raw measurements
    with open(INPUT_FILE, "w", newline="") as file:

        writer = csv.DictWriter(file, fieldnames=fieldnames)

        writer.writeheader()
        writer.writerows(measurement_data)

    logger.info("Raw measurements saved successfully.")

    measurements = []

    with open(INPUT_FILE, "r", newline="") as file:

        reader = csv.DictReader(file)

        for row in reader:

            measurements.append({
                "Target_Vout": float(row["Target_Vout"]),
                "Input_Vin": float(row["Input_Vin"]),
                "Load_mA": float(row["Load_Current"]) * 1000,
                "Measured_Vout": float(row["Measured_Vout"]),
                "Undershoot_mV": float(row["Undershoot voltage"]) * DRIVER_UNIT_TO_MV
            })

    if not measurements:
        logger.error("No measurement data found in CSV file.")

    # Undershoot as % of target Vout
    for row in measurements:

        row["Undershoot_pct"] = (
            row["Undershoot_mV"] /
            (row["Target_Vout"] * 1000)
        ) * 100

    # Group by Vin, target Vout and final load
    measurements.sort(
        key=lambda x: (
            x["Input_Vin"],
            x["Target_Vout"],
            x["Load_mA"]
        )
    )

    grouped_data = defaultdict(list)

    for row in measurements:

        grouped_data[
            (
                row["Input_Vin"],
                row["Target_Vout"],
                row["Load_mA"]
            )
        ].append(row)

    summary = []

    for (vin, target, load), data in grouped_data.items():

        summary.append({
            "Condition": (
                f"Vin {vin:g} V -> Vout {target:g} V "
                f"({LOAD_START_MA:g}->{load:g} mA)"
            ),
            "Input_Vin": vin,
            "Target_Vout": target,
            "Load_Step": f"{LOAD_START_MA:g} -> {load:g}",
            "Measured_Vout": statistics.mean(
                r["Measured_Vout"] for r in data
            ),
            "Undershoot_mV": statistics.mean(
                r["Undershoot_mV"] for r in data
            ),
            "Undershoot_pct": statistics.mean(
                r["Undershoot_pct"] for r in data
            )
        })

    wb = Workbook()

    HEADER_FONT = Font(bold=True, color="FFFFFF")

    HEADER_FILL = PatternFill(
        start_color="305496",
        end_color="305496",
        fill_type="solid"
    )

    # Raw data sheet
    ws_raw = wb.active
    ws_raw.title = "Raw Data"

    ws_raw.append([
        "Target Vout (V)",
        "Input Vin (V)",
        "Load Current (mA)",
        "Measured Vout (V)",
        "Undershoot (mV)",
        "Undershoot (%)"
    ])

    for cell in ws_raw[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL

    for row in measurements:

        ws_raw.append([
            row["Target_Vout"],
            row["Input_Vin"],
            row["Load_mA"],
            row["Measured_Vout"],
            row["Undershoot_mV"],
            row["Undershoot_pct"]
        ])

    # Summary sheet
    ws_summary = wb.create_sheet("Summary")

    ws_summary.append([
        "Condition",
        "Input Vin (V)",
        "Target Vout (V)",
        "Load Step (mA)",
        "Measured Vout (V)",
        "Undershoot (mV)",
        "Undershoot (%)"
    ])

    for cell in ws_summary[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL

    for row in summary:

        ws_summary.append([
            row["Condition"],
            row["Input_Vin"],
            row["Target_Vout"],
            row["Load_Step"],
            row["Measured_Vout"],
            row["Undershoot_mV"],
            row["Undershoot_pct"]
        ])

    n = len(summary)

    # Excel chart: undershoot for each condition
    chart = BarChart()

    chart.type = "col"
    chart.title = "LDO Transient Load Response - Undershoot"
    chart.style = 13
    chart.x_axis.title = "Test condition"
    chart.y_axis.title = "Undershoot (mV)"
    chart.height = 10
    chart.width = 18
    chart.legend = None
    chart.x_axis.delete = False
    chart.y_axis.delete = False

    chart.add_data(
        Reference(
            ws_summary,
            min_col=6,
            min_row=1,
            max_row=n + 1
        ),
        titles_from_data=True
    )

    chart.set_categories(
        Reference(
            ws_summary,
            min_col=1,
            min_row=2,
            max_row=n + 1
        )
    )

    series = chart.series[0]

    # One colour per condition
    for index in range(n):

        point = DataPoint(idx=index)

        point.graphicalProperties.solidFill = PALETTE[
            index % len(PALETTE)
        ]

        point.graphicalProperties.line.solidFill = PALETTE[
            index % len(PALETTE)
        ]

        series.dPt.append(point)

    ws_summary.add_chart(chart, "J2")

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

    # Plot: undershoot per condition
    fig, ax = plt.subplots(figsize=(9, 6))

    labels = [row["Condition"] for row in summary]
    values = [row["Undershoot_mV"] for row in summary]

    colors = [
        "#" + PALETTE[i % len(PALETTE)]
        for i in range(n)
    ]

    bars = ax.bar(
        labels,
        values,
        width=0.5,
        color=colors
    )

    for bar, value in zip(bars, values):

        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height(),
            f"{value:.1f} mV",
            ha="center",
            va="bottom"
        )

    ax.set_title("LDO Transient Load Response - Undershoot")
    ax.set_xlabel("Test condition")
    ax.set_ylabel("Undershoot (mV)")
    ax.grid(True, axis="y", linestyle="--", alpha=0.6)

    plt.setp(
        ax.get_xticklabels(),
        rotation=20,
        ha="right"
    )

    plt.tight_layout()
    plt.savefig(PLOT_FILE, dpi=300)
    plt.close()

    logger.info("========== LDO TRANSIENT LOAD RESPONSE RESULTS ==========")

    for row in summary:

        logger.info(
            f"Vin: {row['Input_Vin']:.3f} V | "
            f"Target Vout: {row['Target_Vout']:.3f} V | "
            f"Load step: {row['Load_Step']} mA | "
            f"Measured Vout: {row['Measured_Vout']:.4f} V | "
            f"Undershoot: {row['Undershoot_mV']:.3f} mV "
            f"({row['Undershoot_pct']:.3f} %)"
        )

    logger.info(f"Excel file saved: {OUTPUT_FILE}")
    logger.info(f"Plot saved: {PLOT_FILE}")
