import time

def init(context, harness, logger):

    target_volt = [0.75, 1, 1.5, 2.0, 2.5, 3.3]
    VLDO = {}
    Load_regulation = {}
    measurement_data = []

    Input_Vin = 5.5

    ps = harness.instrument_adapters["power_supply"]
    smu = harness.instrument_adapters["source_meter"]

    ps.transact("reset", {})
    ps.transact(
        "set_output",
        {"channel": "P6V", "voltage": Input_Vin, "current": 0.220}
    )
    ps.transact("output_on", {})
    time.sleep(1)

    smu.transact("reset", {})
    smu.transact("select_curr_func", {})
    smu.transact("compliance_volt", {"compliance": 3.5})
    smu.transact("source_curr_autorange", {"state": True})
    smu.transact("select_volt_measurement", {})
    smu.transact("sense_volt_autorange", {"state": True})
    smu.transact("sense_4W", {})
    smu.transact("set_curr", {"value": 0})
    smu.transact("on_off_output", {"state": True})

    logger.info("Initializing instruments completed")

    context.add("target_volt", target_volt)
    context.add("VLDO", VLDO)
    context.add("Load_regulation", Load_regulation)
    context.add("measurement_data", measurement_data)
    context.add("Input_Vin", Input_Vin)
