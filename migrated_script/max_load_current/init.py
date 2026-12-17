import time


def init(harness, logger):

    ps = harness.instrument_adapter["power_supply"]
    smu = harness.instrument_adapter["source_meter"]

    Input_Vin = 5.5

    # Power supply initialization
    ps.transact({"reset": {}})

    ps.transact({
        "set_output": {
            "channel": "P6V",
            "voltage": Input_Vin,
            "current": 0.25
        }
    })

    ps.transact({"output_on": {}})
    time.sleep(1)

    # SMU initialization
    smu.transact({"reset": {}})
    smu.transact({"select_curr_func": {}})

    smu.transact({
        "compliance_volt": {
            "compliance": 3.5
        }
    })

    smu.transact({
        "source_curr_autorange": {
            "state": True
        }
    })

    smu.transact({"select_volt_measurement": {}})

    smu.transact({
        "sense_volt_autorange": {
            "state": True
        }
    })

    smu.transact({"sense_4W": {}})

    smu.transact({
        "set_curr": {
            "value": 0
        }
    })

    smu.transact({
        "on_off_output": {
            "state": True
        }
    })

    logger.info("PSU and SMU initialization completed.")