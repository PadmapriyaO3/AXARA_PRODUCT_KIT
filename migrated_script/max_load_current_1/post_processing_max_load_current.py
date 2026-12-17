import csv
import os
import statistics
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.chart import BarChart, Reference
from openpyxl.chart.series import DataPoint


def post_processing(context, logger):

    measurement_data = context.get("measurement_data")

    if not measurement_data:
        raise ValueError("No measurement data found in context.")

    RESULTS_DIR = os.environ.get(
        "AXARA_RESULTS_DIR",
        r"C:\Axa\Results"
    )

    INPUT_FILE = os.path.join(
        RESULTS_DIR,
        "max_load_current_raw.csv"
    )

    OUTPUT_FILE = os.path.join(
        RESULTS_DIR,
        "max_load_current_results.xlsx"
    )

    PLOT_DIR = os.path.join(RESULTS_DIR, "plots")

    PLOT_FILE = os.path.join(
        PLOT_DIR,
        "max_load_current.png"
    )

    PALETTE = [
        "4472C4",
        "ED7D31",
        "70AD47",
        "FFC000",
        "7030A0",
        "C00000"
    ]

    os.makedirs(PLOT_DIR, exist_ok=True)

    # Generate raw CSV
    fieldnames = [
        "Target_Vout",
        "Input_Vin",
        "Load_Current",
        "Measured_Vout"
    ]

    with open(INPUT_FILE, "w", newline="") as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames
        )

        writer.writeheader()
        writer.writerows(measurement_data)

    logger.info("Raw measurements saved successfully.")

    # Read measurement data
    measurements = []

    with open(INPUT_FILE, "r", newline="") as file:

        reader = csv.DictReader(file)

        for row in reader:

            measurements.append({
                "Target_Vout": float(row["Target_Vout"]),
                "Input_Vin": float(row["Input_Vin"]),
                "Load_Current": float(row["Load_Current"]),
                "Measured_Vout": float(row["Measured_Vout"])
            })

    if not measurements:
        raise ValueError("No measurement data found in CSV file.")

    # Calculate output voltage error and accuracy
    for row in measurements:

        row["Error_mV"] = (
            row["Measured_Vout"] - row["Target_Vout"]
        ) * 1000

        row["Accuracy_pct"] = (
            (row["Measured_Vout"] - row["Target_Vout"])
            / row["Target_Vout"]
        ) * 100

    # Sort measurements
    measurements.sort(
        key=lambda x: (
            x["Input_Vin"],
            x["Target_Vout"],
            x["Load_Current"]
        )
    )

    # Group measurements by test condition
    grouped_data = defaultdict(list)

    for row in measurements:

        grouped_data[
            (
                row["Input_Vin"],
                row["Target_Vout"],
                row["Load_Current"]
            )
        ].append(row)

    summary = []

    for (vin, target, load), data in grouped_data.items():

        summary.append({
            "Condition": (
                f"Vin {vin:g} V -> "
                f"Vout {target:g} V @ {load:g} A"
            ),
            "Input_Vin": vin,
            "Target_Vout": target,
            "Load_Current": load,
            "Measured_Vout": statistics.mean(
                r["Measured_Vout"] for r in data
            ),
            "Error_mV": statistics.mean(
                r["Error_mV"] for r in data
            ),
            "Accuracy_pct": statistics.mean(
                r["Accuracy_pct"] for r in data
            )
        })

    # Create Excel workbook
    wb = Workbook()

    HEADER_FONT = Font(
        bold=True,
        color="FFFFFF"
    )

    HEADER_FILL = PatternFill(
        start_color="305496",
        end_color="305496",
        fill_type="solid"
    )

    # Raw Data sheet
    ws_raw = wb.active
    ws_raw.title = "Raw Data"

    ws_raw.append([
        "Target Vout (V)",
        "Input Vin (V)",
        "Load Current (A)",
        "Measured Vout (V)",
        "Error (mV)",
        "Accuracy (%)"
    ])

    for cell in ws_raw[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL

    for row in measurements:

        ws_raw.append([
            row["Target_Vout"],
            row["Input_Vin"],
            row["Load_Current"],
            row["Measured_Vout"],
            row["Error_mV"],
            row["Accuracy_pct"]
        ])

    # Summary sheet
    ws_summary = wb.create_sheet("Summary")

    ws_summary.append([
        "Condition",
        "Input Vin (V)",
        "Target Vout (V)",
        "Load Current (A)",
        "Measured Vout (V)",
        "Error (mV)",
        "Accuracy (%)"
    ])

    for cell in ws_summary[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL

    for r in summary:

        ws_summary.append([
            r["Condition"],
            r["Input_Vin"],
            r["Target_Vout"],
            r["Load_Current"],
            r["Measured_Vout"],
            r["Error_mV"],
            r["Accuracy_pct"]
        ])

    n = len(summary)

    # Create Excel chart
    chart = BarChart()
    chart.type = "col"
    chart.title = "Output Voltage Accuracy at Max Load (PWM mode)"
    chart.style = 13
    chart.x_axis.title = "Test condition"
    chart.y_axis.title = "Accuracy (%)"
    chart.height = 10
    chart.width = 18
    chart.legend = None
    chart.x_axis.delete = False
    chart.y_axis.delete = False

    chart.add_data(
        Reference(
            ws_summary,
            min_col=7,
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

    ws_summary.add_chart(chart, "J2")

    # Format Excel sheets
    for ws in [ws_raw, ws_summary]:

        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions

        for column in ws.columns:

            max_length = max(
                len(str(cell.value))
                if cell.value is not None else 0
                for cell in column
            )

            ws.column_dimensions[
                column[0].column_letter
            ].width = min(max_length, 28) + 3

        for row in ws.iter_rows(min_row=2):

            for cell in row:
                cell.alignment = Alignment(
                    horizontal="center"
                )

    wb.save(OUTPUT_FILE)

    # Generate plot
    fig, ax = plt.subplots(figsize=(10, 6))

    labels = [r["Condition"] for r in summary]
    values = [r["Accuracy_pct"] for r in summary]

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
            f"{value:.3f} %",
            ha="center",
            va="bottom" if value >= 0 else "top"
        )

    ax.axhline(0, color="black", linewidth=0.8)

    ax.set_title(
        "Output Voltage Accuracy at Max Load (PWM mode)"
    )

    ax.set_xlabel("Test condition")
    ax.set_ylabel("Accuracy (%)")

    ax.grid(
        True,
        axis="y",
        linestyle="--",
        alpha=0.6
    )

    plt.setp(
        ax.get_xticklabels(),
        rotation=30,
        ha="right"
    )

    plt.tight_layout()
    plt.savefig(PLOT_FILE, dpi=300)
    plt.close(fig)

    logger.info("========== MAX LOAD CURRENT RESULTS ==========")

    for r in summary:

        logger.info(
            f"Vin: {r['Input_Vin']:.3f} V | "
            f"Target Vout: {r['Target_Vout']:.3f} V | "
            f"Load: {r['Load_Current']:.3f} A | "
            f"Measured Vout: {r['Measured_Vout']:.4f} V | "
            f"Error: {r['Error_mV']:.2f} mV | "
            f"Accuracy: {r['Accuracy_pct']:.3f} %"
        )

    logger.info(f"Excel file saved: {OUTPUT_FILE}")
    logger.info(f"Plot saved: {PLOT_FILE}")