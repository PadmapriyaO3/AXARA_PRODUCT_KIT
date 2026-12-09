import os
from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill


def post_process(context, logger):

    measurement_data = context.get("measurement_data")

    if not measurement_data:
        raise ValueError("No measurement data found in context.")

    results_dir = Path(
        os.environ.get(
            "AXARA_RESULTS_DIR",
            r"C:\Axa\Results"
        )
    )

    plots_dir = results_dir / "plots"
    plots_dir.mkdir(parents=True, exist_ok=True)

    OUTPUT_FILE = results_dir / "SWx_ripple_results.xlsx"
    RIPPLE_PLOT_FILE = plots_dir / "SWx_output_ripple.png"

    # Prepare summary data
    summary = []

    for row in measurement_data:

        summary.append({
            "Target_Vout": float(row["Target_Vout"]),
            "Input_Vin": float(row["Input_Vin"]),
            "Measured_Vout": float(
                row["Measured output Voltage"]
            ),
            "Ripple_mVpp": float(
                row["Measured output ripple"]
            )
        })

    # Create Excel workbook
    wb = Workbook()

    # Remove default worksheet
    wb.remove(wb["Sheet"])

    # --------------------------------------------------
    # RAW DATA SHEET
    # --------------------------------------------------

    ws_raw = wb.create_sheet("Raw Data")

    raw_headers = [
        "Target_Vout",
        "Input_Vin",
        "Measured output Voltage",
        "Measured output ripple"
    ]

    ws_raw.append(raw_headers)

    for row in measurement_data:

        ws_raw.append([
            row["Target_Vout"],
            row["Input_Vin"],
            row["Measured output Voltage"],
            row["Measured output ripple"]
        ])

    # --------------------------------------------------
    # SUMMARY SHEET
    # --------------------------------------------------

    ws_summary = wb.create_sheet("Summary")

    summary_headers = [
        "Target Vout (V)",
        "Input Vin (V)",
        "Measured Vout (V)",
        "Output Ripple (mVpp)"
    ]

    ws_summary.append(summary_headers)

    for row in summary:

        ws_summary.append([
            row["Target_Vout"],
            row["Input_Vin"],
            row["Measured_Vout"],
            row["Ripple_mVpp"]
        ])

    # --------------------------------------------------
    # FORMAT EXCEL HEADERS
    # --------------------------------------------------

    header_fill = PatternFill(
        start_color="305496",
        end_color="305496",
        fill_type="solid"
    )

    for worksheet in [ws_raw, ws_summary]:

        for cell in worksheet[1]:
            cell.font = Font(
                bold=True,
                color="FFFFFF"
            )
            cell.fill = header_fill

        # Adjust column widths
        for column_cells in worksheet.columns:

            max_length = max(
                len(str(cell.value))
                if cell.value is not None else 0
                for cell in column_cells
            )

            worksheet.column_dimensions[
                column_cells[0].column_letter
            ].width = max_length + 3

    # Save Excel workbook
    wb.save(OUTPUT_FILE)

    # --------------------------------------------------
    # CREATE RIPPLE PLOT
    # --------------------------------------------------

    ripple_values_list = [
        row["Ripple_mVpp"] for row in summary
    ]

    target_vout = [
        row["Target_Vout"] for row in summary
    ]

    measured_vout = [
        row["Measured_Vout"] for row in summary
    ]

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

    plt.savefig(
        RIPPLE_PLOT_FILE,
        dpi=300
    )

    plt.close()

    # --------------------------------------------------
    # LOG RESULTS
    # --------------------------------------------------

    logger.info(
        "========== SWx VOLTAGE & RIPPLE RESULTS =========="
    )

    for row in summary:

        logger.info(
            "Target Vout: %.3f V | "
            "Measured Vout: %.6f V | "
            "Ripple: %.3f mVpp",
            row["Target_Vout"],
            row["Measured_Vout"],
            row["Ripple_mVpp"]
        )

    logger.info("Raw measurement data added to Excel.")
    logger.info("Excel file saved: %s", OUTPUT_FILE)
    logger.info("Ripple plot saved: %s", RIPPLE_PLOT_FILE)