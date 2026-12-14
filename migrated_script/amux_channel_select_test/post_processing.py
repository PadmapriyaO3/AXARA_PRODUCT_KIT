import csv
import os
import statistics
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.chart import LineChart, Reference


def post_processing(context, logger):


    results_dir = os.environ.get("AXARA_RESULTS_DIR", r"C:\Axa\Results")
    measurement_data = context.get("measurement_data")

    INPUT_FILE = os.path.join(
        results_dir,
        "amux_channel_select_test_raw.csv"
    )

    OUTPUT_FILE = os.path.join(
        results_dir,
        "amux_channel_select_test_results.xlsx"
    )

    PLOT_DIR = os.path.join(results_dir, "plots")

    PLOT_FILE = os.path.join(
        PLOT_DIR,
        "amux_channel_select_test.png"
    )

    PALETTE = [
        "4472C4",
        "ED7D31",
        "70AD47",
        "FFC000",
        "7030A0",
        "C00000"
    ]

    os.makedirs(results_dir, exist_ok=True)
    os.makedirs(PLOT_DIR, exist_ok=True)

    # Save raw measurements
    fieldnames = [
        "Temp",
        "amux_out_high_imp",
        "amux_out_temp_ic"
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
                "Temp": float(row["Temp"]),
                "High_Imp": float(row["amux_out_high_imp"]),
                "TEMP_IC": float(row["amux_out_temp_ic"])
            })

    if not measurements:
        logger.error("No measurement data found in CSV file.")

    # One group per temperature, sorted by temperature
    measurements.sort(key=lambda x: x["Temp"])

    grouped_data = defaultdict(list)

    for row in measurements:
        grouped_data[row["Temp"]].append(row)

    summary = []

    for temp, data in grouped_data.items():

        summary.append({
            "Temp": temp,
            "High_Imp": statistics.mean(
                r["High_Imp"] for r in data
            ),
            "TEMP_IC": statistics.mean(
                r["TEMP_IC"] for r in data
            )
        })

    # TEMP_IC sensitivity (mV/degC) from a least-squares line fit
    slope_mv_per_c = None

    if len(summary) >= 2:

        temps = [r["Temp"] for r in summary]
        volts = [r["TEMP_IC"] for r in summary]

        t_mean = statistics.mean(temps)
        v_mean = statistics.mean(volts)

        denom = sum((t - t_mean) ** 2 for t in temps)

        if denom > 0:
            slope_mv_per_c = (
                sum(
                    (t - t_mean) * (v - v_mean)
                    for t, v in zip(temps, volts)
                ) / denom * 1000
            )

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
        "Temperature (°C)",
        "AMUX High Imp (V)",
        "AMUX TEMP_IC (V)"
    ])

    for cell in ws_raw[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL

    for row in measurements:

        ws_raw.append([
            row["Temp"],
            row["High_Imp"],
            row["TEMP_IC"]
        ])

    # Summary sheet
    ws_summary = wb.create_sheet("Summary")

    ws_summary.append([
        "Temperature (°C)",
        "AMUX High Imp (V)",
        "AMUX TEMP_IC (V)"
    ])

    for cell in ws_summary[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL

    for r in summary:

        ws_summary.append([
            r["Temp"],
            r["High_Imp"],
            r["TEMP_IC"]
        ])

    n = len(summary)

    # Excel chart: AMUX output voltage vs temperature
    chart = LineChart()
    chart.title = "AMUX Output Voltage vs Temperature"
    chart.style = 13
    chart.x_axis.title = "Temperature (°C)"
    chart.y_axis.title = "AMUX output voltage (V)"
    chart.height = 10
    chart.width = 18
    chart.x_axis.delete = False
    chart.y_axis.delete = False

    chart.add_data(
        Reference(
            ws_summary,
            min_col=2,
            max_col=3,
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

    # One colour per AMUX mode
    for index, series in enumerate(chart.series):

        color = PALETTE[index % len(PALETTE)]

        series.marker.symbol = "circle"
        series.marker.size = 7
        series.marker.graphicalProperties.solidFill = color
        series.marker.graphicalProperties.line.solidFill = color
        series.graphicalProperties.line.solidFill = color

    ws_summary.add_chart(chart, "F2")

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

    # Plot: AMUX output voltage vs temperature
    fig, ax = plt.subplots(figsize=(9, 6))

    temps = [r["Temp"] for r in summary]

    series_to_plot = [
        ("High Imp", "High_Imp"),
        ("TEMP_IC", "TEMP_IC")
    ]

    for index, (label, key) in enumerate(series_to_plot):

        values = [r[key] for r in summary]

        ax.plot(
            temps,
            values,
            marker="o",
            color="#" + PALETTE[index % len(PALETTE)],
            label=label
        )

        for t, v in zip(temps, values):
            ax.annotate(
                f"{v:.3f} V",
                (t, v),
                textcoords="offset points",
                xytext=(0, 8),
                ha="center"
            )

    ax.set_title("AMUX Output Voltage vs Temperature")
    ax.set_xlabel("Temperature (°C)")
    ax.set_ylabel("AMUX output voltage (V)")
    ax.set_xticks(temps)
    ax.grid(True, linestyle="--", alpha=0.6)
    ax.legend()

    plt.tight_layout()
    plt.savefig(PLOT_FILE, dpi=300)
    plt.close(fig)

    logger.info("========== AMUX CHANNEL SELECT TEST RESULTS ==========")

    for r in summary:

        logger.info(
            f"Temp: {r['Temp']:.1f} C | "
            f"High Imp: {r['High_Imp']:.4f} V | "
            f"TEMP_IC: {r['TEMP_IC']:.4f} V"
        )

    if slope_mv_per_c is not None:
        logger.info(
            f"TEMP_IC slope (linear fit): {slope_mv_per_c:.3f} mV/C"
        )

    logger.info(f"Excel file saved: {OUTPUT_FILE}")
    logger.info(f"Plot saved: {PLOT_FILE}")

    logger.info("AMUX channel select post-processing completed.")