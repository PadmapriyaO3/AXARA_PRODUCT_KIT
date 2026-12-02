import time

def init(context, harness, logger):

    target_volt = [0.5, 1, 1.5]
    Vout = {}
    Iout = {}
    Vin = {}
    Iin = {}
    efficiency = {}
    measurement_data = []

    Input_Vin = 5.0

    ps = harness.instrument_adapters["power_supply"]
    smu = harness.instrument_adapters["source_meter"]

    # Power supply initialization
    ps.transact("reset", {})
    ps.transact(
        "set_output",
        {
            "channel": "P6V",
            "voltage": Input_Vin,
            "current": 1.5
        }
    )
    ps.transact("output_on", {})
    time.sleep(1)

    # Source meter initialization
    smu.transact("reset", {})
    smu.transact("select_curr_func", {})
    smu.transact("compliance_volt", {"compliance": 3.5})
    smu.transact("source_curr_autorange", {"state": True})
    smu.transact("select_volt_measurement", {})
    smu.transact("sense_volt_autorange", {"state": True})
    smu.transact("sense_4W", {})
    smu.transact("set_curr", {"current": 0})
    smu.transact("on_off_output", {"state": True})

    context.add("target_volt", target_volt)
    context.add("Vout", Vout)
    context.add("Iout", Iout)
    context.add("Vin", Vin)
    context.add("Iin", Iin)
    context.add("efficiency", efficiency)
    context.add("measurement_data", measurement_data)
    context.add("Input_Vin", Input_Vin)
