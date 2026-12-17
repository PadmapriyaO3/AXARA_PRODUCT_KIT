from pyftdi.i2c import I2cController
import functional_register_map


def measurement_and_cleanup(context, harness, logger):

    ps = harness.instrument_adapters["power_supply"].driver
    mm = harness.instrument_adapters["multi_meter"].driver
    ts = harness.instrument_adapters["temperature_controller"].driver

    V24_C = context.get("V24_C")
    TCOF = context.get("TCOF")

    measurement_data = context.get("measurement_data")
    amux_out_temp_ic = context.get("amux_out_temp_ic")

    controller = I2cController()

    try:

        # I2C initialization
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

        # Assign the port to functional_register_map
        functional_register_map._port = port

        logger.info("I2C address: 0x08")

        logger.info(
            "Data present before writing the functional registers:"
        )

        logger.info(
            f"DEVICE_ID : "
            f"0x{functional_register_map.DEVICE_ID.read_register():02X}"
        )

        logger.info(
            f"REV_ID : "
            f"0x{functional_register_map.REV_ID.read_register():02X}"
        )

        logger.info(
            f"AMUX : "
            f"0x{functional_register_map.AMUX.read_register():02X}"
        )

        # Select TEMP_IC mode
        functional_register_map.AMUX.write_register(0x37)

        # Switch to remote mode
        ts.remote()
        ts.set_zone(1)  # Normal temperature zone

        for temp in [24, 30]:

            ts.set_temperature(temp)
            ts.flow_on()

            if ts.wait_until_at_temp():

                logger.info(f"DUT temp: {ts.get_dut_temp()}")

                logger.info(
                    f"STATE AT TEMP: {temp:.3f} is 0x{functional_register_map.STATE.read_register():02X}"
                )

                logger.info(
                    f"HARDFAULT_FLAGS AT TEMP: "
                    f"{temp:.3f} is 0x{functional_register_map.HARDFAULT_FLAGS.read_register():02X}"
                )

                TSD_FAIL_flag = functional_register_map.HARDFAULT_FLAGS.read_register() & 0x01

                if TSD_FAIL_flag == 1:

                    logger.info(
                        "Shutdown occurred due to TSD event"
                    )
                    break

                amux_out_temp_ic[temp] = float(mm.meas_volt())

                logger.info(
                    f"AMUX output voltage in TEMP_IC mode "
                    f"at {temp}: {amux_out_temp_ic[temp]:.3f}"
                )

                expected_V = V24_C + TCOF * (temp - 24)

                TSENSE_ACC = (
                    (amux_out_temp_ic[temp] - expected_V)
                    / expected_V
                ) * 100

                measurement_data.append({
                    "Temp": temp,
                    "expected_V": expected_V,
                    "amux_out_temp_ic": amux_out_temp_ic[temp],
                    "TSENSE_ACC": TSENSE_ACC,
                    "state": functional_register_map.STATE.read_register(),
                    "TSD_FAIL_flag": TSD_FAIL_flag
                })

            else:
                logger.info("Temp not reached")

    finally:

        ts.flow_off()
        ts.local()

        controller.terminate()

        ps.output_off()
        ps.reset()
        mm.reset()

    context.add("measurement_data", measurement_data)
    context.add("amux_out_temp_ic", amux_out_temp_ic)

    logger.info("Measurement and cleanup step completed.")