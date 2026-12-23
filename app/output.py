"""Windows OBS Virtual Camera writer. Only composed BGR frames cross this boundary.

Interoperability reference: obs-studio 33.0.3, plugins/win-dshow/shared-memory-queue.
The Windows filter consumes three 32-byte-aligned NV12 slots. No OBS code or
camera SDK is loaded. Keep offsets private, even if another process maps the queue.
"""
import ctypes as ct
from ctypes import wintypes as wt
import struct
import time

import cv2
import numpy as np

WIDTH, HEIGHT = 1280, 720
PIXELS = WIDTH * HEIGHT
SLOT_BYTES = PIXELS * 3 // 2 + 32
OFFSETS = tuple(96 + i * SLOT_BYTES for i in range(3))
SIZE = OFFSETS[-1] + SLOT_BYTES
NAME = "OBSVirtualCamVideo"
STARTING, READY, STOPPING = 1, 2, 3


def prepare(buf):
    struct.pack_into("<9I4xQ", buf, 0, 0, 0, STARTING, *OFFSETS, 0, WIDTH, HEIGHT, 10_000_000 // 30)


def commit(buf, frame, seq):
    if frame.shape != (HEIGHT, WIDTH, 3) or frame.dtype != np.uint8:
        raise ValueError("Expected a 1280 × 720 BGR frame.")
    planar = cv2.cvtColor(frame, cv2.COLOR_BGR2YUV_I420).reshape(-1)
    index = seq % 3
    start = OFFSETS[index]
    struct.pack_into("<I", buf, 0, seq)
    struct.pack_into("<Q", buf, start, time.monotonic_ns())
    dst = np.frombuffer(buf, np.uint8, count=PIXELS*3//2, offset=start+32)
    dst[:PIXELS] = planar[:PIXELS]
    dst[PIXELS::2] = planar[PIXELS:PIXELS+PIXELS//4]
    dst[PIXELS+1::2] = planar[PIXELS+PIXELS//4:]
    # Publish the aligned completion index last, after both planes are ready.
    ct.c_uint32.from_buffer(buf, 4).value = seq
    ct.c_uint32.from_buffer(buf, 8).value = READY


class ObsOutput:
    def __init__(self):
        api = self.api = ct.WinDLL("kernel32", use_last_error=True)
        api.CreateFileMappingW.argtypes = [wt.HANDLE, ct.c_void_p, wt.DWORD, wt.DWORD, wt.DWORD, wt.LPCWSTR]
        api.CreateFileMappingW.restype = wt.HANDLE
        api.MapViewOfFile.argtypes = [wt.HANDLE, wt.DWORD, wt.DWORD, wt.DWORD, ct.c_size_t]
        api.MapViewOfFile.restype = ct.c_void_p
        api.UnmapViewOfFile.argtypes = [ct.c_void_p]
        api.CloseHandle.argtypes = [wt.HANDLE]
        self.seq = 0
        self.ptr = None
        ct.set_last_error(0)
        self.handle = api.CreateFileMappingW(wt.HANDLE(-1), None, 4, 0, SIZE, NAME)
        error = ct.get_last_error()
        if not self.handle:
            raise ct.WinError(error)
        if error == 183:  # ERROR_ALREADY_EXISTS. Never write to another producer.
            self.close()
            raise RuntimeError("OBS Virtual Camera is busy. Stop any other virtual camera producer.")
        self.ptr = api.MapViewOfFile(self.handle, 2, 0, 0, SIZE)
        if not self.ptr:
            error = ct.get_last_error()
            self.close()
            raise ct.WinError(error)
        self.buf = (ct.c_ubyte * SIZE).from_address(self.ptr)
        prepare(self.buf)

    def send(self, frame):
        if not self.ptr:
            raise RuntimeError("OBS output is closed.")
        self.seq = (self.seq + 1) & 0xffffffff
        commit(self.buf, frame, self.seq)

    def close(self):
        if self.ptr:
            ct.c_uint32.from_buffer(self.buf, 8).value = STOPPING
            ct.memset(self.ptr + OFFSETS[0], 0, SIZE-OFFSETS[0])
            self.api.UnmapViewOfFile(self.ptr)
            self.ptr = self.buf = None
        if self.handle:
            self.api.CloseHandle(self.handle)
            self.handle = None
