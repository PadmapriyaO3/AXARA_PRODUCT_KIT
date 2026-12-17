import csv
import os

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

INPUT_FILE = "results/thermal_shutdown_test_raw.csv"
OUTPUT_FILE = "results/thermal_shutdown_test_results.xlsx"

os.makedirs("results", exist_ok=True)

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

# sorted by temperature
measurements.sort(key=lambda x: x["Temp"])

wb = Workbook()

HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill(start_color="305496", end_color="305496", fill_type="solid")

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

# FORMAT EXCEL SHEET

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

print("\n========== THERMAL SHUTDOWN TEST RESULTS ==========\n")

for r in measurements:

    print(
        f"Temp: {r['Temp']:.1f} C | "
        f"Expected TEMP_IC: {r['Expected_V']:.4f} V | "
        f"Measured TEMP_IC: {r['AMUX_TEMP_IC']:.4f} V | "
        f"TSENSE accuracy: {r['TSENSE_ACC']:.3f} % | "
        f"STATE: 0x{r['State']:02X} | "
        f"TSD flag: {r['TSD_FAIL_flag']}"
    )

print("\nExcel file saved:", OUTPUT_FILE)
