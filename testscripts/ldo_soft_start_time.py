import csv
import os
import subprocess
import sys
import pyvisa

from Instrument_drivers.E3631A_powersupply import Supply_E3631A
from Instrument_drivers.MX034_scope import MX034SCOPE

from Register_Map import functional_register_map

from pyftdi.i2c import I2cController
import argparse
import time

ps = Supply_E3631A()
scope = MX034SCOPE()

measurement_data = []
vin_list = [3.3, 5.5] #V

def vldo_code(volts):

    # 0.75 V to 1.50 V: 50 mV steps
    if 0.75 <= volts <= 1.50:
        code = round((volts - 0.75) / 0.05)

        if abs(0.75 + code * 0.05 - volts) < 1e-6:
            return code

    # 1.80 V to 3.30 V: 100 mV steps
    if 1.80 <= volts <= 3.30:
        code = 0x10 + round((volts - 1.80) / 0.10)

        if abs(1.80 + (code - 0x10) * 0.10 - volts) < 1e-6:
            return code

    raise ValueError(
        f"{volts} V is not supported by the LDOx voltage configuration."
    )

def wait_for_trigger(timeout_s=8):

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
        
Input_Vin = 5.5 #V

ps.reset()
ps.set_output('P6V', Input_Vin, 0.2) #5.5V, LIMIT -> 200mA
ps.output_on()
time.sleep(1)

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

print(f"I2C address: 0x{args.address:02X}")

print("\nData present before writing the functional registers:\n")

print(f"DEVICE_ID     : 0x{functional_register_map.DEVICE_ID.value:02X}")
print(f"REV_ID        : 0x{functional_register_map.REV_ID.value:02X}")
print(f"LDO1_PWRUP      : 0x{functional_register_map.LDO1_PWRUP.value:02X}")
print(f"LDO1_CONFIG2    : 0x{functional_register_map.LDO1_CONFIG2.value:02X}\n")

try:

    V_out = 3.3

    scope.write(":SYSTem:PRESet")

    time.sleep(2)

    scope.write("SYSTem:DISPlay:UPDate ON")
    scope.write("CHANnel1:SCALe 0.8")
    scope.write("CHANnel1:OFFSet 0")
    scope.write("TRIGger:EVENt1:SOURce C1")
    scope.write("TRIGger:EVENt1:TYPE EDGE")
    scope.write("TRIGger:EVENt1:EDGE:SLOPe POSitive")

    # Trigger threshold: 5% of target VOUT

    trigger_level = 0.5 * V_out

    scope.write(f"TRIGger:EVENt1:LEVel1 {trigger_level}")

    # Normal trigger mode

    scope.write("TRIGger:MODE NORMal")
    scope.write("TIMebase:SCALe 600E-6")
    scope.write("TIMebase:HORizontal:POSition 0")
    scope.write("SINGle")

    time.sleep(0.5)

    #read
    print(f"LDO1_RUN_VOLT  : 0x{functional_register_map.LDO1_RUN_VOLT.value:02X}")
    #write
    functional_register_map.LDO1_PWRUP.value = 0x81 #slow ramp, slot 0
    functional_register_map.LDO1_RUN_VOLT.value = vldo_code(V_out)
    functional_register_map.LDO1_CONFIG2.value = 0x82
    print()

    time.sleep(1)

    # Wait for the acquisition to complete, then measure
    triggered = wait_for_trigger()

    if not triggered:
        print(f"WARNING: scope did not trigger\n")
    else:

        time.sleep(0.3)
        
        # Configure measurement source
        scope.write("MEASurement1:SOURce C1")
        
        # Measure rise time
        scope.write("MEASurement1:MAIN RTIMe")
        scope.write("MEASurement1:ENABle ON")
        
        time.sleep(0.5)
        
        # Rise time is returned in seconds
        rise_time_s = float(
            scope.scope.query("MEASurement1:RESult:ACTual?")
        )
        
        tss_us = rise_time_s * 1e6
        
        # Measure final HIGH voltage
        scope.write("MEASurement1:MAIN HIGH")
        
        time.sleep(0.5)
        
        vfinal = float(
            scope.scope.query("MEASurement1:RESult:ACTual?")
        )

        scope.write("HCOPy:DEVice:LANGuage PNG")

        # Retrieve screenshot as binary data
        screenshot = scope.scope.query_binary_values(
            "HCOPy:DATA?",
            datatype="B",
            container=bytes
        )

        filename = f"ldo_soft_start_time_{V_out:.2f}V.png"
        filepath = f"results/captures/{filename}"

        with open(filepath, "wb") as file:
            file.write(screenshot)

        print(f"Oscilloscope screenshot saved: {filepath}\n")

        measurement_data.append({
            "Target_Vout": V_out,
            "Input_Vin": Input_Vin,
            "Measured_Vout": vfinal,
            "Soft_Start_us": tss_us
        })

        print(f"Soft start time (10 % to 90 %) = {tss_us:.3f} us, final VOUT = {vfinal:.4f} V\n")
        
finally:
    controller.terminate()
    ps.output_off()
    ps.reset()
    scope.reset()
    scope.close()


os.makedirs("results", exist_ok=True)

with open("results/ldo_soft_start_time_raw.csv", "w", newline="") as file:

    fieldnames = [
        "Target_Vout",
        "Input_Vin",
        "Measured_Vout",
        "Soft_Start_us"
    ]

    writer = csv.DictWriter(file, fieldnames=fieldnames)

    writer.writeheader()
    writer.writerows(measurement_data)

print("Raw measurements saved successfully.")

print("\nHardware test completed.")
print("\nStarting post-processing...\n")

post_process_script = os.path.join(
    os.path.dirname(__file__),
    "post_process_ldo_soft_start_time.py"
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



 
