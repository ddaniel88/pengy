"""MicroPython-only simulated SPS30 cleaning check; never touches real I2C."""
import struct
import time
from sensors import sps30
from sensors import sps30_probe


def words(data):
    result = bytearray()
    for i in range(0, len(data), 2):
        word = data[i:i+2]
        result.extend(word)
        result.append(sps30._crc8(word))
    return bytes(result)


class Clock:
    now = 0

    def ticks_ms(self):
        return self.now

    def ticks_add(self, a, b):
        return a + b

    def ticks_diff(self, a, b):
        return a - b


class SimulatedBus:
    def __init__(self):
        self.commands = []

    def writeto(self, addr, data):
        self.commands.append(data)

    def readfrom(self, addr, size):
        cmd = self.commands[-1]
        if cmd == b"\xd1\x00":
            return words(b"\x02\x02")
        if cmd == b"\xd0\x02":
            return words(b"00080000")
        if cmd == b"\xd0\x33":
            return words(b"SIMULATED" + b"\x00" * 23)
        if cmd == b"\x80\x04":
            return words(struct.pack(">I", 604800))
        if cmd == b"\xd2\x06":
            return words(b"\x00" * 4)
        if cmd == b"\x02\x02":
            return words(b"\x00\x01")
        return words(b"".join(struct.pack(">f", 2.0) for _ in range(10)))


clock = Clock()
bus = SimulatedBus()
sensor = sps30.Sps30Sensor(bus)
sensor._started = True
real_time = time
sps30.time = clock
sps30_probe.time = clock
try:
    probe = sps30_probe.Sps30Probe(sensor, "simulated-clean")
    sensor.probe = probe
    for _ in range(650):
        probe.tick()
        clock.now += 300
        if not probe.active:
            break
    assert probe.report["samples"]["accepted"] == 10
    probe.delivered()
    assert probe.command("clean", "simulated-clean")
    cleaning_at = None
    for _ in range(650):
        probe.tick()
        if probe.info.get("cleaning_command_sent") and cleaning_at is None:
            cleaning_at = clock.now
            assert sensor.measure_one_minute() is None
        clock.now += 300
        if not probe.active:
            break
    assert probe.report["outcome"] == "complete"
    assert probe.report["samples"]["accepted"] == 10
    assert clock.now - cleaning_at >= 40000
    assert bus.commands.count(b"\x56\x07") == 1
    assert b"\x01\x04" not in bus.commands and b"\xd3\x04" not in bus.commands
    probe.delivered()
    assert not probe.command("clean", "simulated-clean")
    print("SIMULATED_SPS30_CLEAN_OK: one 5607, interval CRC, 40s yield, 10 samples, no STOP/RESET")
finally:
    sps30.time = real_time
    sps30_probe.time = real_time
