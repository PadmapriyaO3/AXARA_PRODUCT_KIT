import time

from pyftdi.i2c import I2cController
import functional_register_map


def measurement_and_cleanup(context, harness, logger):

    ps = harness.instrument_adapters["power_supply"].driver
    mm = harness.instrument_adapters["multi_meter"].driver

    Input_Vin = context.get("Input_Vin")
    V_out = context.get("V_out")
    measurement_data = context.get("measurement_data")

    controller = I2cController()

    try:

        # I2C initialization
        controller.configure(
            "ftdi://ftdi:232h/1",
            frequency=100_000
        )

        port = controller.get_port(0x08)

        gpio = controller.get_gpio()

        # D4 = bit 4, configure as output
        gpio.set_direction(0x10, 0x10)

        # Assign the port to the global variable _port
        # used by functional_register_map.py
        functional_register_map._port = port

        logger.info("I2C address: 0x08")

        logger.info(
            "Data present before writing the functional registers:"
        )

        logger.info(
            f"DEVICE_ID : "
            f"0x{functional_register_map.DEVICE_ID.read_register():02X}"
        )

        logger.info(
            f"REV_ID : "
            f"0x{functional_register_map.REV_ID.read_register():02X}"
        )

        logger.info(
            f"STATE : "
            f"0x{functional_register_map.STATE.read_register():02X}"
        )

        # Current measurement
        mm.reset()
        time.sleep(2)

        mm.meas_curr()
        time.sleep(2)

        ILPOFF_mA = float(mm.meas_curr()) * 1e3

        logger.info(f"ILPOFF_mA = {ILPOFF_mA:.3f} mA")

        measurement_data.append({
            "Input_Vin": Input_Vin,
            "Target_Vout": V_out,
            "ILPOFF_mA": ILPOFF_mA
        })

    finally:

        controller.terminate()

        ps.output_off()
        ps.reset()
        mm.reset()

    context.add("measurement_data", measurement_data)

    logger.info("Measurement and cleanup step completed.")