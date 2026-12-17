
import time
from pyftdi.i2c import I2cController
import functional_register_map


# Controller object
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


def init(context, harness, logger):

    global controller

    target_volt = [0.5, 1, 1.5]
    Vout = {}
    Iout = {}
    Vin = {}
    Iin = {}
    efficiency = {}
    measurement_data = []

    Input_Vin = 5.0

    ps = harness.instrument_adapters["power_supply"]
    smu = harness.instrument_adapters["source_meter"]

    # Power supply initialization
    ps.transact("reset", {})
    ps.transact(
        "set_output",
        {
            "channel": "P6V",
            "voltage": Input_Vin,
            "current": 1.5
        }
    )
    ps.transact("output_on", {})
    time.sleep(1)

    # Source meter initialization
    smu.transact("reset", {})
    smu.transact("select_curr_func", {})
    smu.transact("compliance_volt", {"compliance": 3.5})
    smu.transact("source_curr_autorange", {"state": True})
    smu.transact("select_volt_measurement", {})
    smu.transact("sense_volt_autorange", {"state": True})
    smu.transact("sense_4W", {})
    smu.transact("set_curr", {"current": 0})
    smu.transact("on_off_output", {"state": True})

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

    functional_register_map.SW1_CONFIG2.write_register(0x09)
    functional_register_map.SW1_MODE.write_register(0x01)
    functional_register_map.SW1_PWRUP.write_register(0x01)

    context.add("target_volt", target_volt)
    context.add("Vout", Vout)
    context.add("Iout", Iout)
    context.add("Vin", Vin)
    context.add("Iin", Iin)
    context.add("efficiency", efficiency)
    context.add("measurement_data", measurement_data)
    context.add("Input_Vin", Input_Vin)


def measurement_and_cleanup(context, harness, logger):

    global controller

    ps = harness.instrument_adapters["power_supply"]
    mm = harness.instrument_adapters["multi_meter"]
    smu = harness.instrument_adapters["source_meter"]

    target_volt = context.get("target_volt")
    Vout = context.get("Vout")
    Iout = context.get("Iout")
    Vin = context.get("Vin")
    Iin = context.get("Iin")
    efficiency = context.get("efficiency")
    measurement_data = context.get("measurement_data")

    try:

        for V_out in target_volt:

            # Use string keys consistently throughout the dictionaries
            Vin[str(V_out)] = {}
            Iin[str(V_out)] = {}
            Vout[str(V_out)] = {}
            Iout[str(V_out)] = {}
            efficiency[str(V_out)] = {}

            # Read register
            logger.info(
                f"SW1_RUN_VOLT: "
                f"0x{functional_register_map.SW1_RUN_VOLT.read_register():02X}"
            )

            # Write register
            functional_register_map.SW1_RUN_VOLT.write_register(
                vsw1_code(V_out)
            )

            time.sleep(1)

            for I_LOAD_mA in range(100, 1001, 100):

                I_LOAD = I_LOAD_mA / 1000

                smu.transact("set_curr", {"current": -I_LOAD})
                time.sleep(1)

                Vin[str(V_out)][str(I_LOAD)] = (
                    mm.transact("meas_volt", {})["raw_data"]
                )

                Iin[str(V_out)][str(I_LOAD)] = (
                    ps.transact(
                        "meas_curr",
                        {"channel": "P6V"}
                    )["raw_data"]
                )

                Vout[str(V_out)][str(I_LOAD)] = float(
                    smu.transact("meas_voltage", {})["raw_data"]
                )

                Iout[str(V_out)][str(I_LOAD)] = I_LOAD

                efficiency[str(V_out)][str(I_LOAD)] = (
                    (
                        Vout[str(V_out)][str(I_LOAD)]
                        * Iout[str(V_out)][str(I_LOAD)]
                    )
                    /
                    (
                        Vin[str(V_out)][str(I_LOAD)]
                        * Iin[str(V_out)][str(I_LOAD)]
                    )
                ) * 100

                measurement_data.append({
                    "Target_Vout": V_out,
                    "Input_Vin": Vin[str(V_out)][str(I_LOAD)],
                    "Input_Iin": Iin[str(V_out)][str(I_LOAD)],
                    "Measured_Vout": Vout[str(V_out)][str(I_LOAD)],
                    "Iout": Iout[str(V_out)][str(I_LOAD)],
                    "Efficiency": efficiency[str(V_out)][str(I_LOAD)]
                })

                logger.info(
                    f"Input voltage at {V_out} V target and "
                    f"{I_LOAD} A load: {Vin[str(V_out)][str(I_LOAD)]} V"
                )
                logger.info(
                    f"Input current at {V_out} V target and "
                    f"{I_LOAD} A load: {Iin[str(V_out)][str(I_LOAD)]} A"
                )
                logger.info(
                    f"Output voltage at {V_out} V target and "
                    f"{I_LOAD} A load: {Vout[str(V_out)][str(I_LOAD)]} V"
                )
                logger.info(
                    f"Output current at {V_out} V target and "
                    f"{I_LOAD} A load: {Iout[str(V_out)][str(I_LOAD)]} A"
                )
                logger.info(
                    f"Efficiency in PWM mode: "
                    f"{efficiency[str(V_out)][str(I_LOAD)]:.3f} %"
                )

    finally:

        if controller is not None:
            controller.terminate()

        ps.transact("output_off", {})
        ps.transact("reset", {})
        smu.transact("reset", {})
        mm.transact("reset", {})

    context.add("Vout", Vout)
    context.add("Iout", Iout)
    context.add("Vin", Vin)
    context.add("Iin", Iin)
    context.add("efficiency", efficiency)
    context.add("measurement_data", measurement_data)

    logger.info("Buck efficiency hardware test completed.")
