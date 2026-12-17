import csv
import os
import subprocess
import sys

from Instrument_drivers.E3631A_powersupply import Supply_E3631A
from Instrument_drivers.MM_MP730027 import MM_MP730027
from Instrument_drivers.SourceMeter_2461 import SMU_2461

from Register_Map import functional_register_map

from pyftdi.i2c import I2cController
import argparse
import time

ps = Supply_E3631A()
mm = MM_MP730027()
smu = SMU_2461()

target_volt = [0.5, 1, 1.5]
Vout = {}
Iout = {}
Vin = {}
Iin = {}
efficiency = {}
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
ps.set_output('P6V', Input_Vin, 1.5) #5V, LIMIT -> 1500mA
ps.output_on()
time.sleep(1)

smu.reset()
smu.select_curr_func()  
smu.compliance_volt(3.5)
smu.source_curr_autorange(True)   
smu.select_volt_measurement()      
smu.sense_volt_autorange(True)
smu.sense_4W()
smu.set_curr(0)
smu.on_off_output(True) 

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

try:
    for V_out in target_volt:

            Vin[V_out] = {}
            Iin[V_out] = {}
            Vout[V_out] = {}
            Iout[V_out] = {}
            efficiency[V_out] = {}
            
            #read
            print(f"SW1_RUN_VOLT  : 0x{functional_register_map.SW1_RUN_VOLT.value:02X}")
            #write
            functional_register_map.SW1_RUN_VOLT.value = vsw1_code(V_out)
            time.sleep(1)

            for I_LOAD_mA in range(100,1001,100):

                I_LOAD = I_LOAD_mA/1000       
                smu.set_curr(-I_LOAD)
                time.sleep(1)

                Vin[V_out][I_LOAD] = mm.meas_volt()
                Iin[V_out][I_LOAD] = ps.meas_curr("P6V")

                Vout[V_out][I_LOAD] = float(smu.meas_voltage())
                Iout[V_out][I_LOAD] = I_LOAD

                efficiency[V_out][I_LOAD] = ((Vout[V_out][I_LOAD]*Iout[V_out][I_LOAD])/(Vin[V_out][I_LOAD]*Iin[V_out][I_LOAD]))*100

                measurement_data.append({
                    "Target_Vout": V_out,
                    "Input_Vin": Vin[V_out][I_LOAD],
                    "Input_Iin": Iin[V_out][I_LOAD],
                    "Measured_Vout": Vout[V_out][I_LOAD],
                    "Iout": Iout[V_out][I_LOAD],
                    "Efficiency": efficiency[V_out][I_LOAD]
                })

                print(f"\ninput voltage at {V_out} V target and {I_LOAD} A load is: {Vin[V_out][I_LOAD]} V")
                print(f"input current at {V_out} V target and {I_LOAD} A load is: {Iin[V_out][I_LOAD]} A")    
                print(f"output voltage at {V_out} V target and {I_LOAD} A load is: {Vout[V_out][I_LOAD]} V")
                print(f"output current at {V_out} V target and {I_LOAD} A load is: {Iout[V_out][I_LOAD]} A")
                print(f"efficiency % in PWM mode: {efficiency[V_out][I_LOAD]:.3f} %\n")

finally:
    controller.terminate()
    ps.output_off()
    ps.reset()
    smu.reset()
    mm.reset()

os.makedirs("results", exist_ok=True)

with open("results/efficiency_buck_raw.csv", "w", newline="") as file:

    fieldnames = [
        "Target_Vout",
        "Input_Vin",
        "Input_Iin",
        "Measured_Vout",
        "Iout",
        "Efficiency"
    ]

    writer = csv.DictWriter(file, fieldnames=fieldnames)

    writer.writeheader()
    writer.writerows(measurement_data)

print("\nRaw measurements saved successfully.")

print("\nHardware test completed.\n")
print("Starting post-processing...\n")

post_process_script = os.path.join(
    os.path.dirname(__file__),
    "post_process_efficiency_buck.py"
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