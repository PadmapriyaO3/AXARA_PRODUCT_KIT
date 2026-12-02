
import time

from pyftdi.i2c import I2cController
import functional_register_map


controller: I2cController | None = None

TARGET_VOLT = [0.5, 1, 1.5, 2, 2.5, 3.3]
Input_Vin = 5.5

I2C_ADDRESS = 0x08
FTDI_URL = "ftdi://ftdi:232h/1"


def vsw1_code(volts):

    # 0.5 V special code
    if abs(volts - 0.5) < 1e-6:
        return 0x00

    # 0.6 V to 1.35 V: 6.25 mV steps
    if 0.6 <= volts <= 1.35:
        return round((volts - 0.6) / 0.00625) + 1

    # 1.45 V special code
    if abs(volts - 1.45) < 1e-6:
        return 0x7D

    # 1.5 V special code
    if abs(volts - 1.5) < 1e-6:
        return 0x7F

    # 1.8 V to 2.5 V: 12.5 mV steps
    if 1.8 <= volts <= 2.5:
        return 0x80 + round((volts - 1.8) / 0.0125)

    # 2.6 V special code
    if abs(volts - 2.6) < 1e-6:
        return 0xBB

    # 2.8 V to 3.3 V: 25 mV steps
    if 2.8 <= volts <= 3.3:
        return 0xC0 + round((volts - 2.8) / 0.025)

    raise ValueError(
        f"{volts} V is not supported by the SWx_RUN_VOLT register."
    )


def init(context, harness, logger):
    global controller

    ps = harness.instrument_adapters["power_supply"]
    smu = harness.instrument_adapters["source_meter"]

    # Configure power supply
    ps.transact("reset", {})
    ps.transact(
        "set_output",
        {
            "channel": "P6V",
            "voltage": Input_Vin,
            "current": 1.2
        }
    )
    ps.transact("output_on", {})

    time.sleep(1)

    # Configure source meter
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
    controller.configure("ftdi://ftdi:232h/1", frequency=100_000)

    port = controller.get_port(0x08)

    gpio = controller.get_gpio()

    # D4 = bit 4, configure as output
    gpio.set_direction(0x10, 0x10)

    # PWRON high
    gpio.write(0x10)

    # Assign I2C port to the register map
    functional_register_map._port = port

    logger.info("I2C address: 0x08")

    # Read register values before configuration
    logger.info("Register values before configuration:")

    logger.info(
        f"DEVICE_ID: 0x{functional_register_map.DEVICE_ID.read_register():02X}"
    )
    logger.info(
        f"REV_ID: 0x{functional_register_map.REV_ID.read_register():02X}"
    )
    logger.info(
        f"SW1_MODE: 0x{functional_register_map.SW1_MODE.read_register():02X}"
    )
    logger.info(
        f"SW1_CONFIG2: 0x{functional_register_map.SW1_CONFIG2.read_register():02X}"
    )
    logger.info(
        f"SW1_PWRUP: 0x{functional_register_map.SW1_PWRUP.read_register():02X}"
    )

    # Configure functional registers
    functional_register_map.SW1_CONFIG2.write_regster(0x09)
    functional_register_map.SW1_MODE.write_register(0x01)
    functional_register_map.SW1_PWRUP.write_register(0x01)

    # Initialize sequence data
    context.add("target_volt", TARGET_VOLT)
    context.add("Input_Vin", Input_Vin)
    context.add("measurement_data", [])
    context.add("VBUCK", {})
    context.add("Load_regulation", {})

    logger.info("Buck load regulation hardware initialization completed.")


def measurement_and_cleanup(context, harness, logger):
    global controller

    ps = harness.instrument_adapters["power_supply"]
    smu = harness.instrument_adapters["source_meter"]

    target_volt = context.get("target_volt")
    Input_Vin = context.get("Input_Vin")

    measurement_data = context.get("measurement_data")
    VBUCK = context.get("VBUCK")
    Load_regulation = context.get("Load_regulation")

    try:
        for V_out in target_volt:

            # Read current SW1_RUN_VOLT register value
            current_code = functional_register_map.SW1_RUN_VOLT.value

            logger.info(
                f"SW1_RUN_VOLT before writing: 0x{current_code:02X}"
            )

            # Set target output voltage
            functional_register_map.SW1_RUN_VOLT.value = vsw1_code(V_out)

            logger.info(
                f"Target output voltage set to {V_out:.3f} V"
            )

            # Sweep load current from 0 mA to 1000 mA
            for I_LOAD_mA in range(0, 1001, 100):

                I_LOAD = I_LOAD_mA / 1000

                # Apply negative current to the source meter
                smu.transact(
                    "set_curr",
                    {"current": -I_LOAD}
                )

                time.sleep(1)

                response = smu.transact("meas_voltage", {})
                VBUCK[str(I_LOAD)] = float(response["raw_data"])

                measurement_data.append({
                    "Target_Vout": V_out,
                    "Input_Vin": Input_Vin,
                    "Load_Current": I_LOAD,
                    "Measured_Vout": VBUCK[str(I_LOAD)]
                })

                logger.info(
                    f"Load: {I_LOAD} A | "
                    f"Output voltage: {VBUCK[str(I_LOAD)]} V"
                )

            # Return source current to zero after each target voltage
            smu.transact("set_curr", {"value": 0})

            VNL = VBUCK[0]
            VFL = VBUCK[str(I_LOAD)]
            Load_regulation[str(V_out)] = ((VNL - VFL) / VNL) * 100

            logger.info(
                f"Load regulation for {V_out:.3f} V: "
                f"{Load_regulation[str(V_out)]:.3f} %"
            )

    finally:
        # Hardware cleanup
        smu.transact("reset", {})
        ps.transact("output_off", {})
        ps.transact("reset", {})
        if controller is not None:
            controller.terminate()

    # Store updated results in sequence context
    context.add("measurement_data", measurement_data)
    context.add("VBUCK", VBUCK)
    context.add("Load_regulation", Load_regulation)

    logger.info("Buck load regulation hardware test completed.")
