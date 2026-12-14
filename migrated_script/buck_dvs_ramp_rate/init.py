import time

def init(context, harness, logger):

    ps = harness.instrument_adapters["power_supply"].driver

    target_volt = [2, 2.5, 3.3]
    V_start = 0.5
    Input_Vin = 5.5
    TRIG_MARGIN_V = 0.005
    measurement_data = []

    ps.reset()
    ps.set_output('P6V', Input_Vin, 1.2)
    ps.output_on()
    time.sleep(1)

    context.add("target_volt", target_volt)
    context.add("V_start", V_start)
    context.add("Input_Vin", Input_Vin)
    context.add("TRIG_MARGIN_V", TRIG_MARGIN_V)
    context.add("measurement_data", measurement_data)

    logger.info("Power supply initialization completed.")
