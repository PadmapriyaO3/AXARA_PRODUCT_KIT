import time
from pyftdi.i2c import I2cController
import functional_register_map

controller = None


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


def init(context, harness, logger):

    global controller

    target_volt = [0.75, 1, 1.5, 2.0, 2.5, 3.3]
    VLDO = {}
    Load_regulation = {}
    measurement_data = []

    Input_Vin = 5.5

    ps = harness.instrument_adapters["power_supply"]
    smu = harness.instrument_adapters["source_meter"]

    ps.transact("reset", {})
    ps.transact(
        "set_output",
        {"channel": "P6V", "voltage": Input_Vin, "current": 0.220}
    )
    ps.transact("output_on", {})
    time.sleep(1)

    smu.transact("reset", {})
    smu.transact("select_curr_func", {})
    smu.transact("compliance_volt", {"compliance": 3.5})
    smu.transact("source_curr_autorange", {"state": True})
    smu.transact("select_volt_measurement", {})
    smu.transact("sense_volt_autorange", {"state": True})
    smu.transact("sense_4W", {})
    smu.transact("set_curr", {"value": 0})
    smu.transact("on_off_output", {"state": True})

    # Configure I2C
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
        f"DEVICE_ID: 0x{functional_register_map.DEVICE_ID.read_register():02X}"
    )
    logger.info(
        f"REV_ID: 0x{functional_register_map.REV_ID.read_register():02X}"
    )
    logger.info(
        f"LDO1_PWRUP: 0x{functional_register_map.LDO1_PWRUP.read_register():02X}"
    )
    logger.info(
        f"LDO1_CONFIG2: 0x{functional_register_map.LDO1_CONFIG2.read_register():02X}"
    )

    context.add("target_volt", target_volt)
    context.add("VLDO", VLDO)
    context.add("Load_regulation", Load_regulation)
    context.add("measurement_data", measurement_data)
    context.add("Input_Vin", Input_Vin)


def measurement_and_cleanup(context, harness, logger):

    global controller

    ps = harness.instrument_adapters["power_supply"]
    smu = harness.instrument_adapters["source_meter"]

    target_volt = context.get("target_volt")
    Input_Vin = context.get("Input_Vin")
    VLDO = context.get("VLDO")
    Load_regulation = context.get("Load_regulation")
    measurement_data = context.get("measurement_data")

    try:

        functional_register_map.LDO1_PWRUP.write_register(0x01)
        functional_register_map.LDO1_CONFIG2.write_register(0x82)

        for V_out in target_volt:

            # Read register
            logger.info(
                f"LDO1_RUN_VOLT: "
                f"0x{functional_register_map.LDO1_RUN_VOLT.read_register():02X}"
            )

            # Write register
            functional_register_map.LDO1_RUN_VOLT.write_register(
                vldo_code(V_out)
            )

            logger.info(
                f"Target output voltage set as: {V_out:.3f} V"
            )

            for I_LOAD_mA in range(0, 201, 10):

                I_LOAD = I_LOAD_mA / 1000

                smu.transact("set_curr", {"value": -I_LOAD})
                time.sleep(1)

                response = smu.transact("meas_voltage", {})
                VLDO[str(I_LOAD)] = float(response["raw_data"])

                measurement_data.append({
                    "Target_Vout": V_out,
                    "Input_Vin": Input_Vin,
                    "Load_Current": I_LOAD,
                    "Measured_Vout": VLDO[str(I_LOAD)],
                })

                logger.info(
                    f"Load: {I_LOAD} A, "
                    f"Output voltage: {VLDO[str(I_LOAD)]} V"
                )

            smu.transact("set_curr", {"value": 0})

            VNL = VLDO[str(0.0)]
            VFL = VLDO[str(I_LOAD)]

            Load_regulation[str(V_out)] = ((VNL - VFL) / VNL) * 100

            logger.info(
                f"Load regulation for target voltage {V_out:.3f} V "
                f"is {Load_regulation[str(V_out)]:.3f} %"
            )

    finally:
        if controller is not None:
            controller.terminate()

        smu.transact("reset", {})
        ps.transact("output_off", {})
        ps.transact("reset", {})

    context.add("measurement_data", measurement_data)
    context.add("VLDO", VLDO)
    context.add("Load_regulation", Load_regulation)

    logger.info("LDO load regulation hardware test completed.")