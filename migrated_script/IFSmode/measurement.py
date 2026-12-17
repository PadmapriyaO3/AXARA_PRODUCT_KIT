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
    mm = harness.instrument_adapters["multi_meter"].driver
    smu = harness.instrument_adapters["source_meter"].driver

    Input_Vin = context.get("Input_Vin")
    V_out = context.get("V_out")
    measurement_data = context.get("measurement_data")

    controller = I2cController()

    try:
        controller.configure(
            "ftdi://ftdi:232h/1",
            frequency=100_000
        )

        port = controller.get_port(0x08)

        gpio = controller.get_gpio()

        # D4 = bit 4, configure as output
        gpio.set_direction(0x10, 0x10)

        # PWRON high
        gpio.write(0x10)

        # Assign the port to the global variable _port
        # used by functional_register_map.py for I2C operations.
        functional_register_map._port = port

        logger.info("I2C address: 0x08")

        logger.info("Data present before writing the functional registers:")

        logger.info(
            f"DEVICE_ID     : "
            f"0x{functional_register_map.DEVICE_ID.read_register():02X}"
        )
        logger.info(
            f"REV_ID        : "
            f"0x{functional_register_map.REV_ID.read_register():02X}"
        )
        logger.info(
            f"STATE         : "
            f"0x{functional_register_map.STATE.read_register():02X}"
        )
        logger.info(
            f"SW1_CONFIG2   : "
            f"0x{functional_register_map.SW1_CONFIG2.read_register():02X}"
        )
        logger.info(
            f"SW1_MODE      : "
            f"0x{functional_register_map.SW1_MODE.read_register():02X}"
        )
        logger.info(
            f"SW1_PWRUP     : "
            f"0x{functional_register_map.SW1_PWRUP.read_register():02X}"
        )

        functional_register_map.SW1_CONFIG2.write_register(0x01)
        functional_register_map.SW1_MODE.write_register(0x01)
        functional_register_map.SW1_PWRUP.write_register(0x01)

        functional_register_map.FAULT_COUNTER.write_register(0x00)
        # FAULT_MAX_CNT = 1

        functional_register_map.SW1_CONFIG1.write_register(0x01)
        # Fault bypass removed

        # Read
        logger.info(
            f"SW1_RUN_VOLT  : "
            f"0x{functional_register_map.SW1_RUN_VOLT.read_register():02X}"
        )

        # Write
        functional_register_map.SW1_RUN_VOLT.write_register(
            vsw1_code(V_out)
        )

        i_A = 2.5  # A

        smu.set_curr(-i_A)
        time.sleep(1)

        VBUCK = float(smu.meas_voltage())
        logger.info(f"VBUCK: {VBUCK}")

        logger.info(
            f"REG_UV_INT  : "
            f"0x{functional_register_map.REG_UV_INT.read_register():02X}"
        )

        if functional_register_map.REG_UV_INT.read_register() == 0x01:

            logger.info("UV fault detected on SW1")

            logger.info(
                f"STATE AFTER FAULT : "
                f"0x{functional_register_map.STATE.read_register():02X}"
            )

            smu.set_curr(0)
            smu.reset()

            logger.info(
                f"STATE AFTER SMU_0 : "
                f"0x{functional_register_map.STATE.read_register():02X}"
            )

            mm.reset()
            time.sleep(2)

            mm.meas_curr()
            time.sleep(2)

            IFS_uA = (float(mm.meas_curr())) * 1e6

            logger.info(f"IFS_uA is: {IFS_uA:.3f} uA")

            measurement_data.append({
                "Input_Vin": Input_Vin,
                "Target_Vout": V_out,
                "IFS_uA": IFS_uA
            })

        else:
            logger.info("No UV fault detected on SW1")

    finally:
        controller.terminate()
        ps.output_off()
        ps.reset()
        mm.reset()
        smu.reset()

    context.add("measurement_data", measurement_data)

    logger.info("Measurement and cleanup step completed.")