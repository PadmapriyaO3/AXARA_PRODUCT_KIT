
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

    Input_Vin = context.get("Input_Vin")
    target_volt = context.get("target_volt")
    out_volt_acc = context.get("out_volt_acc")
    VBUCK = context.get("VBUCK")
    measurement_data = context.get("measurement_data")

    address = 0x08
    url = "ftdi://ftdi:232h/1"

    controller = None
    register_map_connected = False

    try:
        controller = I2cController()
        controller.configure(url, frequency=100_000)

        port = controller.get_port(address)

        gpio = controller.get_gpio()

        # D4 = bit 4, configure as output
        gpio.set_direction(0x10, 0x10)

        # PWRON high
        gpio.write(0x10)

        # Connect register map to FT232H
        functional_register_map.connect(port)
        register_map_connected = True

        logger.info(f"I2C address: 0x{address:02X}")

        # Read initial register values
        logger.info("Data present before writing the functional registers:\n")

        logger.info(f"DEVICE_ID     : 0x{functional_register_map.DEVICE_ID.read_register():02X}")
        logger.info(f"REV_ID        : 0x{functional_register_map.REV_ID.read_register():02X}")
        logger.info(f"INT_SENSE1    : 0x{functional_register_map.INT_SENSE1.read_register():02X}")
        logger.info(f"SW1_MODE      : 0x{functional_register_map.SW1_MODE.read_register():02X}")
        logger.info(f"SW1_PWRUP     : 0x{functional_register_map.SW1_PWRUP.read_register():02X}")

        # Configure functional registers
        functional_register_map.SW1_CONFIG2.write_register(0x09)
        functional_register_map.SW1_MODE.write_register(0x01)
        functional_register_map.SW1_PWRUP.write_register(0x01)

        for V_out in target_volt:
            # Read register
            logger.info(
                f"SW1_RUN_VOLT  : "
                f"0x{functional_register_map.SW1_RUN_VOLT.read_register():02X}"
            )

            # Write register
            functional_register_map.SW1_RUN_VOLT.write_register(
                vsw1_code(V_out)
            )

            time.sleep(2)

            mm.reset()

            VBUCK[V_out] = float(mm.meas_volt())

            measurement_data.append({
                "Target_Vout": V_out,
                "Input_Vin": Input_Vin,
                "Measured_Vout": VBUCK[V_out]
            })

            time.sleep(2)

            logger.info(
                f"Buck output voltage is: {VBUCK[V_out]} V"
            )

            out_volt_acc[V_out] = (
                (VBUCK[V_out] - V_out) / V_out
            ) * 100

            logger.info(
                f"Output voltage accuracy % in PWM mode: "
                f"{out_volt_acc[V_out]:.3f} %"
            )

    finally:
        functional_register_map.disconnect()

        if controller is not None:
            controller.terminate()

        ps.output_off()
        ps.reset()
        mm.reset()

        logger.info("Hardware cleanup completed")

    context.add("out_volt_acc", out_volt_acc)
    context.add("VBUCK", VBUCK)
    context.add("measurement_data", measurement_data)
