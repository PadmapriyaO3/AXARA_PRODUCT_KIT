import os
import time
from pathlib import Path

from pyftdi.i2c import I2cController
import functional_register_map

# Global controller object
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

    # Get instruments from Harness
    ps = harness.instrument_adapters["power_supply"]
    mm = harness.instrument_adapters["multi_meter"]
    scope = harness.instrument_adapters["oscilloscope"]

    # Initialize FT232H I2C controller
    controller = I2cController()
    controller.configure("ftdi://ftdi:232h/1", frequency=100_000)
    port = controller.get_port(0x08)

    gpio = controller.get_gpio()

    # D4 = bit 4, configure as output
    gpio.set_direction(0x10, 0x10)
    # PWRON high
    gpio.write(0x10)

    # Assign the port to the global variable _port, which is used by
    # functional_register_map.py for I2C read/write operations via properties.
    functional_register_map._port = port

    logger.info(f"I2C address: 0x08")

    logger.info("Data present before writing the functional registers:\n")

    logger.info(f"DEVICE_ID     : 0x{functional_register_map.DEVICE_ID.read_register():02X}")
    logger.info(f"REV_ID        : 0x{functional_register_map.REV_ID.read_register():02X}")
    logger.info(f"SW1_CONFIG2      : 0x{functional_register_map.SW1_CONFIG2.read_register():02X}")
    logger.info(f"SW1_MODE    : 0x{functional_register_map.SW1_MODE.read_register():02X}")
    logger.info(f"SW1_PWRUP    : 0x{functional_register_map.SW1_PWRUP.read_register():02X}")

    functional_register_map.SW1_CONFIG2.write_register(0x09)
    functional_register_map.SW1_MODE.write_register(0x01)
    functional_register_map.SW1_PWRUP.write_register(0x01)

    target_volt = context.get("target_volt")
    ripple_v = context.get("ripple")
    ripple_mV = context.get("ripple_mV")
    Input_Vin = context.get("Input_Vin")
    VBUCK = context.get("VBUCK")
    measurement_data = context.get("measurement_data")

    try:
        for V_out in target_volt:
            # read
            logger.info(f"SW1_RUN_VOLT  : 0x{functional_register_map.SW1_RUN_VOLT.read_register():02X}")
            # write
            functional_register_map.SW1_RUN_VOLT.write_register(vsw1_code(V_out))
            time.sleep(1)

            logger.info(f"\nTarget output voltage set as: {V_out:.3f} V")

            response = mm.transact("meas_volt",{})
            VBUCK[str(V_out)] = float(response["raw_data"])

            ripple_v[str(V_out)] = scope.transact("run_and_measure", {})
            ripple_mV[str(V_out)] = ripple_v[str(V_out)] * 1000.0

            logger.info(f"Measured output ripple: {ripple_mV[str(V_out)]:.3f} mV pp\n")

            screenshot = scope.transact({
                "capture_screenshot": {}
            })

            results_dir = Path(
                os.environ.get(
                    "AXARA_RESULTS_DIR",
                    r"C:\Axa\Results"
                )
            )
            filename = f"Ripple_{V_out:.2f}V.png"
            filepath = f"{results_dir}/captures/{filename}"

            with open(filepath, "wb") as file:
                file.write(screenshot)

            logger.info(f"Oscilloscope screenshot saved: {filepath}\n")

            measurement_data.append({
                "Target_Vout": V_out,
                "Input_Vin": Input_Vin,
                "Measured output Voltage": VBUCK[str(V_out)],
                "Measured output ripple": ripple_mV[str(V_out)]
            })

    finally:
        controller.terminate()
        ps.transact("output_off", {})
        ps.transact("reset", {})
        mm.transact("reset", {})
        scope.transact("close", {})