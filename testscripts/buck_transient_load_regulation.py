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
TRIG_TIMEOUT_S = 10             # give up if the scope has not triggered after this long
 
target_volt = [0.5, 1]
VBUCK={}
OVSHT_list = {}
UNSHT_list = {}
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
 
 
def arm_scope(v_ref, slope):
 
    scope.write(f"CHAN1:OFFSet {v_ref}")          
    scope.set_trigger(1, slope)                   # source C1, edge trigger, slope
    scope.write("TRIGger:MODE NORMal")            # trigger only on a real edge (no free-run)
 
    margin = TRIG_MARGIN_V if slope == "POSitive" else -TRIG_MARGIN_V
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
ps.set_output('P6V', Input_Vin, 1.2) #5V, LIMIT -> 1200mA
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
print(f"SW1_MODE      : 0x{functional_register_map.SW1_MODE.value:02X}")
print(f"SW1_CONFIG2   : 0x{functional_register_map.SW1_CONFIG2.value:02X}")
print(f"SW1_PWRUP     : 0x{functional_register_map.SW1_PWRUP.value:02X}\n")
 
functional_register_map.SW1_CONFIG2.value = 0x09
functional_register_map.SW1_MODE.value = 0x01
functional_register_map.SW1_PWRUP.value = 0x01
print()
 
try:
    for V_out in target_volt:
 
        #read
        print(f"SW1_RUN_VOLT  : 0x{functional_register_map.SW1_RUN_VOLT.value:02X}")
        #write
        functional_register_map.SW1_RUN_VOLT.value = vsw1_code(V_out)
        time.sleep(1)
 
        print(f"\nTarget output voltage set as: {V_out:.3f} V\n")

        i_A1 = 0.2 #A
 
        smu.set_curr(-i_A1)
        time.sleep(1)
 
        i_A2 = 1 #A
 
        #undershoot -> load increases from -0.2A to -1A
 
        scope.reset()
        scope.configure_channel(1,True,"DC","B20",0.1)
        scope.configure_timebase(0.00005)
 
        scope.write("ACQuire:TYPE SAMPle")
        time.sleep(1)
 
        # Arm scope BEFORE load change
        v_ref = float(smu.meas_voltage())
        arm_scope(v_ref, "NEGative")      # undershoot: Vout dips -> falling edge
 
        smu.set_curr(-i_A2)
 
        # Wait for the acquisition to complete, then measure
        triggered = wait_for_trigger()
 
        VBUCK=float(smu.meas_voltage())
 
        if not triggered:
            print(f"Undershoot measurement: scope did not trigger at load {i_A2:.3f} A - point skipped\n")
        else:
            UNSHT = scope.get_undershoot_voltage(1)
 
            measurement_data.append({
            "Target_Vout": V_out,
            "Input_Vin": Input_Vin,
            "Load_Current": i_A2,
            "Measured_Vout": VBUCK,
            "Undershoot voltage": UNSHT,
            "Overshoot voltage": ""
            })
               
            print(f'The undershoot voltage upon transition from load {i_A1:.3f} A to {i_A2:.3f} A is: {UNSHT:.4f} mV\n')
 
        #overshoot -> load decreases from -1A to -0.2A
 
        scope.reset()
        scope.configure_channel(1,True,"DC","B20",0.1)
        scope.configure_timebase(0.00005)
 
        scope.write("ACQuire:TYPE SAMPle")
        time.sleep(1)
 
        # Arm scope BEFORE load change
        v_ref = float(smu.meas_voltage())
        arm_scope(v_ref, "POSitive")      # overshoot: Vout rises -> rising edge
 
        smu.set_curr(i_A1)
 
        # Wait for the acquisition to complete, then measure
        triggered = wait_for_trigger()
 
        VBUCK=float(smu.meas_voltage())
 
        if not triggered:
            print(f"Overshoot measurement: scope did not trigger at load {i_A1:.3f} A - point skipped\n")
        else:
            OVSHT = scope.get_overshoot_voltage(1)
 
            measurement_data.append({
            "Target_Vout": V_out,
            "Input_Vin": Input_Vin,
            "Load_Current": i_A1,
            "Measured_Vout": VBUCK,
            "Undershoot voltage": "",
            "Overshoot voltage": OVSHT
            })
               
            print(f'The overshoot voltage upon transition from load {i_A2:.3f} A to {i_A1:.3f} A is: {OVSHT:.4f} mV\n')
 
finally:
        controller.terminate()
        smu.on_off_output(False)
        ps.output_off()
        ps.reset()
        smu.reset()    
        scope.reset()
        scope.close()    
 
os.makedirs("results", exist_ok=True)
 
with open("results/transient_load_regulation_buck_raw.csv", "w", newline="") as file:
 
    fieldnames = [
        "Target_Vout",
        "Input_Vin",
        "Load_Current",
        "Measured_Vout",
        "Undershoot voltage",
        "Overshoot voltage"
       
    ]
 
    writer = csv.DictWriter(file, fieldnames=fieldnames)
 
    writer.writeheader()
    writer.writerows(measurement_data)
 
print("Raw measurements saved successfully.")
 
print("\nHardware test completed.")
print("Starting post-processing...\n")
 
post_process_script = os.path.join(
    os.path.dirname(__file__),
    "post_process_transient_load_regulation_buck.py"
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
