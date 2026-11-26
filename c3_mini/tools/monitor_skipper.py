"""Read COM15 output only; do not interrupt/reset the running application."""
import argparse
from pathlib import Path
import time
import serial
import sys

sys.stdout.reconfigure(encoding='utf-8',errors='replace')

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--seconds',type=int,default=120)
args = parser.parse_args()
path = Path(__file__).resolve().parents[1]/'deploy/skipper-sen55-2026-11-13_08/serial.log'
with serial.Serial('COM15',115200,timeout=1) as port, path.open('ab') as log:
    end = time.monotonic()+args.seconds
    while time.monotonic()<end:
        data = port.read(port.in_waiting or 1)
        if data:
            log.write(data); log.flush()
            print(data.decode('utf-8',errors='replace'),end='',flush=True)
