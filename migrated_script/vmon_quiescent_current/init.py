import time

def init(context, harness, logger):
    ps = harness.instrument_adapters["power_supply"].driver

    Input_Vin = 3.3  # V
    V_out = 1        # V

    IQON_TYP_UA = 17
    IQON_MAX_UA = 30

    measurement_data = []

    ps.reset()
    ps.set_output("P6V", Input_Vin, 0.5)
    ps.output_on()
    time.sleep(1)

    context.add("Input_Vin", Input_Vin)
    context.add("V_out", V_out)
    context.add("IQON_TYP_UA", IQON_TYP_UA)
    context.add("IQON_MAX_UA", IQON_MAX_UA)
    context.add("measurement_data", measurement_data)

    logger.info("Power supply initialized.")