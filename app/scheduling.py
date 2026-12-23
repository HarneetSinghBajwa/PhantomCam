"""Keep Windows from downclocking inference when the camera panel is minimized."""
import ctypes
import sys


class TrackingQoS:
    """One engine owns the process policy. Never change another app or the power plan."""
    POWER_THROTTLING = 4  # PROCESS_INFORMATION_CLASS.ProcessPowerThrottling
    EXECUTION_SPEED = 1
    State = ctypes.c_uint32 * 3  # Version, ControlMask, StateMask

    def __init__(self):
        self.saved = None
        self.requested = False
        self.status = "default"

    def _policy(self, read, state):
        if sys.platform != "win32":
            return False
        try:
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.GetCurrentProcess.restype = ctypes.c_void_p
            fn = kernel.GetProcessInformation if read else kernel.SetProcessInformation
            fn.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
            return bool(fn(kernel.GetCurrentProcess(), self.POWER_THROTTLING,
                           ctypes.byref(state), ctypes.sizeof(state)))
        except (AttributeError, OSError):
            return False

    def update(self, active):
        if active == self.requested:
            return
        self.requested = active
        if active:
            previous = self.State(1, 0, 0)
            if not self._policy(True, previous):
                self.status = "unsupported"
                return
            # Explicit HighQoS for this process. Preserve unrelated flags.
            state = self.State(1, previous[1] | self.EXECUTION_SPEED,
                              previous[2] & ~self.EXECUTION_SPEED)
            if not self._policy(False, state):
                self.status = "unavailable"
                return
            if self.saved is None:
                self.saved = previous
            self.status = "active"
        else:
            if self.saved is not None and not self._policy(False, self.saved):
                self.status = "restore failed"
                return
            self.saved = None
            self.status = "default"
