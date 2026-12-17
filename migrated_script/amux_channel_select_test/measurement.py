import time

from pyftdi.i2c import I2cController
import functional_register_map


def measurement_and_cleanup(context, harness, logger):

    ps = harness.instrument_adapters["power_supply"].driver
    mm = harness.instrument_adapters["multi_meter"].driver
    ts = harness.instrument_adapters["temperature_controller"].driver

    measurement_data = context.get("measurement_data")

    controller = I2cController()
    controller.configure("ftdi://ftdi:232h/1", frequency=100_000)
    port = controller.get_port(0x08)

    gpio = controller.get_gpio()

    # D4 = bit 4, configure as output
    gpio.set_direction(0x10, 0x10)

    # PWRON high
    gpio.write(0x10)

    # Assign the port to the global variable _port
    functional_register_map._port = port

    logger.info("I2C address: 0x08")

    logger.info("Data present before writing the functional registers:")
    logger.info(
        f"DEVICE_ID : 0x{functional_register_map.DEVICE_ID.read_register():02X}"
    )
    logger.info(
        f"REV_ID    : 0x{functional_register_map.REV_ID.read_register():02X}"
    )
    logger.info(
        f"AMUX      : 0x{functional_register_map.AMUX.read_register():02X}"
    )

    try:
        for temp in [25]:

            # Switch to remote mode
            ts.remote()
            # Example: go to ambient, lower head, start flow
            ts.set_zone(1)  # normal temperature zone
            ts.set_temperature(temp)
            # ts.head_lock()
            # ts.head_down()
            ts.flow_on()

            if ts.wait_until_at_temp():

                # Read temperatures
                logger.info(f"Air temp: {ts.get_air_temp()}")
                logger.info(f"DUT temp: {ts.get_dut_temp()}")
                logger.info(f"Control temp: {ts.get_temp()}")

                # High impedance mode
                functional_register_map.AMUX.write_register(0x20)

                mm.reset()
                time.sleep(2)

                amux_out_high_imp = float(mm.meas_volt())

                logger.info(
                    f"AMUX output voltage in high impedance mode "
                    f"at {temp}C: {amux_out_high_imp:.3f}V"
                )

                # TEMP_IC mode
                functional_register_map.AMUX.write_register(0x37)

                mm.reset()
                time.sleep(2)

                amux_out_temp_ic = float(mm.meas_volt())

                logger.info(
                    f"AMUX output voltage in TEMP_IC mode "
                    f"at {temp}C: {amux_out_temp_ic:.3f}V"
                )

                measurement_data.append({
                    "Temp": temp,
                    "amux_out_high_imp": amux_out_high_imp,
                    "amux_out_temp_ic": amux_out_temp_ic
                })

            else:
                logger.warning("Temp not reached")

    finally:
        ts.flow_off()
        # ts.head_unlock()
        # ts.head_up()
        ts.local()

        controller.terminate()
        ps.output_off()
        ps.reset()
        mm.reset()

    context.add("measurement_data", measurement_data)

    logger.info("AMUX channel select measurements completed.")