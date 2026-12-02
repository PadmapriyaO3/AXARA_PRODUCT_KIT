import time


def init(context, harness, logger):

    ps = harness.instrument_adapters["power_supply"]
    smu = harness.instrument_adapters["source_meter"]

    TARGET_VOLT = [0.5, 1, 1.5, 2, 2.5, 3.3]
    INPUT_VIN = 5.5

    # Configure power supply
    ps.transact("reset", {})
    ps.transact(
        "set_output",
        {
            "channel": "P6V",
            "voltage": INPUT_VIN,
            "current": 1.2
        }
    )
    ps.transact("output_on", {})

    time.sleep(1)

    # Configure source meter
    smu.transact("reset", {})
    smu.transact("select_curr_func", {})
    smu.transact("compliance_volt", {"compilance": 3.5})
    smu.transact("source_curr_autorange", {"state": True})
    smu.transact("select_volt_measurement", {})
    smu.transact("sense_volt_autorange", {"state": True})
    smu.transact("sense_4W", {})
    smu.transact("set_curr", {"value": 0})
    smu.transact("on_off_output", {"state": True})

    # Initialize sequence data
    context.add("target_volt", TARGET_VOLT)
    context.add("Input_Vin", INPUT_VIN)
    context.add("measurement_data", [])
    context.add("VBUCK", {})
    context.add("Load_regulation", {})

    logger.info("Buck load regulation hardware initialization completed.")
