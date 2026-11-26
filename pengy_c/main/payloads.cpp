#include "payloads.h"

#include <cmath>

#include "cJSON.h"

namespace {

double round2(double v)
{
    return std::round(v * 100.0) / 100.0;
}

cJSON* base(const std::string& uid, int64_t ts)
{
    cJSON* root = cJSON_CreateObject();
    cJSON_AddStringToObject(root, "device", uid.c_str());
    cJSON_AddNumberToObject(root, "ts", static_cast<double>(ts));
    return root;
}

void add_data(cJSON* root, const Record& r)
{
    cJSON* data = cJSON_AddObjectToObject(root, "data");
    for (int f = 0; f < kFieldCount; ++f) {
        if (r.has[f]) {
            cJSON_AddNumberToObject(data, field_name(static_cast<Field>(f)), round2(r.value[f]));
        }
    }
}

std::string print(cJSON* root)
{
    std::string out;
    char* text = cJSON_PrintUnformatted(root);
    if (text != nullptr) {
        out = text;
        cJSON_free(text);
    }
    cJSON_Delete(root);
    return out;
}

}  // namespace

std::string payload_minute(const std::string& uid, const Record& minute)
{
    if (!minute.has_any()) {
        return "";
    }
    cJSON* root = base(uid, minute.ts);
    add_data(root, minute);
    return print(root);
}

std::string payload_agg(const std::string& uid, const Record& average, int window_minutes)
{
    if (!average.has_any()) {
        return "";
    }
    cJSON* root = base(uid, average.ts);
    cJSON_AddNumberToObject(root, "minutes", window_minutes);
    cJSON_AddNumberToObject(root, "count", average.count);
    add_data(root, average);
    return print(root);
}
