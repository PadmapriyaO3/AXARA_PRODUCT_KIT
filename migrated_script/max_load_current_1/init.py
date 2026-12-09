import time


def init(harness, logger):
    ps = harness["power_supply"].driver
    smu = harness["source_meter"].driver

    Input_Vin = 5.5

    # Power supply initialization
    ps.reset()
    ps.set_output("P6V", Input_Vin, 0.25)
    ps.output_on()
    time.sleep(1)

    # SMU initialization
    smu.reset()
    smu.select_curr_func()
    smu.compliance_volt(3.5)
    smu.source_curr_autorange(True)
    smu.select_volt_measurement()
    smu.sense_volt_autorange(True)
    smu.sense_4W()
    smu.set_curr(0)
    smu.on_off_output(True)

    logger.info("PSU and SMU initialization completed.")