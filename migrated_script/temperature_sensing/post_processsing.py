import csv
import os

import numpy as np

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.chart import ScatterChart, Reference, Series


def post_processing(context, logger):

    results_dir = os.environ.get("AXARA_RESULTS_DIR", r"C:\Axa\Results")
    measurement_data = context.get("measurement_data")

    # PF5103 datasheet Table 66
    V24_C = 1.375
    TCOF_MV = -3.72
    TEMP_ERR_LIMIT_C = None

    PALETTE = [
        "4472C4",
        "ED7D31",
        "70AD47",
        "FFC000",
        "7030A0",
        "C00000"
    ]

    INPUT_FILE = os.path.join(
        results_dir,
        "temp_sensor_amux_readout_raw.csv"
    )
    OUTPUT_FILE = os.path.join(
        results_dir,
        "temp_sensor_amux_readout_results.xlsx"
    )

    PLOT_DIR = os.path.join(results_dir, "plots")
    PLOT_FILE = os.path.join(
        PLOT_DIR,
        "temp_sensor_amux_readout.png"
    )

    os.makedirs(PLOT_DIR, exist_ok=True)

    # Save raw measurements
    fieldnames = [
        "Temp",
        "expected_V",
        "amux_out_temp_ic",
        "TSENSE_ACC"
    ]

    with open(INPUT_FILE, "w", newline="") as file:

        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(measurement_data)

    logger.info("Raw measurements saved successfully.")

    tcof_v = TCOF_MV / 1000.0

    measurements = []

    with open(INPUT_FILE, "r", newline="") as file:

        reader = csv.DictReader(file)
        has_dut_temp = "DUT_Temp" in (reader.fieldnames or [])

        for row in reader:

            try:
                set_temp = float(row["Temp"])
                v_meas = float(row["amux_out_temp_ic"])

            except (KeyError, ValueError):
                logger.info(
                    f"Skipping row with missing or invalid data: {row}"
                )
                continue

            # Use measured DUT temperature when recorded.
            # Otherwise, use the set temperature.
            if has_dut_temp and row["DUT_Temp"] not in ("", None):
                ref_temp = float(row["DUT_Temp"])
            else:
                ref_temp = set_temp

            expected_v = V24_C + tcof_v * (ref_temp - 24)
            equiv_temp = 24 + (v_meas - V24_C) / tcof_v

            entry = {
                "Set_Temp": set_temp,
                "Ref_Temp": ref_temp,
                "Measured_V": v_meas,
                "Expected_V": expected_v,
                "Error_mV": (v_meas - expected_v) * 1000,
                "Error_pct": (v_meas - expected_v) / expected_v * 100,
                "Equivalent_Temp": equiv_temp,
                "Temp_Error": equiv_temp - ref_temp
            }

            if TEMP_ERR_LIMIT_C is not None:
                entry["Pass"] = (
                    abs(entry["Temp_Error"]) <= TEMP_ERR_LIMIT_C
                )

            measurements.append(entry)

    if not measurements:
        raise ValueError("No measurement data found in CSV file.")

    measurements.sort(key=lambda x: x["Ref_Temp"])

    # Linear fit: V = slope * T + offset
    temps = np.array([r["Ref_Temp"] for r in measurements])
    volts = np.array([r["Measured_V"] for r in measurements])

    fit = None

    if len(measurements) >= 2 and len(np.unique(temps)) >= 2:

        slope, offset = np.polyfit(temps, volts, 1)

        fit = {
            "tcof_mv": slope * 1000,
            "v24": slope * 24 + offset,
            "slope": slope,
            "offset": offset
        }

    worst = max(
        measurements,
        key=lambda r: abs(r["Temp_Error"])
    )

    wb = Workbook()

    HEADER_FONT = Font(bold=True, color="FFFFFF")
    HEADER_FILL = PatternFill(
        start_color="305496",
        end_color="305496",
        fill_type="solid"
    )

    # Results sheet
    ws_results = wb.active
    ws_results.title = "Results"

    headers = [
        "Set Temp (C)",
        "Reference Temp (C)",
        "Measured Voltage (V)",
        "Expected Voltage (V)",
        "Voltage Error (mV)",
        "Voltage Error (%)",
        "Equivalent Temp (C)",
        "Temp Error (C)"
    ]

    if TEMP_ERR_LIMIT_C is not None:
        headers.append("Result")

    ws_results.append(headers)

    for cell in ws_results[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL

    for row in measurements:

        line = [
            row["Set_Temp"],
            row["Ref_Temp"],
            row["Measured_V"],
            row["Expected_V"],
            row["Error_mV"],
            row["Error_pct"],
            row["Equivalent_Temp"],
            row["Temp_Error"]
        ]

        if TEMP_ERR_LIMIT_C is not None:
            line.append("PASS" if row["Pass"] else "FAIL")

        ws_results.append(line)

    last_row = ws_results.max_row

    # Summary sheet
    ws_summary = wb.create_sheet("Summary")

    ws_summary.append([
        "Parameter",
        "Measured (fit)",
        "Datasheet Typ"
    ])

    for cell in ws_summary[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL

    ws_summary.append([
        "Temperature coefficient (mV/C)",
        fit["tcof_mv"] if fit is not None else "n/a",
        TCOF_MV
    ])

    ws_summary.append([
        "Voltage at 24 C (V)",
        fit["v24"] if fit is not None else "n/a",
        V24_C
    ])

    ws_summary.append([
        f"Worst temp error (C), at {worst['Ref_Temp']:g} C",
        worst["Temp_Error"],
        "-"
    ])

    if TEMP_ERR_LIMIT_C is not None:

        ws_summary.append([
            f"Limit +/-{TEMP_ERR_LIMIT_C:g} C",
            "PASS" if all(r["Pass"] for r in measurements) else "FAIL",
            "-"
        ])

    # Excel chart helper
    def add_series(chart, y_col, title, color, marker=True):

        series = Series(
            Reference(
                ws_results,
                min_col=y_col,
                min_row=2,
                max_row=last_row
            ),
            Reference(
                ws_results,
                min_col=2,
                min_row=2,
                max_row=last_row
            ),
            title=title
        )

        series.graphicalProperties.line.solidFill = color

        if marker:
            series.marker.symbol = "circle"
            series.marker.size = 7
            series.marker.graphicalProperties.solidFill = color
            series.marker.graphicalProperties.line.solidFill = color
        else:
            series.marker.symbol = "none"

        chart.series.append(series)

    def new_chart(title, y_title):

        chart = ScatterChart()
        chart.title = title
        chart.style = 13
        chart.x_axis.title = "Reference temperature (C)"
        chart.y_axis.title = y_title
        chart.height = 10
        chart.width = 18
        chart.x_axis.delete = False
        chart.y_axis.delete = False

        return chart

    # Sensor voltage chart
    chart_v = new_chart(
        "AMUX TEMP_IC Voltage vs Temperature",
        "Voltage (V)"
    )

    add_series(chart_v, 3, "Measured", PALETTE[0])
    add_series(
        chart_v,
        4,
        "Datasheet typ",
        PALETTE[1],
        marker=False
    )

    ws_results.add_chart(chart_v, "K2")

    # Equivalent temperature error chart
    chart_e = new_chart(
        "Equivalent Temperature Error",
        "Temp error (C)"
    )

    add_series(chart_e, 8, "Temp error", PALETTE[2])

    ws_results.add_chart(chart_e, "K24")

    # Format Excel sheets
    for ws in [ws_results, ws_summary]:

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

    # Plot: sensor voltage and temperature error vs reference temperature
    fig, (ax1, ax2) = plt.subplots(
        2,
        1,
        figsize=(8, 9),
        sharex=True
    )

    t_line = np.linspace(
        min(temps.min(), -40),
        max(temps.max(), 125),
        100
    )

    ax1.plot(
        t_line,
        V24_C + tcof_v * (t_line - 24),
        "k--",
        linewidth=1,
        label="Datasheet typ"
    )

    ax1.plot(
        temps,
        volts,
        marker="o",
        linestyle="",
        color="#" + PALETTE[0],
        label="Measured"
    )

    if fit is not None:
        ax1.plot(
            t_line,
            fit["slope"] * t_line + fit["offset"],
            "-",
            color="#" + PALETTE[1],
            label=f"Fit ({fit['tcof_mv']:.2f} mV/C)"
        )

    ax1.set_title("AMUX TEMP_IC Voltage vs Temperature")
    ax1.set_ylabel("Voltage (V)")

    ax2.bar(
        temps,
        [r["Temp_Error"] for r in measurements],
        width=4,
        color="#" + PALETTE[2]
    )

    if TEMP_ERR_LIMIT_C is not None:
        ax2.axhline(
            TEMP_ERR_LIMIT_C,
            color="red",
            linestyle="--",
            linewidth=1
        )
        ax2.axhline(
            -TEMP_ERR_LIMIT_C,
            color="red",
            linestyle="--",
            linewidth=1
        )

    ax2.axhline(0, color="black", linewidth=0.8)
    ax2.set_title("Equivalent Temperature Error")
    ax2.set_xlabel("Reference temperature (C)")
    ax2.set_ylabel("Temp error (C)")

    for ax in (ax1, ax2):
        ax.grid(True, linestyle="--", alpha=0.6)

    ax1.legend()

    plt.tight_layout()
    plt.savefig(PLOT_FILE, dpi=300)
    plt.close(fig)

    # Print results through logger
    logger.info("========== AMUX TEMPERATURE SENSOR RESULTS ==========")

    for row in measurements:

        line = (
            f"Ref temp: {row['Ref_Temp']:.1f} C | "
            f"Measured: {row['Measured_V']:.4f} V | "
            f"Expected: {row['Expected_V']:.4f} V "
            f"({row['Error_mV']:+.2f} mV, "
            f"{row['Error_pct']:+.3f} %) | "
            f"Equivalent temp: {row['Equivalent_Temp']:.1f} C "
            f"({row['Temp_Error']:+.2f} C)"
        )

        if "Pass" in row:
            line += " | " + (
                "PASS" if row["Pass"] else "FAIL"
            )

        logger.info(line)

    logger.info(
        f"Temperature error: {worst['Temp_Error']:+.2f} C "
        f"at {worst['Ref_Temp']:.1f} C"
    )

    logger.info(f"Excel file saved: {OUTPUT_FILE}")
    logger.info(f"Plot saved: {PLOT_FILE}")
    logger.info("Post-processing completed.")