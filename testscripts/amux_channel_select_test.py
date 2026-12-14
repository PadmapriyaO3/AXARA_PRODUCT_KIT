#PGOOD
#HIGHIMP
#TEMP

#1. disable amux by writing amux_en = 0 and ensure PGOOD block is enabled. If PGOOD goes high
#   buck is enabled, PGOOD block is enabled.
#2. enable amux by writing amux_en = 1 and write amux_sel to test TEMP_IC and High Imp.
#   high impedance mode allow an external signal to drive the AMUX node. 
#   TEMP IC can be tested by varying the temp and measuring the voltage variation.

# PGOOD pin voltage:
# High Imp: 3.22V
# Temp_IC: 1.34V
# PGOOD: 3.21V

#While doing the test, to check PGOOD mode working, J13 should be in 2-3.
#While doing the test, to check AMUX working as TEMP_IC or high imp, J13 should be in 1-2.

import csv
import os
import subprocess
import sys

from Instrument_drivers.E3631A_powersupply import Supply_E3631A
from Instrument_drivers.MM_MP730027 import MM_MP730027
from Instrument_drivers.Thermo_TST_TS560 import TS560

from Register_Map import functional_register_map

from pyftdi.i2c import I2cController
import argparse
import time

ps = Supply_E3631A()
mm = MM_MP730027()
ts = TS560()

measurement_data = []

Input_Vin = 5.0 #5V

ps.reset()
ps.set_output('P6V', Input_Vin, 0.2) #5V, LIMIT -> 200mA
ps.output_on()
time.sleep(1)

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
    for temp in [25]:

        # Switch to remote mode
        ts.remote()
        # Example: go to ambient, lower head, start flow
        ts.set_zone(1)                 # normal temperature zone
        ts.set_temperature(temp)
        #ts.head_lock()
        #ts.head_down()
        ts.flow_on()

        if(ts.wait_until_at_temp()):

            # Read temperatures
            print("Air temp :", ts.get_air_temp())
            print("DUT temp :", ts.get_dut_temp())
            print("Control temp:", ts.get_temp())
            
            functional_register_map.AMUX.value = 0x20 #high imp
            mm.reset()
            time.sleep(2)
            amux_out_high_imp = float(mm.meas_volt())
            print(f"AMUX output voltage in high impedance mode at {temp}C: {amux_out_high_imp:.3f}V\n")

            functional_register_map.AMUX.value = 0x37 #TEMP_IC
            mm.reset()
            time.sleep(2)
            amux_out_temp_ic = float(mm.meas_volt())
            print(f"AMUX output voltage in TEMP_IC mode at {temp}C: {amux_out_temp_ic:.3f}V\n")

            measurement_data.append({
            "Temp": temp,
            "amux_out_high_imp": amux_out_high_imp,
            "amux_out_temp_ic": amux_out_temp_ic
            })

        else:
             print("Temp not reached")
            
finally:
        ts.flow_off()
        #ts.head_unlock()
        #ts.head_up()
        ts.local()
                  
        controller.terminate()   
        ps.output_off()
        ps.reset()
        mm.reset()
  
os.makedirs("results", exist_ok=True)

with open("results/amux_channel_select_test_raw.csv", "w", newline="") as file:

    fieldnames = [
        "Temp",
        "amux_out_high_imp",
        "amux_out_temp_ic"
    ]

    writer = csv.DictWriter(file, fieldnames=fieldnames)

    writer.writeheader()
    writer.writerows(measurement_data)

print("Raw measurements saved successfully.")

print("\nHardware test completed.")
print("\nStarting post-processing...\n")

post_process_script = os.path.join(
    os.path.dirname(__file__),
    "post_process_amux_channel_select_test.py"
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