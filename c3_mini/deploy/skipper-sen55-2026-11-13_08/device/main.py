# Skipper: C3 bytecode and early collection preserve TLS allocation space.
FIRMWARE_VERSION = '2026-11-13_08'
import gc
gc.threshold(8192)
import skipper_app
