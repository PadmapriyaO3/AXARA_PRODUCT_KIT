import csv
import os
import subprocess
import sys
import time
 
import pyvisa
 
from Instrument_drivers.E3631A_powersupply import Supply_E3631A
from Instrument_drivers.SourceMeter_2461 import SMU_2461
from Instrument_drivers.MX034_scope import MX034SCOPE
 
from Register_Map import functional_register_map
 
from pyftdi.i2c import I2cController
import argparse
import time
 
ps = Supply_E3631A()
scope = MX034SCOPE()
smu = SMU_2461()
 
TRIG_MARGIN_V = 0.005           # trigger level = Vout before the step +/- this (V)
TRIG_TIMEOUT_S = 10           # give up if the scope has not triggered after this long
 
target_volt = [1.8, 2.5, 3]
measurement_data = []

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
 
def arm_scope(v_ref, slope):
 
    scope.write(f"CHAN1:OFFSet {v_ref}")          
    scope.set_trigger(1, slope)                   # source C1, edge trigger, slope
    scope.write("TRIGger:MODE NORMal")            # trigger only on a real edge (no free-run)
 
    if slope == "POSitive":
        scope.write("TRIGger:EVENt1:EDGE:SLOPe EITHer")
        margin = TRIG_MARGIN_V
    else:
        scope.write("TRIGger:EVENt1:EDGE:SLOPe EITHer")
        margin = -TRIG_MARGIN_V

    scope.write(f"TRIGger:EVENt1:LEVel1:VALue {v_ref + margin}")
 
    scope.write("SINGle")                         # arm single acquisition
    time.sleep(0.5)                              

def wait_for_trigger(timeout_s=TRIG_TIMEOUT_S):
 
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
ps.set_output('P6V', Input_Vin, 0.2) #5V, LIMIT -> 200mA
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
print(f"LDO1_RUN_VOLT  : 0x{functional_register_map.LDO1_RUN_VOLT.value:02X}")
print(f"LDO1_PWRUP      : 0x{functional_register_map.LDO1_PWRUP.value:02X}")

functional_register_map.LDO1_PWRUP.value = 0x01
functional_register_map.LDO1_CONFIG2.value = 0x82
print()
 
try:
    for V_out in target_volt:
 
        #read
        print(f"LDO1_RUN_VOLT  : 0x{functional_register_map.LDO1_RUN_VOLT.value:02X}")
        #write
        functional_register_map.LDO1_RUN_VOLT.value = vldo_code(V_out)
        time.sleep(1)
 
        print(f"\nTarget output voltage set as: {V_out:.3f} V\n")

        i_A1 = 0.01 #A
        i_A2 = 0.1 #A
 
        smu.set_curr(-i_A1)
        time.sleep(1)
 
        #load increases from -0.01A to -0.1A
 
        scope.reset()
        scope.configure_channel(1,True,"DC","B20",0.1)
        scope.configure_timebase(0.00005)
 
        scope.write("ACQuire:TYPE SAMPle")
        time.sleep(1)
 
        # Arm scope BEFORE load change
        v_ref = float(smu.meas_voltage())
        # arm_scope(v_ref, "NEGative")  

        scope.write(f"CHAN1:OFFSet {v_ref}")          
        scope.set_trigger(1, "NEGative")              # source C1, edge trigger, slope
        scope.write("TRIGger:MODE NORMal")            # trigger only on a real edge (no free-run)

        scope.write(f"TRIGger:EVENt1:LEVel1:VALue {v_ref - TRIG_MARGIN_V}")
    
        scope.write("SINGle")                         # arm single acquisition
        time.sleep(0.5)  
 
        smu.set_curr(-i_A2)
 
        # Wait for the acquisition to complete, then measure
        triggered = wait_for_trigger()
 
        VLDO = float(smu.meas_voltage())
 
        if not triggered:
            print(f"Undershoot measurement: scope did not trigger at load {i_A2:.3f} A - point skipped\n")
        else:
            UNSHT = scope.get_undershoot_voltage(1)
 
            measurement_data.append({
            "Target_Vout": V_out,
            "Input_Vin": Input_Vin,
            "Load_Current": i_A2,
            "Measured_Vout": VLDO,
            "Undershoot voltage": UNSHT
            })
               
            print(f'The undershoot at target voltage {V_out:.3f} V upon transition from load {i_A1:.3f} A to {i_A2:.3f} A is: {UNSHT:.4f} mV\n')

        smu.set_curr(0)
        time.sleep(2)
 
finally:
        controller.terminate()
        smu.on_off_output(False)
        ps.output_off()
        ps.reset()
        smu.reset()    
        scope.reset()
        scope.close()    

os.makedirs("results", exist_ok=True)
 
with open("results/ldo_transient_load_response_raw.csv", "w", newline="") as file:
 
    fieldnames = [
        "Target_Vout",
        "Input_Vin",
        "Load_Current",
        "Measured_Vout",
        "Undershoot voltage"
    ]
 
    writer = csv.DictWriter(file, fieldnames=fieldnames)
 
    writer.writeheader()
    writer.writerows(measurement_data)
 
print("Raw measurements saved successfully.")
 
print("\nHardware test completed.")
print("Starting post-processing...\n")
 
post_process_script = os.path.join(
    os.path.dirname(__file__),
    "post_process_ldo_transient_load_response.py"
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
