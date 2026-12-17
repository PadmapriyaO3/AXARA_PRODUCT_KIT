import time

def init(context, harness):
    ps = harness.instrument_adapters["power_supply"].driver

    Input_Vin = 5.5
    V_out = 3.3
    measurement_data = []

    ps.reset()
    ps.set_output("P6V", Input_Vin, 0.2)
    ps.output_on()

    time.sleep(1)

    context.add("Input_Vin", Input_Vin)
    context.add("V_out", V_out)
    context.add("measurement_data", measurement_data)




