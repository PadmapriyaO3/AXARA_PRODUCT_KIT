import csv
import os

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment


def post_processing(context, logger):

    results_dir = os.environ.get(
        "AXARA_RESULTS_DIR",
        r"C:\Axa\Results"
    )

    measurements = context.get("measurement_data")

    INPUT_FILE = os.path.join(
        results_dir,
        "ILPOFF_raw.csv"
    )

    OUTPUT_FILE = os.path.join(
        results_dir,
        "ILPOFF_results.xlsx"
    )

    os.makedirs(results_dir, exist_ok=True)

    # Save raw measurements
    fieldnames = [
        "Input_Vin",
        "Target_Vout",
        "ILPOFF_mA"
    ]

    with open(INPUT_FILE, "w", newline="") as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames
        )

        writer.writeheader()
        writer.writerows(measurements)

    logger.info("Raw measurements saved successfully.")

    # Read raw measurements
    measurements = []

    with open(INPUT_FILE, "r", newline="") as file:

        reader = csv.DictReader(file)

        for row in reader:

            measurements.append({
                "Input_Vin": float(row["Input_Vin"]),
                "Target_Vout": float(row["Target_Vout"]),
                "ILPOFF_mA": float(row["ILPOFF_mA"])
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

    ws = wb.active
    ws.title = "Results"

    ws.append([
        "Input Vin (V)",
        "Target Vout (V)",
        "ILPOFF (mA)"
    ])

    for cell in ws[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL

    for row in measurements:

        ws.append([
            row["Input_Vin"],
            row["Target_Vout"],
            row["ILPOFF_mA"]
        ])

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

    logger.info("\n========== ILPOFF RESULTS ==========")

    for row in measurements:

        logger.info(
            f"Vin: {row['Input_Vin']:.3f} V | "
            f"Target Vout: {row['Target_Vout']:.3f} V | "
            f"ILPOFF: {row['ILPOFF_mA']:.4f} mA"
        )

    logger.info(f"Excel file saved: {OUTPUT_FILE}")
    logger.info("Post-processing completed.")