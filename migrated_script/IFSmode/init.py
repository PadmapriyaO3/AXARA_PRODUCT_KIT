import os
import time


def init(context, harness, logger):

    ps = harness.instrument_adapters["power_supply"].driver
    smu = harness.instrument_adapters["source_meter"].driver

    Input_Vin = 3.3  # V
    V_out = 0.5      # V

    measurement_data = []

    # Power supply initialization
    ps.reset()
    ps.set_output("P6V", Input_Vin, 2)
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

    context.add("Input_Vin", Input_Vin)
    context.add("V_out", V_out)
    context.add("measurement_data", measurement_data)

    logger.info(f"Input Vin: {Input_Vin} V")
    logger.info(f"Target Vout: {V_out} V")
    logger.info("Power supply initialized.")
    logger.info("SMU initialized.")
    logger.info("Init step completed.")