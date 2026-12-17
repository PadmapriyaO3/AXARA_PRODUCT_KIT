
import time


def init(context, harness, logger):
    ps = harness.instrument_adapters["power_supply"]
    smu = harness.instrument_adapters["source_meter"]

    Input_Vin = 5.5
    target_volt = [0.5, 1]

    # Power supply initialization
    ps.transact({"reset": {}})
    ps.transact({
        "set_output": {
            "channel": "P6V",
            "voltage": Input_Vin,
            "current": 1.2
        }
    })
    ps.transact({"output_on": {}})
    time.sleep(1)

    # SMU initialization
    smu.transact({"reset": {}})
    smu.transact({"select_curr_func": {}})
    smu.transact({"compliance_volt": {"compliance": 3.5}})
    smu.transact({"source_curr_autorange": {"state": True}})
    smu.transact({"select_volt_measurement": {}})
    smu.transact({"sense_volt_autorange": {"state": True}})
    smu.transact({"sense_4W": {}})
    smu.transact({"set_curr": {"value": 0}})
    smu.transact({"on_off_output": {"state": True}})

    context.add("Input_Vin", Input_Vin)
    context.add("target_volt", target_volt)

    logger.info("PSU and SMU initialization completed.")
