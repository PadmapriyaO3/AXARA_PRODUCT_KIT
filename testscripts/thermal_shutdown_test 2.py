import csv
import os
import subprocess
import sys

from Instrument_drivers.E3631A_powersupply import Supply_E3631A
from Instrument_drivers.MM_34461A import MM_34461A
from Instrument_drivers.Thermo_TST_TS560 import TS560

from Register_Map import functional_register_map

from pyftdi.i2c import I2cController
import argparse
import time

ps = Supply_E3631A()
mm = MM_34461A()
ts = TS560()

measurement_data = []
amux_out_temp_ic = {}

Input_Vin = 5.0 #5V

V24_C = 1.375 #V
TCOF = -3.72 #mV/C

mm.reset()

parser = argparse.ArgumentParser()
parser.add_argument("--address", type=lambda x: int(x, 0), default=0x08)
parser.add_argument("--url", default="ftdi://ftdi:232h/1")
args = parser.parse_args()

controller = I2cController()
controller.configure(args.url, frequency=100_000)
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
print(f"AMUX          : 0x{functional_register_map.AMUX.value:02X}")

try:

    functional_register_map.AMUX.value = 0x37 #TEMP_IC

    # Switch to remote mode
    ts.remote()
    ts.set_zone(1)  # normal temperature zone

    # for temp in [-40,24,125,155,165,175]:
    for temp in [24,30]:
        ts.set_temperature(temp)
        ts.flow_on()

        if(ts.wait_until_at_temp()):

            print("DUT temp :", ts.get_dut_temp())

            print(f"STATE AT TEMP: {temp:.3f} is 0x{functional_register_map.STATE.value:02X}")
            #expected state is fail safe

            print(f"HARDFAULT_FLAGS AT TEMP: {temp:.3f} is 0x{functional_register_map.HARDFAULT_FLAGS.value:02X}")

            TSD_FAIL_flag = functional_register_map.HARDFAULT_FLAGS.value & 0x01

            if ( TSD_FAIL_flag == 1):
                 print("shutdown occured due to TSD event")
                 break

            amux_out_temp_ic[temp] = float(mm.meas_volt())
            print(f"AMUX output voltage in TEMP_IC mode at {temp}: {amux_out_temp_ic:.3f}\n")

            expected_V = V24_C + TCOF*(temp-24)

            TSENSE_ACC = (amux_out_temp_ic - expected_V)/expected_V * 100

            measurement_data.append({
            "Temp": temp,
            "expected_V": expected_V,
            "amux_out_temp_ic": amux_out_temp_ic,            
            "TSENSE_ACC": TSENSE_ACC,
            "state": functional_register_map.STATE.value,
            "TSD_FAIL_flag": TSD_FAIL_flag
            })

        else:
             print("Temp not reached")
            
finally:
        ts.flow_off()
        ts.local()
                  
        controller.terminate()   
        ps.output_off()
        ps.reset()
        mm.reset()
  
os.makedirs("results", exist_ok=True)

with open("results/thermal_shutdown_test_raw.csv", "w", newline="") as file:

    fieldnames = [
            "Temp",
            "expected_V",
            "amux_out_temp_ic",            
            "TSENSE_ACC",
            "state",
            "TSD_FAIL_flag"
    ]

    writer = csv.DictWriter(file, fieldnames=fieldnames)

    writer.writeheader()
    writer.writerows(measurement_data)

print("Raw measurements saved successfully.")

print("\nHardware test completed.")
print("\nStarting post-processing...\n")

post_process_script = os.path.join(
    os.path.dirname(__file__),
    "post_process_thermal_shutdown_test.py"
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
