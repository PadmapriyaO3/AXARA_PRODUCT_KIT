import time


def init(context, harness, logger):

    mm = harness.instrument_adapters["multi_meter"].driver

    V24_C = 1.375    # V
    TCOF = -3.72     # mV/C

    measurement_data = []
    amux_out_temp_ic = {}

    mm.reset()
    time.sleep(2)

    context.add("V24_C", V24_C)
    context.add("TCOF", TCOF)
    context.add("measurement_data", measurement_data)
    context.add("amux_out_temp_ic", amux_out_temp_ic)

    logger.info("Init step completed.")