
import time


def init(context, harness):
    ps = harness.instrument_adapters["power_supply"].driver

    Input_Vin = 5.0
    target_volt = [0.5, 1, 1.5, 2]

    out_volt_acc = {}
    VBUCK = {}
    measurement_data = []

    ps.reset()
    ps.set_output("P6V", Input_Vin, 0.5)
    ps.output_on()

    time.sleep(1)

    context.add("Input_Vin", Input_Vin)
    context.add("target_volt", target_volt)
    context.add("out_volt_acc", out_volt_acc)
    context.add("VBUCK", VBUCK)
    context.add("measurement_data", measurement_data)
