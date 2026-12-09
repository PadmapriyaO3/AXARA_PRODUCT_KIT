
import time

from pyftdi.i2c import I2cController
from Register_Map import functional_register_map


TRIG_MARGIN_V = 0.005
TRIG_TIMEOUT_S = 10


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


def arm_scope(scope, v_ref, slope):

    scope.transact({
        "write": {
            "cmd": f"CHAN1:OFFSet {v_ref}"
        }
    })

    scope.transact({
        "set_trigger": {
            "channel": 1,
            "slope": slope
        }
    })

    scope.transact({
        "write": {
            "cmd": "TRIGger:MODE NORMal"
        }
    })

    margin = (
        TRIG_MARGIN_V
        if slope == "POSitive"
        else -TRIG_MARGIN_V
    )

    scope.transact({
        "write": {
            "cmd": f"TRIGger:EVENt1:LEVel1:VALue {v_ref + margin}"
        }
    })

    scope.transact({
        "write": {
            "cmd": "SINGle"
        }
    })

    time.sleep(0.5)


def measurement_and_cleanup(context, harness, logger):

    ps = harness.instrument_adapters["power_supply"]
    scope = harness.instrument_adapters["scope"]
    smu = harness.instrument_adapters["source_meter"]

    Input_Vin = context.get("Input_Vin")
    target_volt = context.get("target_volt")

    VBUCK = {}
    OVSHT_list = {}
    UNSHT_list = {}
    measurement_data = []

    controller = None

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

        # Assign I2C port to functional register map
        functional_register_map._port = port

        logger.info(f"I2C address: 0x{address:02X}")

        # Read register values before writing
        logger.info(
            f"DEVICE_ID     : "
            f"0x{functional_register_map.DEVICE_ID.read_register():02X}"
        )
        logger.info(
            f"REV_ID        : "
            f"0x{functional_register_map.REV_ID.read_register():02X}"
        )
        logger.info(
            f"SW1_MODE      : "
            f"0x{functional_register_map.SW1_MODE.read_register():02X}"
        )
        logger.info(
            f"SW1_CONFIG2   : "
            f"0x{functional_register_map.SW1_CONFIG2.read_register():02X}"
        )
        logger.info(
            f"SW1_PWRUP     : "
            f"0x{functional_register_map.SW1_PWRUP.read_register():02X}"
        )

        # Configure functional registers
        functional_register_map.SW1_CONFIG2.write_register(0x09)
        functional_register_map.SW1_MODE.write_register(0x01)
        functional_register_map.SW1_PWRUP.write_register(0x01)

        for V_out in target_volt:

            # Read register
            logger.info(
                f"SW1_RUN_VOLT : "
                f"0x{functional_register_map.SW1_RUN_VOLT.read_register():02X}"
            )

            # Write target voltage code
            functional_register_map.SW1_RUN_VOLT.write_register(vsw1_code(V_out))
            time.sleep(1)

            logger.info(
                f"Target output voltage set as: {V_out:.3f} V"
            )

            i_A1 = 0.2

            smu.transact({"set_curr": {"value": -i_A1}})
            time.sleep(1)

            i_A2 = 1

            # ---------------------------------
            # Undershoot: load increases
            # from -0.2 A to -1 A
            # ---------------------------------

            scope.transact({"reset": {}})

            scope.transact({
                "configure_channel": {
                    "channel": 1,
                    "state": True,
                    "coupling": "DC",
                    "bandwidth": "B20",
                    "scale": 0.1
                }
            })

            scope.transact({
                "configure_timebase": {
                    "scale": 0.00005
                }
            })

            scope.transact({
                "write": {
                    "cmd": "ACQuire:TYPE SAMPle"
                }
            })

            time.sleep(1)

            # Arm scope before load change
            v_ref = float(
                smu.transact({"meas_voltage": {}})["raw_data"]
            )

            arm_scope(scope, v_ref, "NEGative")

            smu.transact({"set_curr": {"value": -i_A2}})

            # Wait for acquisition to complete
            triggered = scope.transact({
                "wait_for_trigger": {
                    "timeout_s": TRIG_TIMEOUT_S
                }
            })

            VBUCK = float(
                smu.transact({"meas_voltage": {}})["raw_data"]
            )

            if not triggered:
                logger.info(
                    f"Undershoot measurement: scope did not trigger "
                    f"at load {i_A2:.3f} A - point skipped."
                )
            else:
                UNSHT = scope.transact({
                    "get_undershoot_voltage": {
                        "slot": 1
                    }
                })

                #UNSHT_list[V_out] = UNSHT

                measurement_data.append({
                    "Target_Vout": V_out,
                    "Input_Vin": Input_Vin,
                    "Load_Current": i_A2,
                    "Measured_Vout": VBUCK,
                    "Undershoot voltage": UNSHT,
                    "Overshoot voltage": ""
                })

                logger.info(
                    f"The undershoot voltage upon transition from "
                    f"load {i_A1:.3f} A to {i_A2:.3f} A is: "
                    f"{UNSHT:.4f} mV"
                )

            # ---------------------------------
            # Overshoot: load decreases
            # from -1 A to -0.2 A
            # ---------------------------------

            scope.transact({"reset": {}})

            scope.transact({
                "configure_channel": {
                    "channel": 1,
                    "state": True,
                    "coupling": "DC",
                    "bandwidth": "B20",
                    "scale": 0.1
                }
            })

            scope.transact({
                "configure_timebase": {
                    "scale": 0.00005
                }
            })

            scope.transact({
                "write": {
                    "cmd": "ACQuire:TYPE SAMPle"
                }
            })

            time.sleep(1)

            # Arm scope before load change
            v_ref = float(
                smu.transact({"meas_voltage": {}})["raw_data"]
            )

            arm_scope(scope, v_ref, "POSitive")

            smu.transact({"set_curr": {"value": i_A1}})

            # Wait for acquisition to complete
            triggered = scope.transact({
                "wait_for_trigger": {
                    "timeout_s": TRIG_TIMEOUT_S
                }
            })

            VBUCK = float(
                smu.transact({"meas_voltage": {}})["raw_data"]
            )

            if not triggered:
                logger.info(
                    f"Overshoot measurement: scope did not trigger "
                    f"at load {i_A1:.3f} A - point skipped."
                )
            else:
                OVSHT = scope.transact({
                    "get_overshoot_voltage": {
                        "slot": 1
                    }
                })

                #OVSHT_list[V_out] = OVSHT

                measurement_data.append({
                    "Target_Vout": V_out,
                    "Input_Vin": Input_Vin,
                    "Load_Current": i_A1,
                    "Measured_Vout": VBUCK,
                    "Undershoot voltage": "",
                    "Overshoot voltage": OVSHT
                })

                logger.info(
                    f"The overshoot voltage upon transition from "
                    f"load {i_A2:.3f} A to {i_A1:.3f} A is: "
                    f"{OVSHT:.4f} mV"
                )

        # Store results for the post-processing step
        context.add("VBUCK", VBUCK)
        context.add("OVSHT_list", OVSHT_list)
        context.add("UNSHT_list", UNSHT_list)
        context.add("measurement_data", measurement_data)

        logger.info("Hardware test completed.")

    finally:
        if controller is not None:
            controller.terminate()

        smu.transact({"on_off_output": {"state": False}})
        ps.transact({"output_off": {}})
        ps.transact({"reset": {}})
        smu.transact({"reset": {}})
        scope.transact({"reset": {}})
        scope.transact({"close": {}})

        logger.info("Hardware cleanup completed.")
