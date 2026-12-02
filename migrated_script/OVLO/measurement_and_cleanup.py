import time
from pyftdi.i2c import I2cController
import functional_register_map


controller: I2cController | None = None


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

    # I2C initialization
    controller = I2cController()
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

    # Assign the port to the register map
    functional_register_map._port = port

    logger.info("I2C address: 0x08")
    logger.info("Data present before writing the functional registers:")

    logger.info(
        f"DEVICE_ID: "
        f"0x{functional_register_map.DEVICE_ID.read_register():02X}"
    )
    logger.info(
        f"REV_ID: "
        f"0x{functional_register_map.REV_ID.read_register():02X}"
    )
    logger.info(
        f"SW1_CONFIG2: "
        f"0x{functional_register_map.SW1_CONFIG2.read_register():02X}"
    )
    logger.info(
        f"SW1_MODE: "
        f"0x{functional_register_map.SW1_MODE.read_register():02X}"
    )
    logger.info(
        f"SW1_PWRUP: "
        f"0x{functional_register_map.SW1_PWRUP.read_register():02X}"
    )
    logger.info(
        f"CTRL1: "
        f"0x{functional_register_map.CTRL1.read_register():02X}"
    )
    logger.info(
        f"INT_STATUS1: "
        f"0x{functional_register_map.INT_STATUS1.read_register():02X}"
    )

    functional_register_map.SW1_CONFIG2.write_register(0x09)
    functional_register_map.SW1_MODE.write_register(0x01)
    functional_register_map.SW1_PWRUP.write_register(0x01)
    functional_register_map.CTRL1.write_register(0x80)
    functional_register_map.CTRL2.write_register(0x80)

    ps = harness.instrument_adapters["power_supply"]
    mm = harness.instrument_adapters["multi_meter"]

    vin_list = context.get("vin_list")
    VBUCK = context.get("VBUCK")
    target_volt = context.get("target_volt")
    line_regulation = context.get("line_regulation")
    measurement_data = context.get("measurement_data")

    try:

        for V_out in target_volt:

            # Read register
            logger.info(
                f"SW1_RUN_VOLT: "
                f"0x{functional_register_map.SW1_RUN_VOLT.read_register():02X}"
            )

            # Write register
            functional_register_map.SW1_RUN_VOLT.write_register(
                vsw1_code(V_out)
            )

            logger.info(
                f"Target output voltage set as: {V_out:.3f} V"
            )

            for V in vin_list:

                ps.transact(
                    "set_output",
                    {
                        "channel": "P6V",
                        "voltage": V,
                        "current": 0.1
                    }
                )

                time.sleep(1)

                logger.info(f"Vin set as {V} V")

                INT_STATUS1 = functional_register_map.INT_STATUS1.read_register()

                logger.info(
                    f"INT_STATUS1: 0x{INT_STATUS1:02X}"
                )

                mm.transact("reset", {})
                time.sleep(2)

                VBUCK[str(V)] = float(
                    mm.transact("meas_volt", {})["raw_data"]
                )

                measurement_data.append({
                    "Target_Vout": V_out,
                    "Input_Vin": V,
                    "Measured_Vout": VBUCK[str(V)]
                })

                logger.info(
                    f"Buck output voltage at V_in: {V:.3f} V "
                    f"is: {VBUCK[str(V)]:.3f} V"
                )

                if INT_STATUS1 == 0x11:
                    break

            if INT_STATUS1 == 0x11:
                logger.info(
                    f"VIN_OVLO detected at {V} V, "
                    f"VIN_OVLO_I interrupt is raised"
                )
                break
            else:
                logger.info("VIN_OVLO is not detected")

    finally:

        if controller is not None:
            controller.terminate()

        ps.transact("output_off", {})
        ps.transact("reset", {})
        mm.transact("reset", {})

    context.add("VBUCK", VBUCK)
    context.add("line_regulation", line_regulation)
    context.add("measurement_data", measurement_data)

    logger.info("Buck line regulation hardware test completed.")
