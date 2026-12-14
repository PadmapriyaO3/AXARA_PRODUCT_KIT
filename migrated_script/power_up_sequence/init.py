import time

def init(context, harness, logger):

    ps = harness.instrument_adapters["power_supply"].driver

    Input_Vin = 5.5
    V_out = 0.5

    SW1_SLOT_CODE = 0x02
    SW2_SLOT_CODE = 0x3F

    SEQ_TBASE_CODE = 0x03
    TBASE_MS = {0: 0.1, 1: 0.25, 2: 0.5, 3: 1.0}

    PWRON_TRIG_V = 1.65
    TRIG_TIMEOUT_S = 10

    MIN_RAIL_V = 0.25
    OFF_FRACTION = 0.9

    measurement_data = []

    ps.reset()
    ps.set_output('P6V', Input_Vin, 0.5)
    ps.output_on()
    time.sleep(1)

    context.add("Input_Vin", Input_Vin)
    context.add("V_out", V_out)
    context.add("SW1_SLOT_CODE", SW1_SLOT_CODE)
    context.add("SW2_SLOT_CODE", SW2_SLOT_CODE)
    context.add("SEQ_TBASE_CODE", SEQ_TBASE_CODE)
    context.add("TBASE_MS", TBASE_MS)
    context.add("PWRON_TRIG_V", PWRON_TRIG_V)
    context.add("TRIG_TIMEOUT_S", TRIG_TIMEOUT_S)
    context.add("MIN_RAIL_V", MIN_RAIL_V)
    context.add("OFF_FRACTION", OFF_FRACTION)
    context.add("measurement_data", measurement_data)

    logger.info("Power-up sequence test initialization completed.")