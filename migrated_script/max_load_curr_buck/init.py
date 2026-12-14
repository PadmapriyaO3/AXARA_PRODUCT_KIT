import time


def init(context, harness, logger):

    ps = harness.instrument_adapters["power_supply"].driver
    smu = harness.instrument_adapters["source_meter"].driver

    target_volt = [0.5]
    Input_Vin = 5.5
    measurement_data = []

    # Power supply configuration
    ps.reset()
    ps.set_output('P6V', Input_Vin, 4)
    ps.output_on()
    time.sleep(1)

    # Source meter configuration
    smu.reset()
    smu.select_curr_func()
    smu.compliance_volt(3.5)
    smu.source_curr_autorange(True)
    smu.select_volt_measurement()
    smu.sense_volt_autorange(True)
    smu.sense_4W()
    smu.set_curr(0)
    smu.on_off_output(True)

    context.add("target_volt", target_volt)
    context.add("Input_Vin", Input_Vin)
    context.add("measurement_data", measurement_data)

    logger.info("Power supply and SMU initialization completed.")
