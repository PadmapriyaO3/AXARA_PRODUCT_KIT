import time
import pyvisa


class MM_MP730027:
    def __init__(self, resource_name='USB0::0x5345::0x1234::2101436::INSTR'):

        rm = pyvisa.ResourceManager()
        self.inst = rm.open_resource(resource_name)
        self.inst.timeout = 10000
        print("Instrument ID:", self.inst.query("*IDN?"))

    def _select_function(self, function):
        """Select a measurement function on the primary display."""
        self.inst.write('FUNC1 "{}"'.format(function))

    def _read_primary(self):
        """Read the primary display measurement."""
        return float(self.inst.query("MEAS1?").strip())

    def meas_volt(self):
        """Select DC voltage and return the measured voltage in volts."""
        return float(self.inst.query("MEAS:VOLT:DC?"))

    def meas_curr(self):
        """Select DC current and return the measured current in amperes."""
        self._select_function("CURR:DC")
        return self._read_primary()

    def sense4W_ohm(self):
        """Select 4-wire resistance and return the measured resistance in ohms.

        Connect the measurement leads to the HI/LO Sense and HI/LO Input
        terminals as required for a 4-wire resistance measurement.
        """
        self._select_function("FRES")
        return self._read_primary()

    def sense2W_ohm(self):
        """Select 2-wire resistance and return the measured resistance in ohms."""
        self._select_function("RES")
        return self._read_primary()

    def reset(self):
        """Reset the instrument and clear its status registers."""
        self.inst.write("*RST")
        self.inst.write("*CLS")

    def close(self):
        """Close the instrument and VISA resource manager."""
        if getattr(self, "inst", None) is not None:
            self.inst.close()
            self.inst = None
        if getattr(self, "rm", None) is not None:
            self.rm.close()
            self.rm = None

    def average_curr(self, count, delay=0.5):

        if isinstance(count, bool) or not isinstance(count, int) or count <= 0:
            raise ValueError("count must be a positive integer")
        if delay < 0:
            raise ValueError("delay must be zero or greater")

        self._select_function("CURR:DC")
        readings = []
        for index in range(count):
            readings.append(self._read_primary())
            if index < count - 1 and delay:
                time.sleep(delay)

        return sum(readings) / len(readings)
