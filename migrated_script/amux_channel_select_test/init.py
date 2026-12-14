import time


def init(context, harness, logger):

    ps = harness.instrument_adapters["power_supply"].driver
    mm = harness.instrument_adapters["multi_meter"].driver

    Input_Vin = 5.0  # 5V
    measurement_data = []

    ps.reset()
    ps.set_output('P6V', Input_Vin, 0.2)  # 5V, LIMIT -> 200mA
    ps.output_on()
    time.sleep(1)

    mm.reset()

    time.sleep(2)

    context.add("Input_Vin", Input_Vin)
    context.add("measurement_data", measurement_data)

    logger.info("AMUX channel select test initialization completed.")