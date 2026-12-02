
import os
import csv
from pathlib import Path
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.chart import ScatterChart, Series, Reference
from openpyxl.chart.marker import Marker
from openpyxl.chart.shapes import GraphicalProperties


PALETTE = [
    "4472C4",
    "ED7D31",
    "70AD47",
    "FFC000",
    "7030A0",
    "C00000"
]


def post_process(context, logger):

    # Output directory
    results_dir = Path(
        os.environ.get("AXARA_RESULTS_DIR", r"C:\Axa\Results")
    )

    plots_dir = results_dir / "plots"

    results_dir.mkdir(parents=True, exist_ok=True)
    plots_dir.mkdir(parents=True, exist_ok=True)

    input_file = results_dir / "load_regulation_buck_raw.csv"
    output_file = results_dir / "load_regulation_buck_results.xlsx"
    plot_file = plots_dir / "load_regulation_buck.png"

    # Get measurement data from sequence context
    measurements = context.get("measurement_data")

    if not measurements:
        logger.error("No measurement data found in sequence context.")

    # Convert measurement values to float
    measurements = [
        {
            "Target_Vout": float(row["Target_Vout"]),
            "Input_Vin": float(row["Input_Vin"]),
            "Load_Current": float(row["Load_Current"]),
            "Measured_Vout": float(row["Measured_Vout"])
        }
        for row in measurements
    ]

    # Save raw measurement CSV
    fieldnames = [
        "Target_Vout",
        "Input_Vin",
        "Load_Current",
        "Measured_Vout"
    ]

    with open(input_file, "w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(measurements)

    logger.info(f"Raw measurements saved: {input_file}")

    # Group measurements by target output voltage
    grouped_data = defaultdict(list)

    for row in measurements:
        grouped_data[row["Target_Vout"]].append(row)

    for target in grouped_data:
        grouped_data[target].sort(
            key=lambda row: row["Load_Current"]
        )

    # Calculate summary
    summary = []

    for target, data in sorted(grouped_data.items()):

        if len(data) < 2:
            logger.error(
                f"Need at least two load points for target {target} V."
            )

        i_min = data[0]["Load_Current"]
        i_max = data[-1]["Load_Current"]

        vout_nl = data[0]["Measured_Vout"]
        vout_fl = data[-1]["Measured_Vout"]

        delta_i = i_max - i_min
        delta_vout = vout_nl - vout_fl

        # Load regulation in % of the no-load output voltage
        load_regulation_pct = (delta_vout / vout_nl) * 100

        # Output-voltage droop per load current (V/A is numerically the same as mV/mA)
        delta_v_per_delta_i = delta_vout / delta_i

        # Worst deviation from the no-load voltage over every load point
        max_dev_mv = max(
            abs(row["Measured_Vout"] - vout_nl) for row in data
        ) * 1000

        delta_vout_mv = delta_vout * 1000

        summary.append({
            "Target_Vout": target,
            "Load_Min": i_min,
            "Load_Max": i_max,
            "Vout_NL": vout_nl,
            "Vout_FL": vout_fl,
            "Delta_Vout_mV": delta_vout_mv,
            "Load_Regulation_%": load_regulation_pct
        })


    # Create Excel workbook
    wb = Workbook()

    # Raw Data sheet
    ws_raw = wb.active
    ws_raw.title = "Raw Data"

    headers = [
        "Target Vout (V)",
        "Input Vin (V)",
        "Load Current (A)",
        "Measured Vout (V)",
        "Vout - Vout_NL (mV)"
    ]

    ws_raw.append(headers)

    for cell in ws_raw[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(
            start_color="305496",
            end_color="305496",
            fill_type="solid"
        )

    # Keep each target voltage's measurements in one continuous row block
    row_ranges = {}
    excel_row = 2

    for target, data in sorted(grouped_data.items()):

        first_row = excel_row
        vnl = data[0]["Measured_Vout"]

        for row in data:
            ws_raw.append([
                row["Target_Vout"],
                row["Input_Vin"],
                row["Load_Current"],
                row["Measured_Vout"],
                (row["Measured_Vout"] - vnl) * 1000
            ])

            excel_row += 1

        row_ranges[target] = (first_row, excel_row - 1)

    # Summary sheet
    ws_summary = wb.create_sheet("Summary")

    summary_headers = [
        "Target Vout (V)",
        "Load Min (A)",
        "Load Max (A)",
        "Vout No Load (V)",
        "Vout Full Load (V)",
        "Delta Vout (mV)",
        "Load Regulation (%)"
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
            row["Load_Min"],
            row["Load_Max"],
            row["Vout_NL"],
            row["Vout_FL"],
            row["Delta_Vout_mV"],
            row["Load_Regulation_%"]
        ])

    # Create Excel charts
    chart_specs = [
        ("buck Load Regulation", "Measured Output Voltage (V)", 4, "L2"),
        ("buck Output Deviation from No Load", "Vout - Vout_NL (mV)", 5, "L24"),
    ]

    for chart_title, y_title, y_col, anchor in chart_specs:

        chart = ScatterChart()

        chart.title = chart_title
        chart.style = 13
        chart.x_axis.title = "Load Current (A)"
        chart.y_axis.title = y_title
        chart.height = 10
        chart.width = 18

        for index, target in enumerate(sorted(grouped_data)):

            first_row, last_row = row_ranges[target]

            x_values = Reference(
                ws_raw,
                min_col=3,
                min_row=first_row,
                max_row=last_row
            )

            y_values = Reference(
                ws_raw,
                min_col=y_col,
                min_row=first_row,
                max_row=last_row
            )

            series = Series(
                y_values,
                x_values,
                title=f"Target Vout = {target} V"
            )

            color = PALETTE[index % len(PALETTE)]

            series.graphicalProperties.line.solidFill = color
            series.graphicalProperties.line.width = 25000

            series.marker = Marker(symbol="circle", size=6)
            series.marker.graphicalProperties = GraphicalProperties(
                solidFill=color
            )
            series.marker.graphicalProperties.line.solidFill = color

            chart.series.append(series)

        ws_summary.add_chart(chart, anchor)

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
            ].width = max_length + 3

        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(horizontal="center")

    wb.save(output_file)

    logger.info(f"Excel results saved: {output_file}")

    # Generate plots
    fig, (ax_v, ax_d) = plt.subplots(1, 2, figsize=(14, 6))

    for index, (target, data) in enumerate(
        sorted(grouped_data.items())
    ):

        load = [
            row["Load_Current"]
            for row in data
        ]

        vout = [
            row["Measured_Vout"]
            for row in data
        ]

        dev_mv = [(v - vout[0]) * 1000 for v in vout]

        color = "#" + PALETTE[index % len(PALETTE)]

        ax_v.plot(
            load,
            vout,
            marker="o",
            linewidth=2,
            color=color,
            label=f"Target Vout = {target} V"
        )

        ax_d.plot(
            load,
            dev_mv,
            marker="o",
            linewidth=2,
            color=color,
            label=f"Target Vout = {target} V"
        )

    ax_v.set_title("Buck Load Regulation")
    ax_v.set_xlabel("Load Current (A)")
    ax_v.set_ylabel("Measured Output Voltage (V)")

    ax_d.set_title("Output Deviation from No Load")
    ax_d.set_xlabel("Load Current (A)")
    ax_d.set_ylabel("Vout - Vout_NL (mV)")

    for ax in (ax_v, ax_d):
        ax.grid(True, linestyle="--", alpha=0.6)
        ax.legend()

    plt.tight_layout()
    plt.savefig(plot_file, dpi=300)
    plt.close(fig)

    logger.info("\n========== LOAD REGULATION RESULTS ==========\n")

    for row in summary:
        logger.info(
            f"Target Vout: {row['Target_Vout']:.3f} V | "
            f"Delta Vout: {row['Delta_Vout_mV']:.3f} mV | "
            f"Load Regulation: {row['Load_Regulation_%']:.4f} %"
        )

    logger.info(f"Plot saved:{plot_file}")
