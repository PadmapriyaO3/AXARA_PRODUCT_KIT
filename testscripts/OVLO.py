import csv
import os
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

vin_list = [3.5, 4.0, 4.5, 5.0, 5.5, 5.9]
VBUCK = {}
target_volt = [0.5, 1, 1.5, 2]
line_regulation = {}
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

Input_Vin = 5.0 #5V

ps.reset()
ps.set_output('P6V', Input_Vin, 0.5) #5V, LIMIT -> 500mA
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

 
functional_register_map._port = port

print(f"\nI2C address: 0x{args.address:02X}")

print("\nData present before writing the functional registers:\n")

print(f"DEVICE_ID     : 0x{functional_register_map.DEVICE_ID.value:02X}")
print(f"REV_ID        : 0x{functional_register_map.REV_ID.value:02X}")
print(f"SW1_CONFIG2   : 0x{functional_register_map.SW1_CONFIG2.value:02X}")
print(f"SW1_MODE      : 0x{functional_register_map.SW1_MODE.value:02X}")
print(f"SW1_PWRUP     : 0x{functional_register_map.SW1_PWRUP.value:02X}\n")
print(f"CTRL1         : 0x{functional_register_map.CTRL1.value:02X}\n")
print(f"INT_STATUS1   : 0x{functional_register_map.INT_STATUS1.value:02X}\n")

functional_register_map.SW1_CONFIG2.value = 0x09
functional_register_map.SW1_MODE.value = 0x01
functional_register_map.SW1_PWRUP.value = 0x01
functional_register_map.CTRL1.value = 0x80 #no shutdown
functional_register_map.CTRL2.value = 0x80 #VIN_OVLO_DBNC=1000us

print()

try:
    for V_out in target_volt:

        #read
        print(f"SW1_RUN_VOLT  : 0x{functional_register_map.SW1_RUN_VOLT.value:02X}")
        #write
        functional_register_map.SW1_RUN_VOLT.value = vsw1_code(V_out)

        print(f"\nTarget output voltage set as: {V_out:.3f} V\n")
        
        for V in vin_list: 

            ps.set_output('P6V', V, 0.1) #V, LIMIT -> 100 mA
            time.sleep(1)
            print(f"Vin set as {V} V")
            print(f"INT_STATUS1 : 0x{functional_register_map.INT_STATUS1.value:02X}")
                
            mm.reset()
            time.sleep(2)
            
            VBUCK[V] = float(mm.meas_volt())

            measurement_data.append({
                "Target_Vout": V_out,
                "Input_Vin": V,
                "Measured_Vout": VBUCK[V]
            })

            print(f"Buck output voltage at V_in: {V:.3f} V is: {VBUCK[V]:.3f} V\n")

            if(functional_register_map.INT_STATUS1.value == 0x11):
                break

        if(functional_register_map.INT_STATUS1.value == 0x11):
            print(f"VIN_OVLO detected at {V} V, VIN_OVLO_I interrupt is raised\n")
            break
        else:
            print(f"VIN_OVLO is not detected\n")

finally:
        controller.terminate()   
        ps.output_off()
        ps.reset()
        mm.reset()
        

