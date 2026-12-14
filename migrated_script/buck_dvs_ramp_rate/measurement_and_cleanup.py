import os
import time
import pyvisa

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

def arm_scope(scope, v_ref, slope, TRIG_MARGIN_V):

    scope.write(f"CHAN1:OFFSet {v_ref}")
    scope.set_trigger(1, slope)
    scope.write("TRIGger:MODE NORMal")

    margin = (
        TRIG_MARGIN_V
        if slope == "POSitive"
        else -TRIG_MARGIN_V
    )

    scope.write(
        f"TRIGger:EVENt1:LEVel1:VALue {v_ref + margin}"
    )

    scope.write("SINGle")
    time.sleep(0.5)

def wait_for_trigger(scope, timeout_s=10):

    old_timeout = scope.scope.timeout
    scope.scope.timeout = int(timeout_s * 1000)

    try:
        scope.scope.query("*OPC?")
        return True

    except pyvisa.VisaIOError:
        scope.write("STOP")
        scope.scope.clear()
        return False

    finally:
        scope.scope.timeout = old_timeout

def measurement_and_cleanup(context, harness, logger):

    ps = harness.instrument_adapters["power_supply"].driver
    mm = harness.instrument_adapters["multi_meter"].driver
    scope = harness.instrument_adapters["oscilloscope"].driver

    target_volt = context.get("target_volt")
    V_start = context.get("V_start")
    Input_Vin = context.get("Input_Vin")
    TRIG_MARGIN_V = context.get("TRIG_MARGIN_V")
    measurement_data = context.get("measurement_data")

    ramp_list = {
        "7.8": 0x00,
        "15.6": 0x01,
        "3.9": 0x02,
        "1.95": 0x03
    }

    results_dir = os.environ.get(
        "AXARA_RESULTS_DIR",
        r"C:\Axa\Results"
    )

    captures_dir = os.path.join(results_dir, "captures")
    os.makedirs(captures_dir, exist_ok=True)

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

        functional_register_map.SW1_CONFIG2.write_register(0x08)
        functional_register_map.SW1_MODE.write_register(0x01)
        functional_register_map.SW1_PWRUP.write_register(0x01)

        for V_out in target_volt:

            for ramp, ramp_code in ramp_list.items():

                # Read SW1_RUN_VOLT
                logger.info(
                    f"SW1_RUN_VOLT  : 0x{functional_register_map.SW1_RUN_VOLT.read_register():02X}"
                )

                # Set initial output voltage
                functional_register_map.SW1_RUN_VOLT.write_register(
                    vsw1_code(V_start)
                )

                time.sleep(1)

                logger.info(
                    f"Initial output voltage set as: {V_start:.3f} V"
                )

                # Set DVS ramp rate
                functional_register_map.SW_RAMP.write_register(
                    ramp_code
                )

                logger.info(
                    f"Buck DVS ramp rate set as: {ramp} mV/us"
                )

                # Configure oscilloscope
                scope.reset()
                scope.configure_channel(1, True, "DC", "B20", 1)
                scope.configure_timebase(0.0001)

                scope.write("ACQuire:TYPE SAMPle")
                time.sleep(1)

                # Arm scope
                v_ref = float(mm.meas_volt())
                arm_scope(scope, v_ref, "POSitive", TRIG_MARGIN_V)

                # Set target output voltage
                functional_register_map.SW1_RUN_VOLT.write_register(
                    vsw1_code(V_out)
                )

                time.sleep(1)

                logger.info(
                    f"Target output voltage set as: {V_out:.3f} V"
                )

                # Wait for acquisition to complete
                triggered = wait_for_trigger(scope)

                if not triggered:
                    logger.info("WARNING: scope did not trigger")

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
                        scope.scope.query(
                            "MEASurement1:RESult:ACTual?"
                        )
                    )

                    # Measure final HIGH voltage
                    scope.write("MEASurement1:MAIN HIGH")

                    time.sleep(0.5)

                    vfinal = float(
                        scope.scope.query(
                            "MEASurement1:RESult:ACTual?"
                        )
                    )

                    delta_v = vfinal - V_start

                    actual_ramp_rate = (
                        0.8 * delta_v * 1000
                    ) / (rise_time_s * 1e6)

                    logger.info(
                        f"Measured rise time: {rise_time_s * 1e6:.2f} us"
                    )

                    logger.info(
                        f"Actual ramp rate: {actual_ramp_rate:.3f} mV/us"
                    )

                    logger.info(
                        f"final VOUT: {vfinal:.4f} V"
                    )

                    # Capture oscilloscope screenshot
                    scope.write("HCOPy:DEVice:LANGuage PNG")

                    screenshot = scope.scope.query_binary_values(
                        "HCOPy:DATA?",
                        datatype="B",
                        container=bytes
                    )

                    filename = (
                        f"buck_dvs_ramp_{ramp}mVus_{V_out:.2f}V.png"
                    )

                    filepath = os.path.join(
                        captures_dir,
                        filename
                    )

                    with open(filepath, "wb") as file:
                        file.write(screenshot)

                    logger.info(
                        f"Oscilloscope screenshot saved: {filepath}"
                    )

                    measurement_data.append({
                        "Target_Vout": V_out,
                        "Input_Vin": Input_Vin,
                        "Ramp_Setting": float(ramp),
                        "Measured_Vout": vfinal,
                        "Ramp rate": actual_ramp_rate
                    })

    finally:
        controller.terminate()
        ps.output_off()
        ps.reset()
        mm.reset()
        scope.reset()
        scope.close()

        logger.info("Hardware cleanup completed.")

    context.add("measurement_data", measurement_data)
    context.add("results_dir", results_dir)

    logger.info("Buck DVS ramp-rate measurement completed.")
