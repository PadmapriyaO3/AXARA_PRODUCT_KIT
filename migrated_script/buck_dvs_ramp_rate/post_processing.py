import csv
import os
import statistics
from collections import defaultdict
from itertools import groupby

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.chart import ScatterChart, Reference, Series


def post_processing(context, logger):

    measurement_data = context.get("measurement_data")

    results_dir = context.get("results_dir")

    INPUT_FILE = os.path.join(
        results_dir,
        "buck_dvs_ramp_rate_raw.csv"
    )

    OUTPUT_FILE = os.path.join(
        results_dir,
        "buck_dvs_ramp_rate_results.xlsx"
    )

    PLOT_DIR = os.path.join(results_dir, "plots")

    PLOT_FILE = os.path.join(
        PLOT_DIR,
        "buck_dvs_ramp_rate.png"
    )

    # Programmed SW_RAMP settings, in the order they are run
    # in the test script.
    RAMP_ORDER = [7.8, 15.6, 3.9, 1.95]

    PALETTE = [
        "4472C4",
        "ED7D31",
        "70AD47",
        "FFC000",
        "7030A0",
        "C00000"
    ]

    os.makedirs(PLOT_DIR, exist_ok=True)

    # Create raw CSV
    with open(INPUT_FILE, "w", newline="") as file:

        fieldnames = [
            "Target_Vout",
            "Input_Vin",
            "Ramp_Setting",
            "Measured_Vout",
            "Ramp rate"
        ]

        writer = csv.DictWriter(file, fieldnames=fieldnames)

        writer.writeheader()
        writer.writerows(measurement_data)

    logger.info("Raw measurements saved successfully.")

    # Read raw CSV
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
        logger.error("No measurement data found in CSV file.")

    if not has_setting:
        logger.info(
            "WARNING: no 'Ramp_Setting' column in CSV - "
            "programmed ramp rate inferred from row order "
            f"{RAMP_ORDER}. This is wrong if any point was skipped "
            "(scope did not trigger)."
        )

    # Calculate errors against target and programmed setting
    for row in measurements:

        row["Vout_Error_mV"] = (
            row["Measured_Vout"] - row["Target_Vout"]
        ) * 1000

        row["Ramp_Error_pct"] = (
            (row["Ramp_Rate"] - row["Ramp_Setting"])
            / row["Ramp_Setting"]
        ) * 100

    # One group per test condition
    measurements.sort(
        key=lambda x: (
            x["Input_Vin"],
            x["Target_Vout"],
            x["Ramp_Setting"]
        )
    )

    grouped_data = defaultdict(list)

    for row in measurements:

        grouped_data[
            (
                row["Input_Vin"],
                row["Target_Vout"],
                row["Ramp_Setting"]
            )
        ].append(row)

    summary = []

    for (vin, target, setting), data in grouped_data.items():

        summary.append({
            "Condition": f"Vin {vin:g} V -> Vout {target:g} V",
            "Input_Vin": vin,
            "Target_Vout": target,
            "Ramp_Setting": setting,
            "Measured_Vout": statistics.mean(
                r["Measured_Vout"] for r in data
            ),
            "Vout_Error_mV": statistics.mean(
                r["Vout_Error_mV"] for r in data
            ),
            "Ramp_Rate": statistics.mean(
                r["Ramp_Rate"] for r in data
            ),
            "Ramp_Error_pct": statistics.mean(
                r["Ramp_Error_pct"] for r in data
            )
        })

    # Create Excel workbook
    wb = Workbook()

    HEADER_FONT = Font(bold=True, color="FFFFFF")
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
        "Condition",
        "Input Vin (V)",
        "Target Vout (V)",
        "Programmed Ramp (mV/us)",
        "Measured Vout (V)",
        "Vout Error (mV)",
        "Actual Ramp Rate (mV/us)",
        "Ramp Error (%)"
    ])

    for cell in ws_summary[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL

    # Rows of each (Vin, Vout) condition are contiguous.
    # Create one chart series per condition.
    blocks = []

    for (vin, target), rows in groupby(
        summary,
        key=lambda r: (r["Input_Vin"], r["Target_Vout"])
    ):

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

        blocks.append((
            rows[0]["Condition"],
            first_row,
            ws_summary.max_row
        ))

    # Create Excel charts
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
                Reference(
                    ws_summary,
                    min_col=y_col,
                    min_row=first_row,
                    max_row=last_row
                ),
                Reference(
                    ws_summary,
                    min_col=4,
                    min_row=first_row,
                    max_row=last_row
                ),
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

    add_chart(
        "Actual vs Programmed DVS Ramp Rate",
        7,
        "Actual ramp rate (mV/us)",
        "K2"
    )

    add_chart(
        "DVS Ramp Rate Error",
        8,
        "Ramp error (%)",
        "K24"
    )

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

    logger.info(f"Excel file saved: {OUTPUT_FILE}")

    # Plot: actual ramp rate and ramp error vs programmed ramp rate
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6))

    all_settings = sorted({
        r["Ramp_Setting"] for r in summary
    })

    ax1.plot(
        all_settings,
        all_settings,
        "k--",
        linewidth=1,
        label="Ideal"
    )

    for index, (label, first_row, last_row) in enumerate(blocks):

        rows = [
            r for r in summary
            if r["Condition"] == label
        ]

        rows.sort(key=lambda r: r["Ramp_Setting"])

        color = "#" + PALETTE[index % len(PALETTE)]

        ax1.plot(
            [r["Ramp_Setting"] for r in rows],
            [r["Ramp_Rate"] for r in rows],
            marker="o",
            color=color,
            label=label
        )

        ax2.plot(
            [r["Ramp_Setting"] for r in rows],
            [r["Ramp_Error_pct"] for r in rows],
            marker="o",
            color=color,
            label=label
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
    plt.close(fig)

    logger.info(f"Plot saved: {PLOT_FILE}")

    # Log results
    logger.info("========== BUCK DVS RAMP RATE RESULTS ==========")

    for r in summary:

        logger.info(
            f"Vin: {r['Input_Vin']:.3f} V | "
            f"Target Vout: {r['Target_Vout']:.3f} V | "
            f"Programmed: {r['Ramp_Setting']:g} mV/us | "
            f"Actual: {r['Ramp_Rate']:.3f} mV/us "
            f"({r['Ramp_Error_pct']:+.1f} %) | "
            f"Final Vout: {r['Measured_Vout']:.4f} V "
            f"({r['Vout_Error_mV']:+.1f} mV)"
        )

    logger.info("Buck DVS ramp-rate post-processing completed.")
