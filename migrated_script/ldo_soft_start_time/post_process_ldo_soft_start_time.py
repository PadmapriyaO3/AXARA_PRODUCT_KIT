
import csv
import os
import statistics
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.chart import BarChart, Reference
from openpyxl.chart.series import DataPoint


PALETTE = [
    "4472C4",
    "ED7D31",
    "70AD47",
    "FFC000",
    "7030A0",
    "C00000"
]


def post_process(context, logger):

    results_dir = Path(
        os.environ.get("AXARA_RESULTS_DIR", r"C:\Axa\Results")
    )

    results_dir.mkdir(parents=True, exist_ok=True)

    plots_dir = results_dir / "plots"
    plots_dir.mkdir(parents=True, exist_ok=True)

    INPUT_FILE = results_dir / "ldo_soft_start_time_raw.csv"
    OUTPUT_FILE = results_dir / "ldo_soft_start_time_results.xlsx"
    PLOT_FILE = plots_dir / "ldo_soft_start_time.png"

    measurement_data = context.get("measurement_data")

    # Save raw measurement data to CSV
    fieldnames = [
        "Target_Vout",
        "Input_Vin",
        "Measured_Vout",
        "Soft_Start_us"
    ]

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
                "Measured_Vout": float(row["Measured_Vout"]),
                "Soft_Start_us": float(row["Soft_Start_us"])
            })

    if not measurements:
        logger.error("No measurement data found in CSV file.")

    # One group per test condition (Vin, target Vout), sorted by Vin
    measurements.sort(
        key=lambda x: (x["Input_Vin"], x["Target_Vout"])
    )

    grouped_data = defaultdict(list)

    for row in measurements:
        grouped_data[
            (row["Input_Vin"], row["Target_Vout"])
        ].append(row)

    summary = []

    for (vin, target), data in grouped_data.items():

        summary.append({
            "Condition": f"Vin {vin:g} V -> Vout {target:g} V",
            "Input_Vin": vin,
            "Target_Vout": target,
            "Measured_Vout": statistics.mean(
                r["Measured_Vout"] for r in data
            ),
            "Soft_Start_us": statistics.mean(
                r["Soft_Start_us"] for r in data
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
        "Measured Vout (V)",
        "Soft Start Time (us)"
    ])

    for cell in ws_raw[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL

    for row in measurements:

        ws_raw.append([
            row["Target_Vout"],
            row["Input_Vin"],
            row["Measured_Vout"],
            row["Soft_Start_us"]
        ])

    # Summary sheet
    ws_summary = wb.create_sheet("Summary")

    ws_summary.append([
        "Condition",
        "Input Vin (V)",
        "Target Vout (V)",
        "Measured Vout (V)",
        "Soft Start Time (us)"
    ])

    for cell in ws_summary[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL

    for row in summary:

        ws_summary.append([
            row["Condition"],
            row["Input_Vin"],
            row["Target_Vout"],
            row["Measured_Vout"],
            row["Soft_Start_us"]
        ])

    n = len(summary)

    # Create Excel chart: soft start time for each condition
    chart = BarChart()
    chart.type = "col"
    chart.title = "LDO Soft Start Time (10% to 90%)"
    chart.style = 13
    chart.x_axis.title = "Test condition"
    chart.y_axis.title = "Soft Start Time (us)"
    chart.height = 10
    chart.width = 18
    chart.legend = None
    chart.x_axis.delete = False
    chart.y_axis.delete = False

    chart.add_data(
        Reference(
            ws_summary,
            min_col=5,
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
        point.graphicalProperties.solidFill = (
            PALETTE[index % len(PALETTE)]
        )
        point.graphicalProperties.line.solidFill = (
            PALETTE[index % len(PALETTE)]
        )

        series.dPt.append(point)

    ws_summary.add_chart(chart, "H2")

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

    # Plot: soft start time per condition
    fig, ax = plt.subplots(figsize=(9, 6))

    labels = [row["Condition"] for row in summary]
    values = [row["Soft_Start_us"] for row in summary]

    colors = [
        "#" + PALETTE[index % len(PALETTE)]
        for index in range(n)
    ]

    bars = ax.bar(labels, values, width=0.5, color=colors)

    for bar, value in zip(bars, values):

        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height(),
            f"{value:.1f} us",
            ha="center",
            va="bottom"
        )

    ax.set_title(
        "LDO Soft Start Time (10% to 90% of final VOUT)"
    )
    ax.set_xlabel("Test condition")
    ax.set_ylabel("Soft Start Time (us)")
    ax.grid(True, axis="y", linestyle="--", alpha=0.6)

    plt.tight_layout()
    plt.savefig(PLOT_FILE, dpi=300)
    plt.close(fig)

    logger.info("========== LDO SOFT START TIME RESULTS ==========")

    for row in summary:

        logger.info(
            f"Vin: {row['Input_Vin']:.3f} V | "
            f"Target Vout: {row['Target_Vout']:.3f} V | "
            f"Measured Vout: {row['Measured_Vout']:.4f} V | "
            f"Soft Start Time: {row['Soft_Start_us']:.3f} us"
        )

    logger.info(f"Excel file saved: {OUTPUT_FILE}")
    logger.info(f"Plot saved: {PLOT_FILE}")
