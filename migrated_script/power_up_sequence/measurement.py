import time
import pyvisa
import numpy as np

from pyftdi.i2c import I2cController
import functional_register_map

# Method: SW1 and SW2 are given different slots (SWx_SEQ) and run in PWM.
# PWRON is then pulled low and the scope records both rails and PWRON.
# The power-down sequencer uses the same SWx_SEQ slots in REVERSE order, so
# the rail with the higher slot should turn off first.

# Connections:
#   E3631A P6V -> VIN
#   Scope CH1  -> SW1 output
#   Scope CH2  -> SW2 output
#   Scope CH3  -> PWRON (FT232H D4)

# SWx_SEQ: 0x00 = off, 0x01 = slot 0, 0x02 = slot 1, ... 0x3F = slot 62
# PWRUP_CTRL[1:0]: 00=100us, 01=250us, 10=500us, 11=1000us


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

    raise SystemExit(f"{volts} V is not supported by the SWx_RUN_VOLT")


def arm_scope(scope, channel, level_v, slope):
    """Edge trigger on channel, NORMAL mode, arm ONE acquisition."""

    scope.set_trigger(channel, slope)
    scope.write("TRIGger:MODE NORMal")
    scope.write(f"TRIGger:EVENt1:LEVel1:VALue {level_v}")
    scope.write("SINGle")
    time.sleep(0.5)


def wait_for_trigger(scope, timeout_s=10):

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


def fetch_channel(scope, ch):
    """Return time axis and voltage values of a channel from the stopped acquisition."""

    old_timeout = scope.scope.timeout
    scope.scope.timeout = 30000

    try:
        header = scope.scope.query(
            f"CHANnel{ch}:DATA:HEADer?"
        ).strip().split(",")

        xstart, xstop, npts = (
            float(header[0]),
            float(header[1]),
            int(float(header[2]))
        )

        scope.write("FORMat:BORDer LSBFirst")

        values = np.array(
            scope.scope.query_binary_values(
                f"FORMat REAL,32;CHANnel{ch}:DATA:VALues?",
                datatype="f",
                is_big_endian=False,
                container=list
            )
        )

    finally:
        scope.scope.timeout = old_timeout

    if len(values) != npts:
        raise RuntimeError(
            f"CH{ch}: expected {npts} samples, got {len(values)}"
        )

    t = xstart + np.arange(npts) * (xstop - xstart) / (npts - 1)

    return t, values


def smooth(v):
    """Light moving average to suppress switching ripple."""

    n = max(1, len(v) // 2000)

    if n == 1:
        return v

    return np.convolve(v, np.ones(n) / n, mode="same")


def first_falling_crossing(t, v, level, t_min=-np.inf):
    """First falling crossing of level after t_min (linear interpolation)."""

    idx = np.where(
        (v[:-1] > level) &
        (v[1:] <= level) &
        (t[:-1] >= t_min)
    )[0]

    if len(idx) == 0:
        return None

    i = idx[0]

    return (
        t[i] +
        (level - v[i]) *
        (t[i + 1] - t[i]) /
        (v[i + 1] - v[i])
    )


def pwron_fall_time(t, pwron):
    """PWRON falling edge: crossing of its own mid-level closest to t = 0."""

    mid = (
        np.percentile(pwron, 95) +
        np.percentile(pwron, 5)
    ) / 2

    idx = np.where(
        (pwron[:-1] > mid) &
        (pwron[1:] <= mid)
    )[0]

    if len(idx) == 0:
        return None

    edges = [
        t[i] +
        (mid - pwron[i]) *
        (t[i + 1] - t[i]) /
        (pwron[i + 1] - pwron[i])
        for i in idx
    ]

    return min(edges, key=abs)


def rail_off_time(t, v, t0, MIN_RAIL_V, OFF_FRACTION):
    """Time in seconds, relative to t0, at which the rail drops below OFF_FRACTION."""

    v = smooth(v)

    v_init = float(
        np.median(v[:max(10, len(v) // 10)])
    )

    if v_init < MIN_RAIL_V:
        return None, v_init

    te = first_falling_crossing(
        t,
        v,
        OFF_FRACTION * v_init,
        t_min=t0 - 1e-4
    )

    if te is None:
        return None, v_init

    return te - t0, v_init


def measurement_and_cleanup(context, harness, logger):

    ps = harness.instrument_adapters["power_supply"].driver
    scope = harness.instrument_adapters["oscilloscope"].driver

    Input_Vin = context.get("Input_Vin")
    V_out = context.get("V_out")

    SW1_SLOT_CODE = context.get("SW1_SLOT_CODE")
    SW2_SLOT_CODE = context.get("SW2_SLOT_CODE")

    SEQ_TBASE_CODE = context.get("SEQ_TBASE_CODE")
    TBASE_MS = context.get("TBASE_MS")

    PWRON_TRIG_V = context.get("PWRON_TRIG_V")
    TRIG_TIMEOUT_S = context.get("TRIG_TIMEOUT_S")

    MIN_RAIL_V = context.get("MIN_RAIL_V")
    OFF_FRACTION = context.get("OFF_FRACTION")

    measurement_data = context.get("measurement_data")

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
        time.sleep(1)

        # Assign the port to the global variable _port
        functional_register_map._port = port

        logger.info("I2C address: 0x08")
        logger.info("Data present before writing the functional registers:")

        logger.info(
            f"DEVICE_ID : 0x{functional_register_map.DEVICE_ID.read_register():02X}"
        )
        logger.info(
            f"REV_ID : 0x{functional_register_map.REV_ID.read_register():02X}"
        )
        logger.info(
            f"PWRUP_CTRL : 0x{functional_register_map.PWRUP_CTRL.read_register():02X}"
        )
        logger.info(
            f"SW1_MODE : 0x{functional_register_map.SW1_MODE.read_register():02X}"
        )
        logger.info(
            f"SW1_PWRUP : 0x{functional_register_map.SW1_PWRUP.read_register():02X}"
        )
        logger.info(
            f"SW2_MODE : 0x{functional_register_map.SW2_MODE.read_register():02X}"
        )
        logger.info(
            f"SW2_PWRUP : 0x{functional_register_map.SW2_PWRUP.read_register():02X}"
        )

        functional_register_map.PWRUP_CTRL.write_register(0x03)
        functional_register_map.SW1_PWRUP.write_register(SW1_SLOT_CODE)
        functional_register_map.SW2_PWRUP.write_register(SW2_SLOT_CODE)

        functional_register_map.SW1_MODE.write_register(0x01)
        functional_register_map.SW2_MODE.write_register(0x01)

        functional_register_map.SW1_RUN_VOLT.write_register(
            vsw1_code(V_out)
        )
        functional_register_map.SW2_RUN_VOLT.write_register(
            vsw1_code(V_out)
        )

        time.sleep(1)

        scope.reset()
        scope.configure_channel(1, True, "DC", "B20", 0.2)  # SW1
        scope.configure_channel(2, True, "DC", "B20", 0.2)  # SW2
        scope.configure_channel(3, True, "DC", "B20", 1)    # PWRON
        scope.configure_timebase(20e-3)
        scope.write("ACQuire:TYPE SAMPle")

        time.sleep(1)

        # Arm BEFORE pulling PWRON low, then start the power-down
        arm_scope(scope, 3, PWRON_TRIG_V, "NEGative")

        gpio.write(0x00)  # PWRON low -> power-down sequence

        if not wait_for_trigger(scope, TRIG_TIMEOUT_S):

            logger.warning(
                "Scope did not trigger (PWRON did not fall) - no result"
            )

        else:
            t, sw1 = fetch_channel(scope, 1)
            _, sw2 = fetch_channel(scope, 2)
            _, pwron = fetch_channel(scope, 3)

            t0 = pwron_fall_time(t, pwron)

            if t0 is None:

                logger.warning(
                    "PWRON falling edge not found in capture - no result"
                )

            else:
                off1, v1 = rail_off_time(
                    t, sw1, t0, MIN_RAIL_V, OFF_FRACTION
                )

                off2, v2 = rail_off_time(
                    t, sw2, t0, MIN_RAIL_V, OFF_FRACTION
                )

                if off1 is None or off2 is None:

                    logger.warning(
                        f"Could not find turn-off of SW1 (init {v1:.3f} V) "
                        f"and/or SW2 (init {v2:.3f} V); rail not on, "
                        f"or no fall within the window"
                    )

                else:
                    off1_ms, off2_ms = off1 * 1e3, off2 * 1e3

                    gap_ms = abs(off1_ms - off2_ms)

                    if abs(off1_ms - off2_ms) < 0.05:
                        observed = "simultaneous"
                    else:
                        observed = (
                            "SW1 first"
                            if off1_ms < off2_ms
                            else "SW2 first"
                        )

                    # Reverse order: the higher slot turns off first
                    if SW1_SLOT_CODE == SW2_SLOT_CODE:
                        expected = "simultaneous"
                    else:
                        expected = (
                            "SW1 first"
                            if SW1_SLOT_CODE > SW2_SLOT_CODE
                            else "SW2 first"
                        )

                    tbase_ms = TBASE_MS[SEQ_TBASE_CODE]
                    slot_gap = abs(SW1_SLOT_CODE - SW2_SLOT_CODE)

                    logger.info(
                        f"SW1 turn-off start: {off1_ms:9.3f} ms after PWRON falls"
                    )
                    logger.info(
                        f"SW2 turn-off start: {off2_ms:9.3f} ms after PWRON falls"
                    )
                    logger.info(f"Gap: {gap_ms:9.3f} ms")
                    logger.info(f"Expected order: {expected}")
                    logger.info(
                        f"Observed order: {observed} -> "
                        f"{'PASS' if observed == expected else 'FAIL'}"
                    )
                    logger.info(
                        f"Slot gap x time base = {slot_gap} x "
                        f"{tbase_ms} ms = {slot_gap * tbase_ms:.3f} ms"
                    )

                    measurement_data.append({
                        "Input_Vin": Input_Vin,
                        "SW1_Slot_Code": f"0x{SW1_SLOT_CODE:02X}",
                        "SW2_Slot_Code": f"0x{SW2_SLOT_CODE:02X}",
                        "SEQ_TBASE_ms": tbase_ms,
                        "SW1_Off_ms": off1_ms,
                        "SW2_Off_ms": off2_ms,
                        "Gap_ms": gap_ms,
                        "Expected_Order": expected,
                        "Observed_Order": observed
                    })

    finally:
        controller.terminate()
        ps.output_off()
        ps.reset()
        scope.reset()
        scope.close()

    context.add("measurement_data", measurement_data)

    logger.info("Power-up sequence measurement completed.")