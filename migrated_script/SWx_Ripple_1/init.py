import time


def init(context, harness):

    # Get instruments from Harness
    ps = harness.instrument_adapters["power_supply"].driver
    mm = harness.instrument_adapters["multi_meter"].driver
    scope = harness.instrument_adapters["oscilloscope"].driver

    target_volt = [0.5, 1, 1.5, 2, 2.5, 3.3]

    ripple_v = {}
    ripple_mV = {}
    VBUCK = {}
    measurement_data = []

    Input_Vin = 5.5  # 5.5V

    # Power supply initialization
    ps.reset()
    ps.set_output("P6V", Input_Vin, 0.5)
    ps.output_on()

    time.sleep(1)

    # Multimeter initialization
    mm.reset()

    time.sleep(2)

    # Oscilloscope initialization
    scope.reset()
    scope.configure_channel(1, True, "AC", "B20", 0.010)
    scope.configure_timebase(0.0000005)
    scope.configure_acquisition()
    scope.set_trigger()
    scope.configure_measurement(1)

    # Store values in sequence context
    context.add("target_volt", target_volt)
    context.add("Input_Vin", Input_Vin)
    context.add("ripple_v", ripple_v)
    context.add("ripple_mV", ripple_mV)
    context.add("VBUCK", VBUCK)
    context.add("measurement_data", measurement_data)