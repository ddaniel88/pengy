#include "commands.h"

#include <cmath>
#include <cstring>

#include "cJSON.h"

namespace {

std::string clean_request_id(const char* raw)
{
    std::string out;
    if (raw == nullptr) {
        return out;
    }
    for (const char* p = raw; *p != '\0' && out.size() < 40; ++p) {
        const char c = *p;
        const bool ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') ||
                        c == '.' || c == '_' || c == ':' || c == '-';
        if (ok) {
            out += c;
        }
    }
    return out;
}

bool token_ok(const cJSON* root, const AppConfig& cfg)
{
    if (cfg.ota_token.empty()) {
        return false;  // without a configured token there are no protected commands
    }
    const cJSON* t = cJSON_GetObjectItemCaseSensitive(root, "token");
    return cJSON_IsString(t) && cfg.ota_token == t->valuestring;
}

// Same rules as MicroPython (maintenance_handler._handle_sps30): token, ota_enabled,
// action from the list, test_id 1..40 characters, 0 < seq < 2147483647.
void parse_sps30(const cJSON* root, const AppConfig& cfg, Command& cmd)
{
    const cJSON* action = cJSON_GetObjectItemCaseSensitive(root, "action");
    const cJSON* test_id = cJSON_GetObjectItemCaseSensitive(root, "test_id");
    const cJSON* seq = cJSON_GetObjectItemCaseSensitive(root, "seq");
    if (!cfg.ota_enabled) {
        cmd.rejected = "sps30_diag: ota disabled";
    } else if (!token_ok(root, cfg)) {
        cmd.rejected = "sps30_diag: bad token";
    } else if (!cJSON_IsString(action) || !sps30_action_parse(action->valuestring, cmd.sps30.action)) {
        cmd.rejected = "sps30_diag: bad action";
    } else if (!cJSON_IsString(test_id) || std::strlen(test_id->valuestring) < 1 ||
               std::strlen(test_id->valuestring) > 40) {
        cmd.rejected = "sps30_diag: bad test_id";
    } else if (!cJSON_IsNumber(seq) || seq->valuedouble != std::floor(seq->valuedouble) ||
               seq->valuedouble <= 0 || seq->valuedouble >= 2147483647.0) {
        cmd.rejected = "sps30_diag: bad seq";
    } else {
        std::strncpy(cmd.sps30.test_id, test_id->valuestring, sizeof cmd.sps30.test_id - 1);
        cmd.sps30.seq = static_cast<int32_t>(seq->valuedouble);
        cmd.op = CommandOp::Sps30Diag;
    }
}

}  // namespace

Command command_parse(const char* json, const AppConfig& cfg)
{
    Command cmd;
    cJSON* root = cJSON_Parse(json);
    if (root == nullptr) {
        cmd.rejected = "invalid json";
        return cmd;
    }
    const cJSON* op = cJSON_GetObjectItemCaseSensitive(root, "op");
    const cJSON* rid = cJSON_GetObjectItemCaseSensitive(root, "request_id");
    if (cJSON_IsString(rid)) {
        cmd.request_id = clean_request_id(rid->valuestring);
    }

    if (!cJSON_IsString(op)) {
        cmd.rejected = "missing op";
    } else if (std::strcmp(op->valuestring, "ping") == 0) {
        cmd.op = CommandOp::Ping;
    } else if (std::strcmp(op->valuestring, "reboot") == 0) {
        if (token_ok(root, cfg)) {
            cmd.op = CommandOp::Reboot;
        } else {
            cmd.rejected = "reboot: bad token";
        }
    } else if (std::strcmp(op->valuestring, "ota") == 0) {
        if (!cfg.ota_enabled) {
            cmd.rejected = "ota disabled";
        } else if (!token_ok(root, cfg)) {
            cmd.rejected = "ota: bad token";
        } else {
            cmd.op = CommandOp::Ota;
        }
    } else if (std::strcmp(op->valuestring, "sps30_diag") == 0) {
        parse_sps30(root, cfg, cmd);
    } else {
        cmd.rejected = std::string("unknown op ") + op->valuestring;
    }
    cJSON_Delete(root);
    return cmd;
}
