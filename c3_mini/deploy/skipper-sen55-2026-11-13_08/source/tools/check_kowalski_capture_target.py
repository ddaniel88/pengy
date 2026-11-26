"""Simulated wire evidence on MicroPython; never constructs hardware I2C."""
import time
import struct
import ujson
from sensors import sps30, sps30_capture


class Clock:
    now = 0
    def ticks_ms(self): return self.now
    def ticks_diff(self, a, b): return a-b
    def time(self): return self.now/1000
    def sleep(self, seconds): self.now += int(seconds*1000)


def frame(values):
    raw = bytearray()
    for value in values:
        data = struct.pack(">f", value)
        for i in (0, 2):
            word = data[i:i+2]
            raw.extend(word)
            raw.append(sps30._crc8(word))
    return raw


class Bus:
    def __init__(self, frames):
        self.frames = iter(frames)
        self.commands = []
    def writeto(self, address, data): self.commands.append(bytes(data))
    def readfrom(self, address, length):
        if length == 3: return b"\x00\x01\xb0"
        raw = next(self.frames)
        if isinstance(raw, Exception): raise raw
        return raw


clock = Clock()
real_time = time
sps30.time = clock
sps30_capture.time = clock
try:
    cap = sps30_capture.Sps30Capture()
    scenarios = [[frame([3]*4+[100]*5+[.625]), frame([909]*4+[200]*5+[.75])],
                 [frame([4]*10), frame([12000]*4+[300]*5+[1.25])],
                 [frame([0]*10)], [frame([8]*10)[:30], OSError(5)]]
    for index, frames in enumerate(scenarios):
        bus = Bus(frames)
        sensor = sps30.Sps30Sensor(bus)
        sensor.capture = cap
        result = sensor.measure_one_minute(len(frames), 2, True)
        cap.output({"ts":index+1,"data":result or {"temperature":20}})
        clock.now += 600001
        report = cap.take_due()
        assert report is not None
        report.update(synthetic=True, device="pengy-lab-sps30-00f8")
        if index == 0: assert result["pm2_5"] == 456
        if index in (1, 3): assert result is None
        if index == 2: assert result["pm2_5"] == 0
        assert b"\xd3\x04" not in bus.commands and b"\x56\x07" not in bus.commands
        assert b"\x01\x04" not in bus.commands
        assert all(isinstance(e["raw_hex"], str) for e in report["cycle"]["examples"] if e["raw_hex"] is not None)
        print("CAPTURE_JSON " + ujson.dumps(report))
    print("SIMULATED_KOWALSKI_CAPTURE_OK")
finally:
    sps30.time = real_time
    sps30_capture.time = real_time
