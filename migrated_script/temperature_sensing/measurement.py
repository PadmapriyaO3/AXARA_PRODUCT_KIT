import time

from pyftdi.i2c import I2cController
import functional_register_map

#1. disable amux by writing amux_en = 0 and ensure PGOOD block is enabled. If PGOOD goes high
#   buck is enabled, PGOOD block is enabled.
#2. enable amux by writing amux_en = 1 and write amux_sel to test TEMP_IC and High Imp.
#   high impedance mode allow an external signal to drive the AMUX node.
#   TEMP IC can be tested by varying the temp and measuring the voltage variation.

# PGOOD pin voltage:
# High Imp: 3.22V
# Temp_IC: 1.34V
# PGOOD: 3.21V

#While doing the test, to check AMUX working as TEMP_IC or high imp, J13 should be in 1-2.


def measurement_and_cleanup(context, harness, logger):

    ps = harness.instrument_adapters["power_supply"].driver
    mm = harness.instrument_adapters["multi_meter"].driver
    ts = harness.instrument_adapters["temperature_controller"].driver

    measurement_data = context.get("measurement_data")
    V24_C = context.get("V24_C")
    TCOF = context.get("TCOF")

    controller = I2cController()

    try:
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

        # Assign the port to the global variable _port
        functional_register_map._port = port

        logger.info("I2C address: 0x08")
        logger.info("Data present before writing the functional registers:")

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

        # Switch to remote mode
        ts.remote()
        ts.set_zone(1)  # normal temperature zone

        for temp in [24, 30]:

            ts.set_temperature(temp)
            ts.flow_on()

            if ts.wait_until_at_temp():

                # Read temperatures
                logger.info(f"Air temp: {ts.get_air_temp()}")
                logger.info(f"DUT temp: {ts.get_dut_temp()}")
                logger.info(f"Control temp: {ts.get_temp()}")

                functional_register_map.AMUX.write_register(0x37)  # TEMP_IC

                mm.reset()
                time.sleep(2)

                amux_out_temp_ic = float(mm.meas_volt())

                logger.info(
                    f"AMUX output voltage in TEMP_IC mode "
                    f"at {temp}: {amux_out_temp_ic:.3f} V"
                )

                expected_V = V24_C + TCOF * (temp - 24)

                TSENSE_ACC = (
                    (amux_out_temp_ic - expected_V) / expected_V
                ) * 100

                measurement_data.append({
                    "Temp": temp,
                    "expected_V": expected_V,
                    "amux_out_temp_ic": amux_out_temp_ic,
                    "TSENSE_ACC": TSENSE_ACC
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

    logger.info("Measurement and cleanup step completed.")