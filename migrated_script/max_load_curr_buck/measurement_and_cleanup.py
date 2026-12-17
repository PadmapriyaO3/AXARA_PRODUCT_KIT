import time

from pyftdi.i2c import I2cController
import functional_register_map

def vsw1_code(volts):
    # 0.5 V special code
    if abs(volts - 0.5) < 1e-6:
        return 0x00

    # 0.6 V to 1.35 V: 6.25 mV steps
    if 0.6 <= volts <= 1.35:
        code = round((volts - 0.6) / 0.00625) + 1
        return code

    # 1.45 V special code
    if abs(volts - 1.45) < 1e-6:
        return 0x7D

    # 1.5 V special code
    if abs(volts - 1.5) < 1e-6:
        return 0x7F

    # 1.8 V to 2.5 V: 12.5 mV steps
    if 1.8 <= volts <= 2.5:
        code = 0x80 + round((volts - 1.8) / 0.0125)
        return code

    # 2.6 V special code
    if abs(volts - 2.6) < 1e-6:
        return 0xBB

    # 2.8 V to 3.3 V: 25 mV steps
    if 2.8 <= volts <= 3.3:
        code = 0xC0 + round((volts - 2.8) / 0.025)
        return code

    raise SystemExit(
        f"{volts} V is not supported by the SWx_RUN_VOLT "
    )


def measurement_and_cleanup(context, harness, logger):

    ps = harness.instrument_adapters["power_supply"].driver
    smu = harness.instrument_adapters["source_meter"].driver

    target_volt = context.get("target_volt")
    Input_Vin = context.get("Input_Vin")
    measurement_data = context.get("measurement_data")

    controller = I2cController()

    try:
        controller.configure(
            "ftdi://ftdi:232h/1",
            frequency=100_000
        )

        address = 0x08
        port = controller.get_port(address)

        gpio = controller.get_gpio()

        # D4 = bit 4, configure as output
        gpio.set_direction(0x10, 0x10)

        # PWRON high
        gpio.write(0x10)

        # Assign the port to the global variable _port
        # used by functional_register_map for I2C operations.
        functional_register_map._port = port

        logger.info(f"I2C address: 0x{address:02X}")

        logger.info(
            "Data present before writing the functional registers:"
        )

        logger.info(f"DEVICE_ID     : 0x{functional_register_map.DEVICE_ID.read_register():02X}")
        logger.info(f"REV_ID        : 0x{functional_register_map.REV_ID.read_register():02X}")
        logger.info(f"SW1_MODE      : 0x{functional_register_map.SW1_MODE.read_register():02X}")
        logger.info(f"SW1_CONFIG2   : 0x{functional_register_map.SW1_CONFIG2.read_register():02X}")
        logger.info(f"SW1_PWRUP     : 0x{functional_register_map.SW1_PWRUP.read_register():02X}")

        functional_register_map.SW1_CONFIG2.write_register(0x18)
        functional_register_map.SW1_MODE.write_register(0x01)
        functional_register_map.SW1_PWRUP.write_register(0x01)

        for V_out in target_volt:

            # Read
            logger.info(
                f"SW1_RUN_VOLT  : 0x{functional_register_map.SW1_RUN_VOLT.read_register():02X}"
            )

            # Write
            functional_register_map.SW1_RUN_VOLT.write_register(
                vsw1_code(V_out)
            )

            logger.info(
                f"Target output voltage set as: {V_out:.3f} V"
            )

            I_LOAD = 3.2  # A

            smu.set_curr(-I_LOAD)
            time.sleep(1)

            VBUCK = float(smu.meas_voltage())

            measurement_data.append({
                "Target_Vout": V_out,
                "Input_Vin": Input_Vin,
                "Load_Current": I_LOAD,
                "Measured_Vout": VBUCK
            })

            logger.info(
                f"Load: {I_LOAD} A, Output voltage: {VBUCK} V"
            )

            smu.set_curr(0)

            out_volt_acc = ((VBUCK - V_out) / V_out) * 100

            logger.info(
                f"Output voltage accuracy % in PWM mode at max load: "
                f"{out_volt_acc:.3f} %"
            )

    finally:
        controller.terminate()
        ps.output_off()
        ps.reset()
        smu.reset()

        logger.info("Measurement cleanup completed.")

    context.add("measurement_data", measurement_data)

    logger.info("Max load current measurement completed.")
