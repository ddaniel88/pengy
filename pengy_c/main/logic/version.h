// Firmware versions have the form YYYY-MM-DD_NN (e.g. 2026-11-26_01).
// This makes it possible to compare them as plain strings.
#pragma once

bool version_is_valid(const char* v);

// true if candidate is a valid version and newer than current.
// An invalid current version (e.g. a development build) is considered older.
bool version_is_newer(const char* candidate, const char* current);
