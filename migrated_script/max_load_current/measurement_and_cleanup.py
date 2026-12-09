import time

from pyftdi.i2c import I2cController
import functional_register_map


def vldo_code(volts):

    # 0.75 V to 1.50 V: 50 mV steps
    if 0.75 <= volts <= 1.50:
        code = round((volts - 0.75) / 0.05)

        if abs(0.75 + code * 0.05 - volts) < 1e-6:
            return code

    # 1.80 V to 3.30 V: 100 mV steps
    if 1.80 <= volts <= 3.30:
        code = 0x10 + round((volts - 1.80) / 0.10)

        if abs(1.80 + (code - 0x10) * 0.10 - volts) < 1e-6:
            return code

    raise ValueError(
        f"{volts} V is not supported by the LDOx voltage configuration."
    )


def measurement_and_cleanup(context, harness, logger):

    ps = harness.instrument_adapter["power_supply"]
    smu = harness.instrument_adapter["source_meter"]

    target_volt = [0.75, 1.5, 1.8, 3.3]
    Input_Vin = 5.5
    measurement_data = []

    controller: I2cController | None = None

    try:
        # I2C initialization
        address = 0x08
        url = "ftdi://ftdi:232h/1"

        controller = I2cController()
        controller.configure(url, frequency=100_000)

        port = controller.get_port(address)

        gpio = controller.get_gpio()

        # D4 = bit 4, configure as output
        gpio.set_direction(0x10, 0x10)

        # PWRON high
        gpio.write(0x10)

        # Assign I2C port to register map
        functional_register_map._port = port

        logger.info(f"I2C address: 0x{address:02X}")

        logger.info(
            "Data present before writing the functional registers:"
        )

        # Read registers
        logger.info(
            f"DEVICE_ID: "
            f"0x{functional_register_map.DEVICE_ID.read_register():02X}"
        )

        logger.info(
            f"REV_ID: "
            f"0x{functional_register_map.REV_ID.read_register():02X}"
        )

        logger.info(
            f"LDO1_RUN_VOLT: "
            f"0x{functional_register_map.LDO1_RUN_VOLT.read_register():02X}"
        )

        logger.info(
            f"LDO1_PWRUP: "
            f"0x{functional_register_map.LDO1_PWRUP.read_register():02X}"
        )

        logger.info(
            f"LDO1_CONFIG2: "
            f"0x{functional_register_map.LDO1_CONFIG2.read_register():02X}"
        )

        # Write functional registers
        functional_register_map.LDO1_PWRUP.write_register(0x01)
        functional_register_map.LDO1_CONFIG2.write_register(0x82)

        for V_out in target_volt:

            # Read LDO1_RUN_VOLT register
            current_code = (
                functional_register_map.LDO1_RUN_VOLT.read_register()
            )

            logger.info(
                f"LDO1_RUN_VOLT: 0x{current_code:02X}"
            )

            # Write target voltage code
            functional_register_map.LDO1_RUN_VOLT.write_register(
                vldo_code(V_out)
            )

            time.sleep(1)

            logger.info(
                f"Target output voltage set as: {V_out:.3f} V"
            )

            I_LOAD = 0.2  # A

            smu.transact({
                "set_curr": {
                    "value": -I_LOAD
                }
            })

            time.sleep(1)

            VLDO = float(smu.transact("meas_voltage", {})["raw_data"])

            measurement_data.append({
                "Target_Vout": V_out,
                "Input_Vin": Input_Vin,
                "Load_Current": I_LOAD,
                "Measured_Vout": VLDO
            })

            logger.info(
                f"Load: {I_LOAD} A, "
                f"Output voltage: {VLDO} V"
            )

            smu.transact({
                "set_curr": {
                    "value": 0
                }
            })

            out_volt_acc = ((VLDO - V_out)/V_out)*100
            logger.info(f"\nOutput voltage accuracy % in PWM mode at max load: {out_volt_acc:.3f} %\n")

        context.add("measurement_data", measurement_data)

        logger.info("Maximum load current measurement completed.")

    finally:

        if controller is not None:
            controller.terminate()

        ps.transact({"output_off": {}})
        ps.transact({"reset": {}})
        smu.transact({"reset": {}})

        logger.info("Instrument cleanup completed.")