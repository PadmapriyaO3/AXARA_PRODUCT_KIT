import time

import pyvisa
from pyftdi.i2c import I2cController

import functional_register_map


TRIG_MARGIN_V = 0.005
TRIG_TIMEOUT_S = 10

target_volt = [1.8, 2.5, 3]
Input_Vin = 5.5
controller: I2cController | None = None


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


def wait_for_trigger(scope, timeout_s=TRIG_TIMEOUT_S):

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
    smu = harness.instrument_adapters["source_meter"].driver
    scope = harness.instrument_adapters["oscilloscope"].driver

    measurement_data = []

    controller = I2cController()

    try:
        # I2C initialization
        address = 0x08
        url = "ftdi://ftdi:232h/1"

        controller.configure(url, frequency=100_000)
        port = controller.get_port(address)

        gpio = controller.get_gpio()

        # D4 = bit 4, configure as output
        gpio.set_direction(0x10, 0x10)

        # PWRON high
        gpio.write(0x10)

        # Assign I2C port to functional register map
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

        # Write functional registers
        functional_register_map.LDO1_PWRUP.write_register(0x01)
        functional_register_map.LDO1_CONFIG2.write_register(0x82)

        for V_out in target_volt:

            # Read
            logger.info(
                f"LDO1_RUN_VOLT: {functional_register_map.LDO1_RUN_VOLT.read_register()}"
            )

            # Write
            functional_register_map.LDO1_RUN_VOLT.write_register(
                vldo_code(V_out)
            )

            time.sleep(1)

            logger.info(
                f"\nTarget output voltage set as: {V_out:.3f} V\n"
            )

            i_A1 = 0.01  # A
            i_A2 = 0.1  # A

            # Apply initial load current
            smu.set_curr(-i_A1)

            time.sleep(1)

            # Configure oscilloscope
            scope.reset()
            scope.configure_channel(1, True, "DC", "B20", 0.1)
            scope.configure_timebase(0.00005)

            scope.write("ACQuire:TYPE SAMPle")

            time.sleep(1)

            # Read output voltage before load transition
            v_ref = float(smu.meas_voltage())

            # Arm scope before load change
            scope.write(f"CHAN1:OFFSet {v_ref}")
            scope.set_trigger(1, "NEGative")
            scope.write("TRIGger:MODE NORMal")
            scope.write(
                f"TRIGger:EVENt1:LEVel1:VALue "
                f"{v_ref - TRIG_MARGIN_V}"
            )
            scope.write("SINGle")

            time.sleep(0.5)

            # Increase load from -0.01 A to -0.1 A
            smu.set_curr(-i_A2)

            # Wait for acquisition to complete
            triggered = wait_for_trigger(scope, TRIG_TIMEOUT_S)

            # Measure output voltage
            VLDO = float(smu.meas_voltage())

            if not triggered:

                logger.info(f"Undershoot measurement: scope did not trigger at load {i_A2:.3f} A - point skipped\n")

            else:

                UNSHT = scope.get_undershoot_voltage(1)

                measurement_data.append({
                    "Target_Vout": V_out,
                    "Input_Vin": Input_Vin,
                    "Load_Current": i_A2,
                    "Measured_Vout": VLDO,
                    "Undershoot voltage": UNSHT
                })

                logger.info(f'The undershoot at target voltage {V_out:.3f} V upon transition from load {i_A1:.3f} A to {i_A2:.3f} A is: {UNSHT:.4f} mV\n'
                )

            # Reset load current before next target voltage
            smu.set_curr(0)

            time.sleep(2)

    finally:

        # I2C cleanup
        controller.terminate()

        # Instrument cleanup
        smu.on_off_output(False)
        ps.output_off()
        ps.reset()
        smu.reset()
        scope.reset()
        scope.close()

        logger.info("Instrument cleanup completed.")

    # Store measurement results for post-processing
    context.add("measurement_data", measurement_data)

    logger.info(
        "Measurement completed. Total successful measurements: %d",
        len(measurement_data)
    )