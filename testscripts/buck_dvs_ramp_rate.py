import csv
import os
import subprocess
import sys
import pyvisa

from Instrument_drivers.E3631A_powersupply import Supply_E3631A
from Instrument_drivers.MM_MP730027 import MM_MP730027
from Instrument_drivers.MX034_scope import MX034SCOPE

from Register_Map import functional_register_map

from pyftdi.i2c import I2cController
import argparse
import time

ps = Supply_E3631A()
mm = MM_MP730027()
scope = MX034SCOPE()

target_volt = [2, 2.5, 3.3]
V_start = 0.5 #V
measurement_data = []

TRIG_MARGIN_V = 0.005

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

def arm_scope(v_ref, slope):
 
    scope.write(f"CHAN1:OFFSet {v_ref}")          
    scope.set_trigger(1, slope)                   # source C1, edge trigger, slope
    scope.write("TRIGger:MODE NORMal")            # trigger only on a real edge (no free-run)
 
    margin = TRIG_MARGIN_V if slope == "POSitive" else -TRIG_MARGIN_V
    scope.write(f"TRIGger:EVENt1:LEVel1:VALue {v_ref + margin}")
 
    scope.write("SINGle")                         # arm single acquisition
    time.sleep(0.5)                              
 
def wait_for_trigger(timeout_s=10):
 
    old_timeout = scope.scope.timeout
    scope.scope.timeout = int(timeout_s * 1000)
    try:
        scope.scope.query("*OPC?")
        return True
    except pyvisa.VisaIOError:
        scope.write("STOP")
        scope.scope.clear()
        return False
    finally:
        scope.scope.timeout = old_timeout
        
Input_Vin = 5.5 #5.5V

ps.reset()
ps.set_output('P6V', Input_Vin, 1.2) #5V, LIMIT -> 1200mA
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
print(f"SW1_MODE      : 0x{functional_register_map.SW1_MODE.value:02X}")
print(f"SW1_CONFIG2   : 0x{functional_register_map.SW1_CONFIG2.value:02X}")
print(f"SW1_PWRUP     : 0x{functional_register_map.SW1_PWRUP.value:02X}\n")

functional_register_map.SW1_CONFIG2.value = 0x08
functional_register_map.SW1_MODE.value = 0x01
functional_register_map.SW1_PWRUP.value = 0x01
print()

ramp_list = {"7.8":0x00, "15.6":0x01, "3.9":0x02, "1.95":0x03}

os.makedirs("results", exist_ok=True)
os.makedirs("results/captures", exist_ok=True)

try:
    for V_out in target_volt:

        for ramp, ramp_code in ramp_list.items():

            #read
            print(f"SW1_RUN_VOLT  : 0x{functional_register_map.SW1_RUN_VOLT.value:02X}")
            #write
            functional_register_map.SW1_RUN_VOLT.value = vsw1_code(V_start)
            time.sleep(1)

            print(f"Initial output voltage set as: {V_start:.3f} V\n")

            functional_register_map.SW_RAMP.value = ramp_code
            print(f"Buck DVS ramp rate set as: {ramp} mV/us\n")

            scope.reset()
            scope.configure_channel(1,True,"DC","B20",1)
            scope.configure_timebase(0.0001)
    
            scope.write("ACQuire:TYPE SAMPle")
            time.sleep(1)
    
            # Arm scope 
            v_ref = float(mm.meas_volt())
            arm_scope(v_ref, "POSitive")    

            #write
            functional_register_map.SW1_RUN_VOLT.value = vsw1_code(V_out)
            time.sleep(1)            

            print(f"Target output voltage set as: {V_out:.3f} V\n")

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

                # Measure final HIGH voltage
                scope.write("MEASurement1:MAIN HIGH")
                
                time.sleep(0.5)
                
                vfinal = float(
                    scope.scope.query("MEASurement1:RESult:ACTual?")
                )
                
                delta_v = vfinal - V_start

                actual_ramp_rate = (
                    0.8 * delta_v * 1000
                ) / (rise_time_s * 1e6)

                print(f"Measured rise time: {rise_time_s * 1e6:.2f} us")
                print(f"Actual ramp rate: {actual_ramp_rate:.3f} mV/us")
                print(f"final VOUT: {vfinal:.4f} V")

                scope.write("HCOPy:DEVice:LANGuage PNG")

                # Retrieve screenshot as binary data
                screenshot = scope.scope.query_binary_values(
                    "HCOPy:DATA?",
                    datatype="B",
                    container=bytes
                )

                filename = f"buck_dvs_ramp_{ramp}mVus_{V_out:.2f}V.png"
                filepath = f"results/captures/{filename}"

                with open(filepath, "wb") as file:
                    file.write(screenshot)

                print(f"Oscilloscope screenshot saved: {filepath}\n")

                measurement_data.append({
                    "Target_Vout": V_out,
                    "Input_Vin": Input_Vin,
                    "Ramp_Setting": float(ramp),
                    "Measured_Vout": vfinal,
                    "Ramp rate": actual_ramp_rate
                })


finally:
        controller.terminate()
        ps.output_off()
        ps.reset()
        mm.reset()
        scope.reset()
        scope.close()

with open("results/buck_dvs_ramp_rate_raw.csv", "w", newline="") as file:

    fieldnames = [
        "Target_Vout",
        "Input_Vin",
        "Ramp_Setting",
        "Measured_Vout",
        "Ramp rate"
    ]

    writer = csv.DictWriter(file, fieldnames=fieldnames)

    writer.writeheader()
    writer.writerows(measurement_data)

print("Raw measurements saved successfully.")

print("\nHardware test completed.")
print("Starting post-processing...\n")

post_process_script = os.path.join(
    os.path.dirname(__file__),
    "post_process_buck_dvs_ramp_rate.py"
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