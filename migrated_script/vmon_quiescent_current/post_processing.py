import csv
import os

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.chart import BarChart, Reference


def post_processing(context, logger):

    results_dir = os.environ.get("AXARA_RESULTS_DIR", r"C:\Axa\Results")
    measurements_data = context.get("measurement_data")

    IQON_TYP_UA = context.get("IQON_TYP_UA")
    IQON_MAX_UA = context.get("IQON_MAX_UA")

    INPUT_FILE = os.path.join(
        results_dir,
        "vmon_quiescent_current_raw.csv"
    )
    OUTPUT_FILE = os.path.join(
        results_dir,
        "vmon_quiescent_current_results.xlsx"
    )
    PLOT_DIR = os.path.join(results_dir, "plots")
    PLOT_FILE = os.path.join(
        PLOT_DIR,
        "vmon_quiescent_current.png"
    )

    os.makedirs(PLOT_DIR, exist_ok=True)

    # Save raw measurements
    fieldnames = [
        "Input_Vin",
        "Target_Vout",
        "VMON_ON_Current_uA",
        "VMON_OFF_Current_uA",
        "IQON_uA",
    ]

    with open(INPUT_FILE, "w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(measurements_data)

    logger.info("Raw measurements saved successfully.")

    # Read raw measurements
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
                "IQON": float(row["IQON_uA"]),
                "IQON_Typ": IQON_TYP_UA,
                "IQON_Max": IQON_MAX_UA
            })

    if not measurements:
        raise ValueError("No measurement data found in CSV file.")

    wb = Workbook()

    HEADER_FONT = Font(bold=True, color="FFFFFF")
    HEADER_FILL = PatternFill(
        start_color="305496",
        end_color="305496",
        fill_type="solid"
    )

    # Results sheet
    ws = wb.active
    ws.title = "Results"

    ws.append([
        "Condition",
        "Input Vin (V)",
        "Target Vout (V)",
        "VIN Current, VMON On (uA)",
        "VIN Current, VMON Off (uA)",
        "IQON (uA)",
        "Datasheet Typ (uA)",
        "Datasheet Max (uA)"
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

    # Excel chart: measured IQON against datasheet typ / max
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
        Reference(
            ws,
            min_col=6,
            max_col=8,
            min_row=1,
            max_row=last_row
        ),
        titles_from_data=True
    )

    chart.set_categories(
        Reference(ws, min_col=1, min_row=2, max_row=last_row)
    )

    ws.add_chart(chart, "J2")

    # Format Excel sheet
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

    # Plot: measured IQON against datasheet typ / max
    fig, ax = plt.subplots(figsize=(11, 6))

    labels = [r["Condition"] for r in measurements]
    positions = range(len(measurements))

    bars = ax.bar(
        list(positions),
        [r["IQON"] for r in measurements],
        0.4,
        label="Measured IQON (On - Off)",
        color="#4472C4"
    )

    ax.bar_label(bars, fmt="%.2f", padding=2)

    ax.axhline(
        IQON_TYP_UA,
        color="green",
        linestyle=":",
        linewidth=1.5,
        label=f"Datasheet typ ({IQON_TYP_UA} uA)"
    )

    ax.axhline(
        IQON_MAX_UA,
        color="red",
        linestyle="--",
        linewidth=1.5,
        label=f"Datasheet max ({IQON_MAX_UA} uA)"
    )

    ax.axhline(0, color="black", linewidth=0.8)

    ax.set_xticks(list(positions))
    ax.set_xticklabels(labels)
    ax.set_title("PF5103 VMON Block Quiescent Current (IQON)")
    ax.set_ylabel("Current (uA)")
    ax.grid(True, axis="y", linestyle="--", alpha=0.6)
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0))

    plt.tight_layout()

    plt.savefig(PLOT_FILE, dpi=300)
    plt.close(fig)

    logger.info(
        "========== VMON QUIESCENT CURRENT (IQON) RESULTS =========="
    )

    for row in measurements:

        logger.info(
            f"Vin: {row['Input_Vin']:.3f} V | "
            f"SW1 Vout: {row['Target_Vout']:.3f} V | "
            f"I(VMON on): {row['VMON_ON_Current']:.3f} uA | "
            f"I(VMON off): {row['VMON_OFF_Current']:.3f} uA | "
            f"IQON: {row['IQON']:.3f} uA"
        )

    logger.info(
        f"Datasheet IQON: typ {IQON_TYP_UA} uA, "
        f"max {IQON_MAX_UA} uA (no min)."
    )

    logger.info(f"Excel file saved: {OUTPUT_FILE}")
    logger.info(f"Plot saved: {PLOT_FILE}")
    logger.info("Post-processing completed.")