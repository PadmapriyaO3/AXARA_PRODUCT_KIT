"""
    Module: instrument_adapter.py

    Author: Padmapriya V

    Description: Adapter will communicate to the driver.

    Created On: 01-10-2026
"""

import importlib
import os
import sys
from importlib import import_module

from vstestprocessengine.adapter import (
    InstrumentAdapterBase,
    InstrumentAdapterException,
)


class InstrumentAdapter(InstrumentAdapterBase):
    """InstrumentAdapterBase have following instance variables
    self.driver_path: path to the driver file starting from the working directory
    self.driver_class: driver class name
    self.instrument_configuration: configuration as a dictionary, key=name , value=value
    self.logger: logger module
    self.driver: variable to store driver object
    """

    def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.driver = None

    def create(self):
        """create the driver instance and store to self.driver"""
        file_dir = os.path.dirname(self.driver_path)

        # Add the directory to the system path
        sys.path.insert(0, file_dir)
        # Import the module from the file
        module_name = os.path.basename(self.driver_path).replace(".py", "")
        module = importlib.import_module(module_name)
        # Remove the directory from the system path
        sys.path.remove(file_dir)
        driver_class = getattr(module, self.driver_class)
        self.driver = driver_class(**self.instrument_configuration)
        self.logger.info(f"Created instrument driver: {self.driver}")
        
    def transact(self, method, arguments):
        function_in_driver = getattr(self.driver, method, None)

        if not function_in_driver:
            raise InstrumentAdapterException(
                f"Method: <{method}> is Not found in the Driver, It is Mandatory"
            )

        response = function_in_driver(**arguments)
        self.logger.info(f"raw_data: {response}")
        return {"raw_data": response}

    def close(self):
        """close the instance of driver"""
        # In driver, it should have a "disconnect()" method which close/disconnect the instrument
        # NB: If driver having some other function for closing, then override the "close()" method in child class
        if self.driver:
            self.driver.disconnect()
            self.driver = None


    def get_address(self):
        """
        :return: the resource address
        """

        return self.instrument_configuration.get("resource_string")