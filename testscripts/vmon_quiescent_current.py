import csv
import os
import statistics
import subprocess
import sys

from Instrument_drivers.E3631A_powersupply import Supply_E3631A
from Instrument_drivers.MM_MP730027 import MM_MP730027

from Register_Map import functional_register_map

from pyftdi.i2c import I2cController
import argparse
import time

ps = Supply_E3631A()
mm = MM_MP730027()

Input_Vin = 3.3 #V
V_out = 1 #V
measurement_data = []

IQON_TYP_UA = 17
IQON_MAX_UA = 30 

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

ps.reset()
ps.set_output('P6V', Input_Vin, 0.5) #5V, LIMIT -> 500mA
ps.output_on()
time.sleep(1)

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

print(f"I2C address: 0x{args.address:02X}")

print("Data present before writing the functional registers:\n")

print(f"DEVICE_ID     : 0x{functional_register_map.DEVICE_ID.value:02X}")
print(f"REV_ID        : 0x{functional_register_map.REV_ID.value:02X}")
print(f"SW1_CONFIG2    : 0x{functional_register_map.SW1_CONFIG2.value:02X}")
print(f"SW1_MODE      : 0x{functional_register_map.SW1_MODE.value:02X}")
print(f"SW1_PWRUP     : 0x{functional_register_map.SW1_PWRUP.value:02X}")

try:

    functional_register_map.SW1_CONFIG2.value = 0x09
    functional_register_map.SW1_MODE.value = 0x01
    functional_register_map.SW1_PWRUP.value = 0x01

    #read
    print(f"SW1_RUN_VOLT  : 0x{functional_register_map.SW1_RUN_VOLT.value:02X}")
    #write
    functional_register_map.SW1_RUN_VOLT.value = vsw1_code(V_out)
    time.sleep(1)

    # enable the SW1 voltage monitor
    functional_register_map.VMONEN1.value = 0x01
    time.sleep(1)

    mm.reset()
    time.sleep(2)

    mm.meas_curr()
    time.sleep(2)

    IVMONON_uA = (float(mm.meas_curr()))*1e6

    # disable the SW1 voltage monitor
    functional_register_map.VMONEN1.value = 0x00
    time.sleep(1)

    mm.reset()
    time.sleep(2)

    mm.meas_curr()
    time.sleep(2)

    IVMONOFF_uA = (float(mm.meas_curr()))*1e6

    IVMONQC_uA = (IVMONON_uA - IVMONOFF_uA)

    measurement_data.append({
        "Input_Vin": Input_Vin,
        "Target_Vout": V_out,
        "VMON_ON_Current_uA": IVMONON_uA,
        "VMON_OFF_Current_uA": IVMONOFF_uA,
        "IQON_uA": IVMONQC_uA
    })

    print(f"VIN current, VMON on : {IVMONON_uA:.3f} uA")
    print(f"VIN current, VMON off: {IVMONOFF_uA:.3f} uA")
    print(f"\nVMON block quiescent current IQON = {IVMONQC_uA:.3f} uA")
    print(f"Datasheet: typ {IQON_TYP_UA} uA, max {IQON_MAX_UA} uA -> "
            f"{'PASS' if IVMONQC_uA <= IQON_MAX_UA else 'FAIL'}\n")


finally:
    controller.terminate()
    ps.output_off()
    ps.reset()
    mm.reset()

os.makedirs("results", exist_ok=True)


with open("results/vmon_quiescent_current_raw.csv", "w", newline="") as file:

    fieldnames = [
        "Input_Vin",
        "Target_Vout",
        "VMON_ON_Current_uA",
        "VMON_OFF_Current_uA",
        "IQON_uA",
    ]

    writer = csv.DictWriter(file, fieldnames=fieldnames)

    writer.writeheader()
    writer.writerows(measurement_data)

print("Raw measurements saved successfully.")

print("\nHardware test completed.")
print("Starting post-processing...\n")

post_process_script = os.path.join(
    os.path.dirname(__file__),
    "post_process_vmon_quiescent_current.py"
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
else:
    print("No valid measurement - CSV and post-processing skipped.")

    print("\nExiting.\n")