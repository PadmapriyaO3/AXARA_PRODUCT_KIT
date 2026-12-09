
import csv
import os
import statistics

from collections import defaultdict
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment


def post_process(context, logger):

    results_dir = Path(
        os.environ.get("AXARA_RESULTS_DIR", r"C:\Axa\Results")
    )

    results_dir.mkdir(parents=True, exist_ok=True)

    INPUT_FILE = results_dir / "ldo_startup_overshoot_raw.csv"
    OUTPUT_FILE = results_dir / "ldo_startup_overshoot_results.xlsx"

    measurement_data = context.get("measurement_data")

    fieldnames = [
        "Target_Vout",
        "Input_Vin",
        "Overshoot_mV",
        "Measured V_out"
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
                "Overshoot_mV": float(row["Overshoot_mV"]),
                "Measured V_out": float(row["Measured V_out"])
            })

    if not measurements:
        raise ValueError("No measurement data found in CSV file.")

    # Overshoot in mV and as % of measured Vout
    for row in measurements:

        row["Measured V_out"] = row["Measured V_out"]
        row["Overshoot_mV"] = row["Overshoot_mV"]

        row["Overshoot_pct"] = (
            row["Overshoot_mV"] /
            (row["Measured V_out"] * 1000)
        ) * 100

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
            "Measured V_out": statistics.mean(
                r["Measured V_out"] for r in data
            ),
            "Overshoot_mV": statistics.mean(
                r["Overshoot_mV"] for r in data
            ),
            "Overshoot_pct": statistics.mean(
                r["Overshoot_pct"] for r in data
            )
        })

    wb = Workbook()

    HEADER_FONT = Font(bold=True, color="FFFFFF")

    HEADER_FILL = PatternFill(
        start_color="305496",
        end_color="305496",
        fill_type="solid"
    )

    # Summary sheet
    ws_summary = wb.active
    ws_summary.title = "Summary"

    ws_summary.append([
        "Condition",
        "Input Vin (V)",
        "Target Vout (V)",
        "Measured Vout (V)",
        "Overshoot (mV)",
        "Overshoot (%)"
    ])

    for cell in ws_summary[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL

    for row in summary:

        ws_summary.append([
            row["Condition"],
            row["Input_Vin"],
            row["Target_Vout"],
            row["Measured V_out"],
            row["Overshoot_mV"],
            row["Overshoot_pct"]
        ])

    # Format Excel sheet
    for ws in [ws_summary]:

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

    logger.info("========== LDO STARTUP OVERSHOOT RESULTS ==========")

    for row in summary:

        logger.info(
            f"Vin: {row['Input_Vin']:.3f} V | "
            f"Target Vout: {row['Target_Vout']:.3f} V | "
            f"Measured Vout: {row['Measured V_out']:.3f} V | "
            f"Overshoot: {row['Overshoot_mV']:.3f} mV "
            f"({row['Overshoot_pct']:.2f} %)"
        )

    logger.info(f"Excel file saved: {OUTPUT_FILE}")
