import time


def init(context, harness, logger):

    ps = harness.instrument_adapters["power_supply"].driver

    Input_Vin = 5.0  # V

    V24_C = 1.375  # V
    TCOF = -3.72   # mV/C

    measurement_data = []

    ps.reset()
    ps.set_output("P6V", Input_Vin, 0.5)
    ps.output_on()
    time.sleep(1)

    context.add("Input_Vin", Input_Vin)
    context.add("V24_C", V24_C)
    context.add("TCOF", TCOF)
    context.add("measurement_data", measurement_data)

    logger.info("Power supply initialized.")