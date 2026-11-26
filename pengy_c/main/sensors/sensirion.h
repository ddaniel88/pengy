// CRC-8 for Sensirion sensors (SPS30, SEN55): polynomial 0x31, initial value 0xFF.
#pragma once

#include <cstdint>

inline uint8_t sensirion_crc8(const uint8_t* data, int len)
{
    uint8_t crc = 0xFF;
    for (int i = 0; i < len; ++i) {
        crc ^= data[i];
        for (int bit = 0; bit < 8; ++bit) {
            crc = (crc & 0x80) ? static_cast<uint8_t>((crc << 1) ^ 0x31) : static_cast<uint8_t>(crc << 1);
        }
    }
    return crc;
}

// The response is a sequence of groups [byte, byte, CRC]. Checks the CRC of each group.
inline bool sensirion_words_ok(const uint8_t* buf, int len)
{
    for (int i = 0; i + 2 < len; i += 3) {
        if (sensirion_crc8(&buf[i], 2) != buf[i + 2]) {
            return false;
        }
    }
    return true;
}
