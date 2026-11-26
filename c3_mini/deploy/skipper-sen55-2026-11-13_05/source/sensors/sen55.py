"""SEN55: continuous measurement, fresh samples only, original PM scales."""
import time
from sensors.base import BaseEnvSensor
from sensors.pm_validation import sanitize_pm

I2C_ADDR = 0x69
PM_FIELDS = ('pm1_0', 'pm2_5', 'pm4_0', 'pm10')
FIELDS = PM_FIELDS + ('humidity', 'temperature', 'voc_index', 'nox_index')
SCALES = (10, 10, 10, 10, 100, 200, 10, 10)


def _crc8(data):
    crc = 0xFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ 0x31 if crc & 0x80 else crc << 1) & 0xFF
    return crc


def _send_cmd(i2c, cmd):
    i2c.writeto(I2C_ADDR, bytes((cmd >> 8, cmd & 255)))


def _start_measurement(i2c):
    _send_cmd(i2c, 0x0021)
    time.sleep_ms(50)


def _data_ready(i2c):
    _send_cmd(i2c, 0x0202)
    time.sleep_ms(20)
    raw = i2c.readfrom(I2C_ADDR, 3)
    return (len(raw) == 3 and _crc8(raw[:2]) == raw[2]
            and raw[0] == 0 and raw[1] == 1)


def _read_raw(i2c):
    _send_cmd(i2c, 0x03C4)
    time.sleep_ms(20)
    return bytes(i2c.readfrom(I2C_ADDR, 24))


def _parse_values(raw):
    if len(raw) != 24:
        return None
    result = {}
    for index, name in enumerate(FIELDS):
        offset = index * 3
        word = raw[offset:offset+2]
        value = (word[0] << 8) | word[1]
        if _crc8(word) != raw[offset+2] or value == 0xFFFF:
            result[name] = None
        else:
            if index >= 4 and value & 0x8000:
                value -= 0x10000
            result[name] = value / SCALES[index]
    return result


class Sen55Sensor(BaseEnvSensor):
    def __init__(self, i2c, ready_retries=3, temp_offset_c=0.0):
        self.i2c = i2c
        self.ready_retries = ready_retries
        self.temp_offset_c = temp_offset_c
        self._started = False

    def get_supported_fields(self):
        return list(FIELDS)

    def measure_one_minute(self, samples_count=10, interval_seconds=2, trim_extremes=True):
        if not self._started:
            try:
                _start_measurement(self.i2c)
                self._started = True
                time.sleep(5)
            except OSError:
                return None

        samples = []
        bad_pm_cycle = False
        for _ in range(samples_count):
            parsed = None
            for _ in range(self.ready_retries):
                try:
                    if _data_ready(self.i2c):
                        parsed = _parse_values(_read_raw(self.i2c))
                        break
                except OSError:
                    pass
                time.sleep_ms(300)
            if parsed:
                complete_pm = all(parsed.get(k) is not None for k in PM_FIELDS)
                present = {k: v for k, v in parsed.items() if v is not None}
                clean = sanitize_pm(present)
                if any(k in present and k not in clean for k in PM_FIELDS):
                    bad_pm_cycle = True
                if not complete_pm:
                    clean = {k: v for k, v in clean.items() if k not in PM_FIELDS}
                if self.temp_offset_c and 'temperature' in clean:
                    clean['temperature'] += self.temp_offset_c
                if clean:
                    samples.append(clean)
            time.sleep(interval_seconds)

        result = {}
        for key in FIELDS:
            if bad_pm_cycle and key in PM_FIELDS:
                continue
            values = sorted(s[key] for s in samples if key in s)
            if trim_extremes and len(values) > 2:
                values = values[1:-1]
            if values:
                result[key] = sum(values) / len(values)
        # Fresh cycles only. No STOP/RESET/CLEAN between cycles.
        return sanitize_pm(result) if result else None

