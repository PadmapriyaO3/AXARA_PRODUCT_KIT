
import csv
import os
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.chart import BarChart, Reference


def post_processing(context, logger):

    measurement_data = context.get("measurement_data")

    results_dir = os.environ.get(
        "AXARA_RESULTS_DIR",
        r"C:\Axa\Results"
    )

    plot_dir = os.path.join(results_dir, "plots")
    os.makedirs(plot_dir, exist_ok=True)

    INPUT_FILE = os.path.join(
        results_dir,
        "transient_load_regulation_buck_raw.csv"
    )

    OUTPUT_FILE = os.path.join(
        results_dir,
        "transient_load_regulation_buck_results.xlsx"
    )

    PLOT_FILE = os.path.join(
        plot_dir,
        "transient_load_regulation_buck.png"
    )

    PALETTE = [
        "4472C4",
        "ED7D31",
        "70AD47",
        "FFC000",
        "7030A0",
        "C00000"
    ]

    # --------------------------------------------------
    # GENERATE RAW CSV
    # --------------------------------------------------

    fieldnames = [
        "Target_Vout",
        "Input_Vin",
        "Load_Current",
        "Measured_Vout",
        "Undershoot voltage",
        "Overshoot voltage"
    ]

    with open(INPUT_FILE, "w", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames
        )
        writer.writeheader()
        writer.writerows(measurement_data)

    logger.info(f"Raw measurements saved: {INPUT_FILE}")

    # --------------------------------------------------
    # READ RAW CSV AND ORGANIZE EVENTS
    # --------------------------------------------------

    # events[target]["Undershoot" / "Overshoot"] = row
    events = defaultdict(dict)

    with open(INPUT_FILE, "r", newline="") as file:

        reader = csv.DictReader(file)

        for row in reader:

            over_txt = row["Overshoot voltage"].strip()
            under_txt = row["Undershoot voltage"].strip()

            # Each CSV row belongs to exactly one event
            if under_txt != "":
                event, value = "Undershoot", float(under_txt)

            elif over_txt != "":
                event, value = "Overshoot", float(over_txt)

            else:
                continue

            events[float(row["Target_Vout"])][event] = {
                "Input_Vin": float(row["Input_Vin"]),
                "Load_Current": abs(float(row["Load_Current"])),
                "Value_mV": value
            }

    if not events:
        raise ValueError("No measurement data found in CSV file.")

    # --------------------------------------------------
    # SUMMARY PER TARGET VOLTAGE
    # --------------------------------------------------

    # Undershoot row: load stepped UP (low -> high)
    # Overshoot row: load stepped DOWN (high -> low)

    summary = []

    for target in sorted(events):

        u = events[target].get("Undershoot")
        o = events[target].get("Overshoot")

        summary.append({
            "Target_Vout": target,
            "Input_Vin": (u or o)["Input_Vin"],
            "Load_Low": o["Load_Current"] if o else None,
            "Load_High": u["Load_Current"] if u else None,
            "Undershoot_mV": u["Value_mV"] if u else None,
            "Overshoot_mV": o["Value_mV"] if o else None
        })

    # --------------------------------------------------
    # GENERATE EXCEL WORKBOOK
    # --------------------------------------------------

    wb = Workbook()

    HEADER_FONT = Font(
        bold=True,
        color="FFFFFF"
    )

    HEADER_FILL = PatternFill(
        start_color="305496",
        end_color="305496",
        fill_type="solid"
    )

    # Raw data sheet
    ws_raw = wb.active
    ws_raw.title = "Raw Data"

    ws_raw.append([
        "Target Vout (V)",
        "Input Vin (V)",
        "Load Current After Step (A)",
        "Event",
        "Transient (mV)"
    ])

    for cell in ws_raw[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL

    for target in sorted(events):

        for event in ("Undershoot", "Overshoot"):

            data = events[target].get(event)

            if data:
                ws_raw.append([
                    target,
                    data["Input_Vin"],
                    data["Load_Current"],
                    event,
                    data["Value_mV"]
                ])

    # Summary sheet
    ws_summary = wb.create_sheet("Summary")

    ws_summary.append([
        "Target Vout (V)",
        "Input Vin (V)",
        "Load Low (A)",
        "Load High (A)",
        "Undershoot, load up (mV)",
        "Overshoot, load down (mV)"
    ])

    for cell in ws_summary[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL

    for result in summary:

        ws_summary.append([
            result["Target_Vout"],
            result["Input_Vin"],
            result["Load_Low"],
            result["Load_High"],
            result["Undershoot_mV"],
            result["Overshoot_mV"]
        ])

    n = len(summary)

    # --------------------------------------------------
    # CREATE EXCEL CHART
    # --------------------------------------------------

    chart = BarChart()
    chart.type = "col"
    chart.title = "buck Load Transient Response"
    chart.style = 13
    chart.x_axis.title = "Target Vout (V)"
    chart.y_axis.title = "Voltage excursion (mV)"
    chart.height = 10
    chart.width = 18
    chart.x_axis.delete = False
    chart.y_axis.delete = False

    for col in (5, 6):

        chart.add_data(
            Reference(
                ws_summary,
                min_col=col,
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

    for index, series in enumerate(chart.series):

        series.graphicalProperties.solidFill = PALETTE[index]
        series.graphicalProperties.line.solidFill = PALETTE[index]

    ws_summary.add_chart(chart, "H2")

    # --------------------------------------------------
    # FORMAT EXCEL SHEETS
    # --------------------------------------------------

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

    logger.info(f"Excel results saved: {OUTPUT_FILE}")

    # --------------------------------------------------
    # PLOT: UNDERSHOOT AND OVERSHOOT PER TARGET VOLTAGE
    # --------------------------------------------------

    nan = float("nan")

    labels = [
        f"{result['Target_Vout']:g} V"
        for result in summary
    ]

    x = list(range(n))
    w = 0.38

    fig, ax = plt.subplots(figsize=(9, 6))

    ax.bar(
        [i - w / 2 for i in x],
        [
            nan if result["Undershoot_mV"] is None
            else result["Undershoot_mV"]
            for result in summary
        ],
        w,
        color="#" + PALETTE[0],
        label="Undershoot (load up)"
    )

    ax.bar(
        [i + w / 2 for i in x],
        [
            nan if result["Overshoot_mV"] is None
            else result["Overshoot_mV"]
            for result in summary
        ],
        w,
        color="#" + PALETTE[1],
        label="Overshoot (load down)"
    )

    first = summary[0]

    if (
        first["Load_Low"] is not None
        and first["Load_High"] is not None
    ):
        step_txt = (
            f" ({first['Load_Low']:g} A <-> "
            f"{first['Load_High']:g} A)"
        )
    else:
        step_txt = ""

    ax.set_title("buck Load Transient Response" + step_txt)
    ax.set_xlabel("Target Vout")
    ax.set_ylabel("Voltage excursion (mV)")
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.grid(True, axis="y", linestyle="--", alpha=0.6)
    ax.legend()

    plt.tight_layout()
    plt.savefig(PLOT_FILE, dpi=300)
    plt.close(fig)

    logger.info(f"Plot saved: {PLOT_FILE}")

    # --------------------------------------------------
    # LOG FINAL RESULTS
    # --------------------------------------------------

    def fmt(value):
        return "n/a" if value is None else f"{value:.3f} mV"

    logger.info("========== LOAD TRANSIENT RESULTS ==========")

    for result in summary:

        logger.info(
            f"Target Vout: {result['Target_Vout']:.3f} V | "
            f"Undershoot: {fmt(result['Undershoot_mV'])} | "
            f"Overshoot: {fmt(result['Overshoot_mV'])}"
        )

    logger.info(f"Excel file saved: {OUTPUT_FILE}")
    logger.info(f"Plot saved: {PLOT_FILE}")
    logger.info("Post-processing completed successfully.")
