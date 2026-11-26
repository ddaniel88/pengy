# Pengy C++ firmware (ESP-IDF 5.5).
# Firmware version: changed ONLY here, format YYYY-MM-DD_NN.
# OTA compares this string with the version in the manifest.
cmake_minimum_required(VERSION 3.16)

set(PROJECT_VER "2026-11-26_01")

include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(pengy_c)
