# Unit tests (PM rule, averages, versions, AQI, config parsing, commands,
# message payloads) without sensors or network.
# They run in the QEMU emulator or on any ESP32 board; see README.
cmake_minimum_required(VERSION 3.16)
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(pengy_c_test)
