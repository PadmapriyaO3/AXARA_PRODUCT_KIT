
import csv
import os
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill


def post_process(context, logger):

    results_dir = Path(
        os.environ.get("AXARA_RESULTS_DIR", r"C:\Axa\Results")
    )

    plots_dir = results_dir / "plots"
    plots_dir.mkdir(parents=True, exist_ok=True)

    INPUT_FILE = results_dir / "SWx_ripple_raw.csv"
    OUTPUT_FILE = results_dir / "SWx_ripple_results.xlsx"
    RIPPLE_PLOT_FILE = plots_dir / "SWx_output_ripple.png"

    measurement_data = context.get("measurement_data")

    fieldnames = [
        "Target_Vout",
        "Input_Vin",
        "Measured output Voltage",
        "Measured output ripple"
    ]

    with open(INPUT_FILE, "w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(measurement_data)

    measurements = []

    with open(INPUT_FILE, "r", newline="") as file:
        reader = csv.DictReader(file)

        required_columns = [
            "Target_Vout",
            "Input_Vin",
            "Measured output Voltage",
            "Measured output ripple"
        ]

        if not reader.fieldnames or not all(
            column in reader.fieldnames for column in required_columns
        ):
            raise ValueError(
                "Invalid raw CSV columns.\n"
                f"Expected: {required_columns}\n"
                f"Found: {reader.fieldnames}"
            )

        for row in reader:
            measurements.append({
                "Target_Vout": float(row["Target_Vout"]),
                "Input_Vin": float(row["Input_Vin"]),
                "Measured_Vout": float(row["Measured output Voltage"]),
                "Ripple_mVpp": float(row["Measured output ripple"])
            })

    if not measurements:
        raise ValueError("No measurement data found in CSV file.")

    summary = []

    for row in measurements:

        target = row["Target_Vout"]
        measured = row["Measured_Vout"]
        ripple = row["Ripple_mVpp"]

        summary.append({
            "Target_Vout": target,
            "Input_Vin": row["Input_Vin"],
            "Measured_Vout": measured,
            "Ripple_mVpp": ripple
        })

    wb = Workbook()

    wb.remove(wb["Sheet"])

    # SUMMARY SHEET
    ws_summary = wb.create_sheet("Summary")

    summary_headers = [
        "Target Vout (V)",
        "Input Vin (V)",
        "Measured Vout (V)",
        "Output Ripple (mVpp)"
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
            row["Input_Vin"],
            row["Measured_Vout"],
            row["Ripple_mVpp"]
        ])

    # Save Excel workbook
    wb.save(OUTPUT_FILE)

    # CREATE RIPPLE PLOT
    ripple_values_list = [row["Ripple_mVpp"] for row in summary]
    target_vout = [row["Target_Vout"] for row in summary]
    measured_vout = [row["Measured_Vout"] for row in summary]

    plt.figure(figsize=(9, 6))

    plt.plot(
        target_vout,
        ripple_values_list,
        marker="o",
        linewidth=2,
        markersize=8,
        label="Measured Ripple"
    )

    plt.title("SWx Output Voltage Ripple")
    plt.xlabel("Target Output Voltage (V)")
    plt.ylabel("Output Ripple (mVpp)")
    plt.grid(True, linestyle="--", alpha=0.6)
    plt.legend()
    plt.tight_layout()
    plt.savefig(RIPPLE_PLOT_FILE, dpi=300)
    plt.close()

    logger.info("========== SWx VOLTAGE & RIPPLE RESULTS ==========")

    for row in summary:
        logger.info(
            f"Target Vout: {row['Target_Vout']:.3f} V | "
            f"Measured Vout: {row['Measured_Vout']:.6f} V | "
            f"Ripple: {row['Ripple_mVpp']:.3f} mVpp"
        )

    logger.info(f"Excel file saved: {OUTPUT_FILE}")
    logger.info(f"Ripple plot saved: {RIPPLE_PLOT_FILE}")
