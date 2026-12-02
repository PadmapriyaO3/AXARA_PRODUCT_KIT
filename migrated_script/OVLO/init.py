import time

def init(context, harness, logger):

    vin_list = [3.5, 4.0, 4.5, 5.0, 5.5, 5.9]
    VBUCK = {}
    target_volt = [0.5, 1, 1.5, 2]
    line_regulation = {}
    measurement_data = []

    Input_Vin = 5.0

    ps = harness.instrument_adapters["power_supply"]
    mm = harness.instrument_adapters["multi_meter"]

    # Power supply initialization
    ps.transact("reset", {})
    ps.transact(
        "set_output",
        {
            "channel": "P6V",
            "voltage": Input_Vin,
            "current": 0.5
        }
    )
    ps.transact("output_on", {})
    time.sleep(1)

    # Multimeter initialization
    mm.transact("reset", {})

    time.sleep(2)

    logger.info("Buck line regulation instrument initialization completed.")

    context.add("vin_list", vin_list)
    context.add("VBUCK", VBUCK)
    context.add("target_volt", target_volt)
    context.add("line_regulation", line_regulation)
    context.add("measurement_data", measurement_data)
    context.add("Input_Vin", Input_Vin)