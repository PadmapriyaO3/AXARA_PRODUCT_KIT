import time


def init(context, harness, logger):

    ps = harness.instrument_adapters["power_supply"]
    mm = harness.instrument_adapters["multi_meter"]
    scope = harness.instrument_adapters["oscilloscope"]

    target_volt = [0.5, 1, 1.5, 2, 2.5, 3.3]
    ripple_v = {}
    ripple_mV = {}
    VBUCK = {}
    measurement_data = []

    Input_Vin = 5.5  # V

    ps.transact("reset", {})
    ps.transact("set_output", {"channel":'P6V', "voltage":Input_Vin, "current":0.5}) # 5.5V, LIMIT -> 500mA
    ps.transact("output_on", {})
    time.sleep(1)

    mm.transact("reset", {})

    time.sleep(2)

    scope.transact("reset", {})
    scope.transact("configure_channel", {"channel":1, "state":True, "coupling":"AC", "bandwidth":"B20", "scale":0.010})
    scope.transact("configure_timebase", {"scale":0.0000005})
    scope.transact("configure_acquisition", {})
    scope.transact("set_trigger", {})
    scope.transact("configure_measurement", {"ch":1})

    logger.info("SWxRIPPLE hardware initialization completed.")

    context.add("target_volt", target_volt)
    context.add("ripple_v", ripple_v)
    context.add("ripple_mV", ripple_mV)
    context.add("VBUCK", VBUCK)
    context.add("measurement_data", measurement_data)
