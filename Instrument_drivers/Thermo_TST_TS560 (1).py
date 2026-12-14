"""
TS560 Thermo Stream Driver
==========================
Python driver for remote control of the TS560 Thermal Stream system
via Ethernet (TCP/IP SOCKET) using PyVISA.
 
All commands are uppercase as required by the instrument.
Commands must be terminated with \r\n (handled by PyVISA write_termination).
 
Author: Generated from TS remote control command specification
"""
 
import time
from typing import Optional, Union
import pyvisa
 
 
class TS560:
    """
    Driver for Temptronic / inTEST TS560 Thermal Stream.
 
    Connection example:
        ts = TS560("TCPIP0::169.254.251.13::5000::SOCKET")
        # or
        ts = TS560(ip="169.254.251.13", port=5000)
    """
 
    def __init__(
        self,
        resource: Optional[str] = None,
        ip: str = "169.254.251.13",
        port: int = 5000,
        timeout: int = 5000,
        resource_manager: Optional[pyvisa.ResourceManager] = None,
    ):
        """
        Initialize connection to TS560.
 
        Parameters
        ----------
        resource : str, optional
            Full VISA resource string, e.g. "TCPIP0::169.254.251.13::5000::SOCKET"
        ip : str
            IP address (used if resource is not given)
        port : int
            Port number (default 5000)
        timeout : int
            Timeout in milliseconds
        resource_manager : pyvisa.ResourceManager, optional
            Existing ResourceManager instance
        """
        self.rm = resource_manager or pyvisa.ResourceManager()
 
        if resource is None:
            resource = f"TCPIP0::{ip}::{port}::SOCKET"
 
        self.instrument = self.rm.open_resource(resource)
        self.instrument.timeout = timeout
        self.instrument.write_termination = "\r\n"
        self.instrument.read_termination = "\r\n"
 
        print(f"Connected to TS560  ({resource})")
 
    def close(self):
        """Close the connection."""
        if self.instrument:
            self.instrument.close()
            print("TS560 connection closed")
 
    def __enter__(self):
        return self
 
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
 
    # ------------------------------------------------------------------
    # Low-level helpers
    # ------------------------------------------------------------------
    def write(self, cmd: str) -> None:
        """Send a command (no response expected)."""
        self.instrument.write(cmd)
 
    def query(self, cmd: str) -> str:
        """Send a query and return the response as string."""
        return self.instrument.query(cmd).strip()
 
    def query_int(self, cmd: str) -> int:
        """Send a query and return the response as integer."""
        return int(self.query(cmd))
 
    def query_float(self, cmd: str) -> float:
        """Send a query and return the response as float."""
        return float(self.query(cmd))
 
    # ==================================================================
    # 1. Identification & Remote/Local
    # ==================================================================
    def idn(self) -> str:
        """
        Query device information.
        Returns device version number.
        Command: *IDN?
        """
        return self.query("*IDN?")
 
    def local(self) -> None:
        """
        Switch to local control.
        Interface lock mode will be canceled.
        Command: %GL
        """
        self.write("%GL")
 
    def remote(self) -> None:
        """
        Switch to remote control and lock all local operation functions.
        Command: %RM
        """
        self.write("%RM")
 
    # ==================================================================
    # 2. Compressor (Cooling)
    # ==================================================================
    def cool_on(self) -> None:
        """
        Start the refrigeration compressor.
        Command: COOL 1
        """
        self.write("COOL 1")
 
    def cool_off(self) -> None:
        """
        Stop the refrigeration compressor.
        Note: After stopping, low-temperature testing function is not available.
        Command: COOL 0
        """
        self.write("COOL 0")
 
    def cool_status(self) -> int:
        """
        Query compressor working status.
        Returns:
            0 = Stop state
            1 = Operating status
        Command: COOL?
        """
        return self.query_int("COOL?")
 
    # ==================================================================
    # 3. Temperature Control Mode (DUTM)
    # ==================================================================
    def set_temp_mode_air(self) -> None:
        """
        Switch temperature control mode to Air control (default).
        Valid only when blowing is stopped.
        Command: DUTM 0
        """
        self.write("DUTM 0")
 
    def set_temp_mode_dut(self) -> None:
        """
        Switch temperature control mode to DUT control.
        Valid only when blowing is stopped.
        Command: DUTM 1
        """
        self.write("DUTM 1")
 
    def set_temp_mode_air_with_dut_display(self) -> None:
        """
        DUT temperature is used as display reference,
        temperature control mode is switched to Air control.
        Valid only when blowing is stopped.
        Command: DUTM 2
        """
        self.write("DUTM 2")
 
    def get_temp_mode(self) -> int:
        """
        View current temperature control method.
        Returns:
            0 = Air control
            1 = DUT control
            2 = Air control with DUT display reference
        Command: DUTM?
        """
        return self.query_int("DUTM?")
 
    # ==================================================================
    # 4. DUT Sensor Type (DSNS)
    # ==================================================================
    def set_dut_type_none(self) -> None:
        """Set DUT type to 'NON'. Command: DSNS 0"""
        self.write("DSNS 0")
 
    def set_dut_type_t(self) -> None:
        """Set DUT type to 'T'. Command: DSNS 1"""
        self.write("DSNS 1")
 
    def set_dut_type_k(self) -> None:
        """Set DUT type to 'K'. Command: DSNS 2"""
        self.write("DSNS 2")
 
    def get_dut_type(self) -> int:
        """
        Query DUT type.
        Returns:
            0 = NON
            1 = T
            2 = K
        Command: DSNS?
        """
        return self.query_int("DSNS?")
 
    # ==================================================================
    # 5. Blowing / Air Flow
    # ==================================================================
    def flow_on(self) -> None:
        """Turn on the blowing switch (start air flow). Command: FLOW 1"""
        self.write("FLOW 1")
 
    def flow_off(self) -> None:
        """Turn off the blowing switch (stop air flow). Command: FLOW 0"""
        self.write("FLOW 0")
 
    def flow_status(self) -> int:
        """
        Check current status of the blowing switch.
        Returns: 0 = off, 1 = on
        Command: FLOW?
        """
        return self.query_int("FLOW?")
 
    def get_flow_rate(self) -> float:
        """
        Read the current detected flow rate value.
        Unit: SCFM (1 SCFM = 28.3 L/min)
        Command: FLRE?
        """
        return self.query_float("FLRE?")
 
    def get_flow_setpoint(self) -> float:
        """
        Read the current set flow rate value.
        Unit: SCFM (1 SCFM = 28.3 L/min)
        Command: FLWM?  (or FLSE?)
        """
        return self.query_float("FLWM?")
 
    def set_flow(self, scfm: float) -> None:
        """
        Set the flow rate.
        Valid range: 4 – 18 SCFM
        Command: FLWM nn  (or FLSE nn)
        """
        if not 4 <= scfm <= 18:
            raise ValueError("Flow setpoint must be between 4 and 18 SCFM")
        self.write(f"FLWM {scfm}")
 
    # ==================================================================
    # 6. Head Control
    # ==================================================================
    def head_lock(self) -> None:
        """
        Lock the Head. Once locked, the Head remains in its current
        up or down state and cannot be operated.
        Command: HDLK 1
        """
        self.write("HDLK 1")
 
    def head_unlock(self) -> None:
        """Unlock the Head. Command: HDLK 0"""
        self.write("HDLK 0")
 
    def head_lock_status(self) -> int:
        """
        Read whether the current Head is locked.
        Returns: 0 = unlocked, 1 = locked
        Command: HDLK?
        """
        return self.query_int("HDLK?")
 
    def head_down(self) -> None:
        """Move Head down. Command: HEAD 1"""
        self.write("HEAD 1")
 
    def head_up(self) -> None:
        """Move Head up. Command: HEAD 0"""
        self.write("HEAD 0")
 
    def head_status(self) -> int:
        """
        Read the current Head up/down status.
        Returns: 0 = up, 1 = down
        Command: HEAD?
        """
        return self.query_int("HEAD?")
 
    # ==================================================================
    # 7. Temperature Limits
    # ==================================================================
    def set_low_limit(self, temp: float) -> None:
        """
        Set the lower limit of low temperature.
        Valid range: -99 to 25 °C
        Command: LLIM nn
        """
        if not -99 <= temp <= 25:
            raise ValueError("Low limit must be between -99 and 25 °C")
        self.write(f"LLIM {temp}")
 
    def get_low_limit(self) -> float:
        """Return the lower limit of low temperature. Command: LLIM?"""
        return self.query_float("LLIM?")
 
    def set_high_limit(self, temp: float) -> None:
        """
        Set the upper limit of high temperature.
        Valid range: 25 to 225 °C
        Command: ULIM nn
        """
        if not 25 <= temp <= 225:
            raise ValueError("High limit must be between 25 and 225 °C")
        self.write(f"ULIM {temp}")
 
    def get_high_limit(self) -> float:
        """Return the upper limit of high temperature. Command: ULIM?"""
        return self.query_float("ULIM?")
 
    # ==================================================================
    # 8. Ramp Rate
    # ==================================================================
    def set_ramp(self, rate: float) -> None:
        """
        Set the temperature rise/fall slope.
        Unit: °C/min
        Range: 0 – 9999
        Default 0 = slope control off (fastest rate)
        Command: RAMP nn
        """
        if not 0 <= rate <= 9999:
            raise ValueError("Ramp rate must be between 0 and 9999 °C/min")
        self.write(f"RAMP {rate}")
 
    def get_ramp(self) -> float:
        """
        Return the current temperature rise/fall slope (°C/min).
        Command: RAMP?
        """
        return self.query_float("RAMP?")
 
    # ==================================================================
    # 9. Working Temperature Zone & Setpoint (Manual / Loop)
    # ==================================================================
    def set_zone(self, zone: int) -> None:
        """
        Set working temperature zone (Manual interface) or
        move cursor to program segment (Loop interface).
 
        Manual:
            0 = High temperature zone (25 °C – high limit)
            1 = Normal temperature zone (0 °C – 35 °C)
            2 = Low temperature zone (low limit – 0 °C)
 
        Loop:
            1–20 = Move cursor to the nth segment of the program
 
        Command: SETN n
        """
        self.write(f"SETN {zone}")
 
    def get_zone(self) -> int:
        """
        Return current working temperature zone (0/1/2) or
        current program segment position in Loop mode.
        Command: SETN?
        """
        return self.query_int("SETN?")
 
    def set_temperature(self, temp: float) -> None:
        """
        Set the temperature setpoint.
        The value must be within the currently selected temperature zone.
        In Manual mode this command should be used together with SETN.
        Command: SETP nn
        """
        self.write(f"SETP {temp}")
 
    def get_setpoint(self) -> float:
        """View the current set temperature value. Command: SETP?"""
        return self.query_float("SETP?")
 
    # ==================================================================
    # 10. Temperature Readings
    # ==================================================================
    def get_air_temp(self) -> float:
        """Read the current Air temperature. Command: TMPA?"""
        return self.query_float("TMPA?")
 
    def get_dut_temp(self) -> float:
        """Read the current DUT temperature. Command: TMPD?"""
        return self.query_float("TMPD?")
 
    def get_temp(self) -> float:
        """
        Read the current controlled temperature.
        - Air temperature control mode → returns Air temperature
        - DUT temperature control mode → returns DUT temperature
        Command: TEMP?
        """
        return self.query_float("TEMP?")
 
    # ==================================================================
    # 11. Control Accuracy & Soak
    # ==================================================================
    def set_window(self, accuracy: float) -> None:
        """
        Set temperature control accuracy (window).
        Range: 0.1 – 9.9 °C
        Command: WNDW nn
        """
        if not 0.1 <= accuracy <= 9.9:
            raise ValueError("Window must be between 0.1 and 9.9 °C")
        self.write(f"WNDW {accuracy}")
 
    def get_window(self) -> float:
        """Query temperature control accuracy. Command: WNDW?"""
        return self.query_float("WNDW?")
 
    def set_soak(self, seconds: int) -> None:
        """
        Set the temperature holding (soak) time.
        Range: 1 – 9999 seconds
        Command: SOAK nn
        """
        if not 1 <= seconds <= 9999:
            raise ValueError("Soak time must be between 1 and 9999 seconds")
        self.write(f"SOAK {seconds}")
 
    def get_soak(self) -> int:
        """Query temperature holding time (seconds). Command: SOAK?"""
        return self.query_int("SOAK?")
 
    # ==================================================================
    # 12. Cycle / Loop Control
    # ==================================================================
    def set_cycle_count(self, count: int) -> None:
        """
        Set the number of cycles on the loop interface.
        Range: 1 – 9999
        Command: CYCC nn
        """
        if not 1 <= count <= 9999:
            raise ValueError("Cycle count must be between 1 and 9999")
        self.write(f"CYCC {count}")
 
    def get_cycle_count(self) -> int:
        """Query cycle times. Command: CYCC?"""
        return self.query_int("CYCC?")
 
    def cycle_start(self) -> None:
        """Start cycling. Command: CYCL 1"""
        self.write("CYCL 1")
 
    def cycle_stop(self) -> None:
        """Stop cycling. Command: CYCL 0"""
        self.write("CYCL 0")
 
    def cycle_status(self) -> int:
        """
        Query the current cycle start/stop status.
        Returns: 0 = stopped, 1 = running
        Command: CYCL?
        """
        return self.query_int("CYCL?")
 
    # ==================================================================
    # 13. Status & Alarm Queries
    # ==================================================================
    def get_aux_status(self) -> int:
        """
        Query auxiliary status bits (decimal integer).
 
        Bit meanings (bit 0 = LSB):
            Bit 0 : Not used
            Bit 1 : Unused
            Bit 2 : Head up = 1, Head down = 0
            Bit 3 : Only heating mode = 1, heating/cooling = 0
            Bit 4 : DUT temp control = 1, Air temp control = 0
            Bit 5 : Blowing on = 1, Blowing off = 0
            Bit 6 : Manual interface = 1, Loop interface = 0
            Bit 7–10 : Unused
 
        Command: AUXC?
        """
        return self.query_int("AUXC?")
 
    def get_temp_ready(self) -> int:
        """
        Query temperature ready status (TECR?).
 
        Returns a bit field:
            bit 0 : at temperature (soak time has elapsed)
            bit 1 : not at temperature
            bits 2–7 : Unused
 
        Command: TECR?
        """
        return self.query_int("TECR?")
 
    def is_at_temperature(self) -> bool:
        """Convenience: True if set temperature has been reached and soak completed."""
        return bool(self.get_temp_ready() & 0x01)
 
    def get_error(self) -> int:
        """
        Read current alarm information (decimal integer).
        Convert to binary; a bit = 1 indicates an alarm.
 
        Bit meanings (bit 0 = LSB):
            Bit 0  : Low gas supply flow rate
            Bit 1  : Air thermocouple disconnected
            Bit 2  : DUT thermocouple not connected or disconnected
            Bit 3  : Compressor exhaust temperature too high
            Bit 4  : Compressor exhaust thermocouple disconnected
            Bit 5  : Low supply pressure of gas source
            Bit 6  : Compressor low pressure protection
            Bit 7  : Compressor high pressure protection
            Bit 8  : Compressor overload protection
            Bit 9  : Air temperature over limit alarm
            Bit 10 : PLC communication abnormality
            Bit 11 : Communication abnormality of temperature controller
            Bit 12–15 : Not used
 
        Command: ERROR?
        """
        return self.query_int("ERROR?")
 
    def get_error_messages(self) -> list[str]:
        """Return a list of active error messages based on ERROR? response."""
        err = self.get_error()
        messages = []
        error_map = {
            0: "Low gas supply flow rate",
            1: "Air thermocouple disconnected",
            2: "DUT thermocouple not connected or disconnected",
            3: "Compressor exhaust temperature too high",
            4: "Compressor exhaust thermocouple disconnected",
            5: "Low supply pressure of gas source",
            6: "Compressor low pressure protection",
            7: "Compressor high pressure protection",
            8: "Compressor overload protection",
            9: "Air temperature over limit alarm",
            10: "PLC communication abnormality",
            11: "Communication abnormality of temperature controller",
        }
        for bit, msg in error_map.items():
            if err & (1 << bit):
                messages.append(msg)
        return messages
 
    # ==================================================================
    # High-level convenience methods
    # ==================================================================
    def wait_until_at_temp(self, timeout: float = 600, poll_interval: float = 1.0) -> bool:
        """
        Poll TECR? until the system is at temperature (soak completed)
        or timeout is reached.
 
        Returns True if reached, False if timeout.
        """
        start = time.time()
        while time.time() - start < timeout:
            if self.is_at_temperature():
                return True
            time.sleep(poll_interval)
        return False
 
    def set_and_soak(
        self,
        temperature: float,
        zone: Optional[int] = None,
        soak_time: Optional[int] = None,
        window: Optional[float] = None,
        wait: bool = True,
        timeout: float = 600,
    ) -> bool:
        """
        High-level helper: set temperature (and optionally zone, soak, window)
        and optionally wait until the soak is finished.
 
        Returns True if temperature reached (when wait=True), else False.
        """
        if zone is not None:
            self.set_zone(zone)
        if window is not None:
            self.set_window(window)
        if soak_time is not None:
            self.set_soak(soak_time)
 
        self.set_temperature(temperature)
 
        if wait:
            return self.wait_until_at_temp(timeout=timeout)
        return True
 
 
# ----------------------------------------------------------------------
# Example usage (matching the original script + extra functions)
# ----------------------------------------------------------------------
if __name__ == "__main__":
    # Preferred way – context manager
    with TS560(ip="169.254.251.13", port=5000) as ts:
 
        print("Device ID:", ts.idn())
        print("Compressor status:", ts.cool_status())
        print("Head lock status:", ts.head_lock_status())
        print("Flow status:", ts.flow_status())
 
        # Switch to remote mode
        ts.remote()
 
        # Example: go to ambient, lower head, start flow
        ts.set_zone(1)                 # normal temperature zone
        ts.set_temperature(25.0)
        ts.head_lock()
        ts.head_down()
        ts.flow_on()
 
        # Read temperatures
        print("Air temp :", ts.get_air_temp())
        print("DUT temp :", ts.get_dut_temp())
        print("Control temp:", ts.get_temp())
 
        # Example of a simple temperature step
        # ts.set_and_soak(temperature=85.0, zone=0, soak_time=60, wait=True)
 
        # Cleanup
        ts.flow_off()
        ts.head_unlock()
        ts.head_up()
        ts.local()