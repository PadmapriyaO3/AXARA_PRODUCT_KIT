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
        "thermal_shutdown_test_raw.csv"
    )

    OUTPUT_FILE = os.path.join(
        results_dir,
        "thermal_shutdown_test_results.xlsx"
    )

    os.makedirs(results_dir, exist_ok=True)

    # Save raw measurements
    fieldnames = [
        "Temp",
        "expected_V",
        "amux_out_temp_ic",
        "TSENSE_ACC",
        "state",
        "TSD_FAIL_flag"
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
                "Temp": float(row["Temp"]),
                "Expected_V": float(row["expected_V"]),
                "AMUX_TEMP_IC": float(row["amux_out_temp_ic"]),
                "TSENSE_ACC": float(row["TSENSE_ACC"]),
                "State": int(float(row["state"])),
                "TSD_FAIL_flag": int(float(row["TSD_FAIL_flag"]))
            })

    if not measurements:
        raise ValueError("No measurement data found in CSV file.")

    # Sort by temperature
    measurements.sort(key=lambda x: x["Temp"])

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
        "Temperature (°C)",
        "Expected TEMP_IC (V)",
        "Measured TEMP_IC (V)",
        "TSENSE Accuracy (%)",
        "STATE",
        "TSD Fail Flag"
    ])

    for cell in ws[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL

    for row in measurements:

        ws.append([
            row["Temp"],
            row["Expected_V"],
            row["AMUX_TEMP_IC"],
            row["TSENSE_ACC"],
            f"0x{row['State']:02X}",
            row["TSD_FAIL_flag"]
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

    logger.info("========== THERMAL SHUTDOWN TEST RESULTS ==========")

    for row in measurements:

        logger.info(
            f"Temp: {row['Temp']:.1f} C | "
            f"Expected TEMP_IC: {row['Expected_V']:.4f} V | "
            f"Measured TEMP_IC: {row['AMUX_TEMP_IC']:.4f} V | "
            f"TSENSE accuracy: {row['TSENSE_ACC']:.3f} % | "
            f"STATE: 0x{row['State']:02X} | "
            f"TSD flag: {row['TSD_FAIL_flag']}"
        )

    logger.info(f"Excel file saved: {OUTPUT_FILE}")
    logger.info("Post-processing completed.")