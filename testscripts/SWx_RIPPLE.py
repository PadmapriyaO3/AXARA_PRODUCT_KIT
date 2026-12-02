import csv
import os
import subprocess
import sys

from Instrument_drivers.E3631A_powersupply import Supply_E3631A
from Instrument_drivers.MM_34461A import MM_34461A
from Instrument_drivers.MX034_scope import MX034SCOPE

from Register_Map import functional_register_map

from pyftdi.i2c import I2cController
import argparse
import time

ps = Supply_E3631A()
mm = MM_34461A()
scope = MX034SCOPE()

target_volt = [0.5, 1, 1.5, 2, 2.5, 3.3]
ripple_v = {}
ripple_mV = {}
VBUCK = {}
measurement_data = []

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

Input_Vin = 5.5 #V

ps.reset()
ps.set_output('P6V', Input_Vin, 0.5) #5.5V, LIMIT -> 500mA
ps.output_on()
time.sleep(1)

mm.reset()

scope.reset()
scope.configure_channel(1,True,"AC","B20",0.010)
scope.configure_timebase(0.0000005)
scope.configure_acquisition()
scope.set_trigger()
scope.configure_measurement(1)

parser = argparse.ArgumentParser()
parser.add_argument("--address", type=lambda x: int(x, 0), default=0x08)
parser.add_argument("--url", default="ftdi://ftdi:232h/1")
args = parser.parse_args()

controller = I2cController()
controller.configure(args.url, frequency=100_000) #SCL=100KHz
port = controller.get_port(args.address)

gpio = controller.get_gpio()

# D4 = bit 4, configure as output
gpio.set_direction(0x10, 0x10)
# PWRON high
gpio.write(0x10)    

# Assign the port to the global variable _port, which is used by
# functional_register_map.py for I2C read/write operations via properties.
functional_register_map._port = port

print(f"\nI2C address: 0x{args.address:02X}")

print("\nData present before writing the functional registers:\n")

print(f"DEVICE_ID     : 0x{functional_register_map.DEVICE_ID.value:02X}")
print(f"REV_ID        : 0x{functional_register_map.REV_ID.value:02X}")
print(f"SW1_CONFIG2    : 0x{functional_register_map.SW1_CONFIG2.value:02X}")
print(f"SW1_MODE      : 0x{functional_register_map.SW1_MODE.value:02X}")
print(f"SW1_PWRUP     : 0x{functional_register_map.SW1_PWRUP.value:02X}\n")

functional_register_map.SW1_CONFIG2.value = 0x09
functional_register_map.SW1_MODE.value = 0x01
functional_register_map.SW1_PWRUP.value = 0x01
print()  

#os.makedirs("results", exist_ok=True)
os.makedirs("results/captures", exist_ok=True)

try:
    for V_out in target_volt:
        #read
        print(f"SW1_RUN_VOLT  : 0x{functional_register_map.SW1_RUN_VOLT.value:02X}")
        #write
        functional_register_map.SW1_RUN_VOLT.value = vsw1_code(V_out)
        time.sleep(1)

        print(f"\nTarget output voltage set as: {V_out:.3f} V")

        VBUCK[V_out] = float(mm.meas_volt())

        ripple_v[V_out] = scope.run_and_measure()
        ripple_mV[V_out] = ripple_v[V_out] * 1000.0

        print(f"Measured output ripple: {ripple_mV[V_out]:.3f} mV pp\n")

        scope.write("SYSTem:DISPlay:UPDate ON")
        scope.write("HCOPy:DEVice:LANGuage PNG")

        # Retrieve screenshot as binary data
        screenshot = scope.scope.query_binary_values(
            "HCOPy:DATA?",
            datatype="B",
            container=bytes
        )

        filename = f"Ripple_{V_out:.2f}V.png"
        filepath = f"results/captures/{filename}"

        with open(filepath, "wb") as file:
            file.write(screenshot)

        print(f"Oscilloscope screenshot saved: {filepath}\n")

        measurement_data.append({
        "Target_Vout": V_out,
        "Input_Vin" : Input_Vin,
        "Measured output Voltage": VBUCK[V_out],
        "Measured output ripple": ripple_mV[V_out]
        })  


finally:
    controller.terminate()
    ps.output_off()
    ps.reset()
    mm.reset()
    scope.close()

with open("results/SWx_ripple_raw.csv", "w", newline="") as file:

    fieldnames = [
    "Target_Vout",
    "Input_Vin",
    "Measured output Voltage",
    "Measured output ripple"
    ]

    writer = csv.DictWriter(file, fieldnames=fieldnames)

    writer.writeheader()
    writer.writerows(measurement_data)

print("\nRaw measurements saved successfully.")

print("\nHardware test completed.")
print("\nStarting post-processing...\n")

post_process_script = os.path.join(
    os.path.dirname(__file__),
    "post_process_SWx_ripple.py"
)

try:
    subprocess.run(
        [sys.executable, post_process_script],
        check=True
    )

    print("\nPost-processing completed successfully.")

except subprocess.CalledProcessError as e:
    print(f"\nPost-processing failed. Error code: {e.returncode}")

except Exception as e:
    print(f"\nError executing post-processing: {e}")
print("\nExiting.\n")