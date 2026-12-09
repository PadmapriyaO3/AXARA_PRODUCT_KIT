import os
import time
import pyvisa

from pathlib import Path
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


def wait_for_trigger(scope, timeout_s=8):
    old_timeout = scope.scope.timeout
    scope.scope.timeout = int(timeout_s * 1000)

    try:
        scope.scope.query("*OPC?")
        return True

    except pyvisa.VisaIOError:
        scope.scope.clear()
        scope.write("STOP")
        return False

    finally:
        scope.scope.timeout = old_timeout


def measurement_and_cleanup(context, harness, logger):

    ps = harness.instrument_adapters["power_supply"].driver
    scope = harness.instrument_adapters["oscilloscope"].driver

    Input_Vin = context.get("Input_Vin")
    V_out = context.get("V_out")
    measurement_data = context.get("measurement_data")

    address = 0x08
    url = "ftdi://ftdi:232h/1"

    controller = None

    try:
        controller = I2cController()
        controller.configure(url, frequency=100_000)
        port = controller.get_port(address)

        gpio = controller.get_gpio()

        # D4 = bit 4, configure as output
        gpio.set_direction(0x10, 0x10)

        # PWRON high
        gpio.write(0x10)

        # Assign the port to the register map
        functional_register_map._port = port

        logger.info(f"I2C address: 0x{address:02X}")

        logger.info("Data present before writing the functional registers:")

        logger.info(
            f"DEVICE_ID: 0x{functional_register_map.DEVICE_ID.read_register():02x}"
        )
        logger.info(
            f"REV_ID: 0x{functional_register_map.REV_ID.read_register():02x}"
        )
        logger.info(
            f"LDO1_PWRUP: 0x{functional_register_map.LDO1_PWRUP.read_register():02x}"
        )
        logger.info(
            f"LDO1_CONFIG2: 0x{functional_register_map.LDO1_CONFIG2.read_register():02x}"
        )

        scope.write(":SYSTem:PRESet")

        time.sleep(2)

        scope.write("SYSTem:DISPlay:UPDate ON")
        scope.write("CHANnel1:SCALe 0.8")
        scope.write("CHANnel1:OFFSet 0")
        scope.write("TRIGger:EVENt1:SOURce C1")
        scope.write("TRIGger:EVENt1:TYPE EDGE")
        scope.write("TRIGger:EVENt1:EDGE:SLOPe POSitive")

        # Trigger threshold: 5% of target VOUT

        trigger_level = 0.5 * V_out

        scope.write(f"TRIGger:EVENt1:LEVel1 {trigger_level}")

        # Normal trigger mode

        scope.write("TRIGger:MODE NORMal")
        scope.write("TIMebase:SCALe 600E-6")
        scope.write("TIMebase:HORizontal:POSition 0")
        scope.write("SINGle")

        time.sleep(0.5)

        # read
        logger.info(f"LDO1_RUN_VOLT  : 0x{functional_register_map.LDO1_RUN_VOLT.read_register():02X}")
        # write
        functional_register_map.LDO1_PWRUP.write_register(0x81)  # slow ramp, slot 0
        functional_register_map.LDO1_RUN_VOLT.write_register(vldo_code(V_out))
        functional_register_map.LDO1_CONFIG2.write_register(0x82)

        time.sleep(1)

        # Wait for the acquisition to complete, then measure
        triggered = wait_for_trigger(scope)

        if not triggered:
            logger.info(f"WARNING: scope did not trigger\n")
        else:

            time.sleep(0.3)

            # Configure measurement source
            scope.write("MEASurement1:SOURce C1")

            # Measure rise time
            scope.write("MEASurement1:MAIN RTIMe")
            scope.write("MEASurement1:ENABle ON")

            time.sleep(0.5)

            # Rise time is returned in seconds
            rise_time_s = float(
                scope.scope.query("MEASurement1:RESult:ACTual?")
            )

            tss_us = rise_time_s * 1e6

            # Measure final HIGH voltage
            scope.write("MEASurement1:MAIN HIGH")

            time.sleep(0.5)

            vfinal = float(
                scope.scope.query("MEASurement1:RESult:ACTual?")
            )

            scope.write("HCOPy:DEVice:LANGuage PNG")

            # Retrieve screenshot as binary data
            screenshot = scope.scope.query_binary_values(
                "HCOPy:DATA?",
                datatype="B",
                container=bytes
            )

            results_dir = Path(
                os.environ.get("AXARA_RESULTS_DIR", r"C:\Axa\Results")
            )

            captures_dir = results_dir / "captures"
            captures_dir.mkdir(parents=True, exist_ok=True)

            filename = f"ldo_soft_start_time_{V_out:.2f}V.png"
            filepath = captures_dir / filename

            with open(filepath, "wb") as file:
                file.write(screenshot)

            logger.info(f"Oscilloscope screenshot saved: {filepath}\n")

            measurement_data.append({
                "Target_Vout": V_out,
                "Input_Vin": Input_Vin,
                "Measured_Vout": vfinal,
                "Soft_Start_us": tss_us
            })

            logger.info(f"Soft start time (10 % to 90 %) = {tss_us:.3f} us, final VOUT = {vfinal:.4f} V\n")

    finally:
        if controller is not None:
            controller.terminate()

        ps.output_off()
        ps.reset()
        scope.reset()
        scope.close()