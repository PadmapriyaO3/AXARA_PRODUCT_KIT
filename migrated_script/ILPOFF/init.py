import time


def init(context, harness, logger):

    ps = harness.instrument_adapters["power_supply"].driver

    Input_Vin = 3.3  # V
    V_out = 1        # V

    measurement_data = []

    # Power supply initialization
    ps.reset()
    ps.set_output("P6V", Input_Vin, 0.5)
    ps.output_on()
    time.sleep(1)

    context.add("Input_Vin", Input_Vin)
    context.add("V_out", V_out)
    context.add("measurement_data", measurement_data)

    logger.info("Init step completed.")