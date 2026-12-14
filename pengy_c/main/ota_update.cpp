#include "ota_update.h"

#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

#include "cJSON.h"
#include "clock.h"
#include "esp_app_desc.h"
#include "esp_crt_bundle.h"
#include "esp_http_client.h"
#include "esp_https_ota.h"
#include "esp_log.h"
#include "esp_ota_ops.h"
#include "esp_partition.h"
#include "esp_system.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "logic/version.h"
#include "mbedtls/sha256.h"
#include "mqtt_link.h"
#include "nvs.h"
#include "sdkconfig.h"

namespace {

const char* TAG = "ota";
constexpr int kManifestMax = 4096;
constexpr int kHttpTimeoutMs = 15000;
constexpr uint32_t kTrialConfirmAfterS = 30;
constexpr uint32_t kTrialGiveUpAfterS = 600;
constexpr uint32_t kRolledBackRetryS = 30;
const char* kNvsNamespace = "pengy";
const char* kNvsRequestKey = "ota_req";
const char* kNvsTargetKey = "ota_ver";  // version the device rebooted into for a trial

// Written right before the reboot into a new image and erased when that image is
// confirmed. Still present on a boot outside the trial means the new image never
// confirmed itself: either it gave up after kTrialGiveUpAfterS, or the bootloader
// discarded it (crash, reset or power loss during the trial).

std::atomic<bool> s_running{false};
std::atomic<uint32_t> s_started_s{0};
bool s_trial = false;
bool s_rolled_back = false;  // rollback detected at boot, "rolled_back" not acknowledged yet
std::string s_rolled_back_from;
std::string s_rolled_back_request;
int s_rolled_back_msg = -1;
uint32_t s_rolled_back_next_s = 0;
std::string s_last_invalid;  // version in the partition the bootloader rejected, if any

struct Job {
    std::string manifest_url;
    std::string request_id;
};

struct Manifest {
    std::string version;
    std::string url;
    std::string sha256;
    int size = 0;
};

// Status on <base>/<uid>/ota_status (not retained). Returns the MQTT message ID (< 0: not sent).
int report(const std::string& request_id, const char* status, const char* detail = nullptr)
{
    cJSON* root = cJSON_CreateObject();
    cJSON_AddStringToObject(root, "status", status);
    if (!request_id.empty()) {
        cJSON_AddStringToObject(root, "request_id", request_id.c_str());
    }
    if (detail != nullptr) {
        cJSON_AddStringToObject(root, "detail", detail);
    }
    cJSON_AddStringToObject(root, "fw", esp_app_get_description()->version);
    cJSON_AddStringToObject(root, "chip", CONFIG_IDF_TARGET);
    if (clock_is_set()) {
        cJSON_AddNumberToObject(root, "ts", static_cast<double>(clock_now()));
    }
    char* text = cJSON_PrintUnformatted(root);
    cJSON_Delete(root);
    int msg_id = -1;
    if (text != nullptr) {
        msg_id = mqtt_publish("ota_status", text, false);
        cJSON_free(text);
    }
    ESP_LOGI(TAG, "status=%s %s", status, detail ? detail : "");
    return msg_id;
}

struct Pending {
    bool present = false;
    std::string request_id;
    std::string version;
};

void save_pending(const std::string& id, const std::string& version)
{
    nvs_handle_t h;
    if (nvs_open(kNvsNamespace, NVS_READWRITE, &h) != ESP_OK) {
        return;
    }
    nvs_set_str(h, kNvsRequestKey, id.c_str());
    nvs_set_str(h, kNvsTargetKey, version.c_str());
    nvs_commit(h);
    nvs_close(h);
}

Pending read_pending()
{
    Pending p;
    nvs_handle_t h;
    if (nvs_open(kNvsNamespace, NVS_READONLY, &h) != ESP_OK) {
        return p;
    }
    char buf[48] = {};
    size_t len = sizeof buf;
    if (nvs_get_str(h, kNvsTargetKey, buf, &len) == ESP_OK) {
        p.present = true;
        p.version = buf;
    }
    char id[48] = {};
    len = sizeof id;
    if (nvs_get_str(h, kNvsRequestKey, id, &len) == ESP_OK) {
        p.request_id = id;
    }
    nvs_close(h);
    return p;
}

// Returns the stored request ID and erases the whole pending record.
std::string take_request_id()
{
    const std::string id = read_pending().request_id;
    nvs_handle_t h;
    if (nvs_open(kNvsNamespace, NVS_READWRITE, &h) != ESP_OK) {
        return id;
    }
    nvs_erase_key(h, kNvsRequestKey);
    nvs_erase_key(h, kNvsTargetKey);
    nvs_commit(h);
    nvs_close(h);
    return id;
}

bool http_get_small(const std::string& url, std::string& body, std::string& err)
{
    esp_http_client_config_t cfg = {};
    cfg.url = url.c_str();
    cfg.crt_bundle_attach = esp_crt_bundle_attach;
    cfg.timeout_ms = kHttpTimeoutMs;
    esp_http_client_handle_t c = esp_http_client_init(&cfg);
    if (c == nullptr) {
        err = "http_init";
        return false;
    }
    bool ok = false;
    if (esp_http_client_open(c, 0) != ESP_OK) {
        err = "manifest_connect";
    } else {
        esp_http_client_fetch_headers(c);
        const int status = esp_http_client_get_status_code(c);
        if (status != 200) {
            err = "manifest_http_" + std::to_string(status);
        } else {
            char buf[512];
            int n;
            while ((n = esp_http_client_read(c, buf, sizeof buf)) > 0) {
                body.append(buf, n);
                if (static_cast<int>(body.size()) > kManifestMax) {
                    break;
                }
            }
            if (static_cast<int>(body.size()) > kManifestMax) {
                err = "manifest_too_large";
            } else if (n < 0) {
                err = "manifest_read";
            } else {
                ok = true;
            }
        }
    }
    esp_http_client_close(c);
    esp_http_client_cleanup(c);
    return ok;
}

bool is_hex64(const char* s)
{
    if (s == nullptr || std::strlen(s) != 64) {
        return false;
    }
    for (int i = 0; i < 64; ++i) {
        const char c = s[i];
        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) {
            return false;
        }
    }
    return true;
}

// Manifest: {"device_type":"pengy-c","chip":"esp32s3","version":"2026-11-26_01",
//            "url":"https://.../file.bin","size":123456,"sha256":"<64 hex>"}
bool parse_manifest(const std::string& text, Manifest& m, std::string& err)
{
    cJSON* root = cJSON_Parse(text.c_str());
    if (root == nullptr) {
        err = "manifest_json";
        return false;
    }
    const cJSON* type = cJSON_GetObjectItemCaseSensitive(root, "device_type");
    const cJSON* chip = cJSON_GetObjectItemCaseSensitive(root, "chip");
    const cJSON* ver = cJSON_GetObjectItemCaseSensitive(root, "version");
    const cJSON* url = cJSON_GetObjectItemCaseSensitive(root, "url");
    const cJSON* size = cJSON_GetObjectItemCaseSensitive(root, "size");
    const cJSON* sha = cJSON_GetObjectItemCaseSensitive(root, "sha256");

    if (!cJSON_IsString(type) || std::strcmp(type->valuestring, "pengy-c") != 0) {
        err = "manifest_device_type";
    } else if (!cJSON_IsString(chip) || std::strcmp(chip->valuestring, CONFIG_IDF_TARGET) != 0) {
        err = "manifest_chip";
    } else if (!cJSON_IsString(ver) || !version_is_valid(ver->valuestring)) {
        err = "manifest_version";
    } else if (!cJSON_IsString(url) || std::strncmp(url->valuestring, "https://", 8) != 0) {
        err = "manifest_url";
    } else if (!cJSON_IsNumber(size) || size->valuedouble <= 0) {
        err = "manifest_size";
    } else if (!cJSON_IsString(sha) || !is_hex64(sha->valuestring)) {
        err = "manifest_sha256";
    }

    if (err.empty()) {
        m.version = ver->valuestring;
        m.url = url->valuestring;
        m.sha256 = sha->valuestring;
        m.size = static_cast<int>(size->valuedouble);
    }
    cJSON_Delete(root);
    return err.empty();
}

// SHA-256 of the first `size` bytes written to the partition (= exactly the .bin file).
bool partition_sha256_matches(const esp_partition_t* part, int size, const std::string& expected)
{
    mbedtls_sha256_context ctx;
    mbedtls_sha256_init(&ctx);
    mbedtls_sha256_starts(&ctx, 0);
    uint8_t buf[1024];
    bool ok = true;
    for (int off = 0; off < size; off += sizeof buf) {
        const int n = (size - off) < static_cast<int>(sizeof buf) ? (size - off) : static_cast<int>(sizeof buf);
        if (esp_partition_read(part, off, buf, n) != ESP_OK) {
            ok = false;
            break;
        }
        mbedtls_sha256_update(&ctx, buf, n);
    }
    uint8_t digest[32];
    mbedtls_sha256_finish(&ctx, digest);
    mbedtls_sha256_free(&ctx);
    if (!ok) {
        return false;
    }

    char hex[65];
    for (int i = 0; i < 32; ++i) {
        std::snprintf(&hex[i * 2], 3, "%02x", digest[i]);
    }
    return expected == hex;
}

// Downloads and activates the image. Returns "" on success, otherwise the reason.
std::string download_and_apply(const Manifest& m)
{
    const esp_partition_t* part = esp_ota_get_next_update_partition(nullptr);
    if (part == nullptr) {
        return "no_ota_partition";
    }
    if (m.size > static_cast<int>(part->size)) {
        return "image_too_large";
    }

    esp_http_client_config_t http = {};
    http.url = m.url.c_str();
    http.crt_bundle_attach = esp_crt_bundle_attach;
    http.timeout_ms = kHttpTimeoutMs;
    http.keep_alive_enable = true;

    esp_https_ota_config_t cfg = {};
    cfg.http_config = &http;

    esp_https_ota_handle_t h = nullptr;
    if (esp_https_ota_begin(&cfg, &h) != ESP_OK) {
        return "download_begin";
    }

    esp_app_desc_t desc = {};
    if (esp_https_ota_get_img_desc(h, &desc) != ESP_OK || m.version != desc.version) {
        esp_https_ota_abort(h);
        return "image_version_mismatch";
    }

    esp_err_t err;
    while ((err = esp_https_ota_perform(h)) == ESP_ERR_HTTPS_OTA_IN_PROGRESS) {
        // esp_https_ota_perform reads one block and returns
    }
    if (err != ESP_OK || !esp_https_ota_is_complete_data_received(h)) {
        esp_https_ota_abort(h);
        return "download_incomplete";
    }
    if (esp_https_ota_get_image_len_read(h) != m.size) {
        esp_https_ota_abort(h);
        return "size_mismatch";
    }
    if (!partition_sha256_matches(part, m.size, m.sha256)) {
        esp_https_ota_abort(h);
        return "sha256_mismatch";
    }
    if (esp_https_ota_finish(h) != ESP_OK) {
        return "image_invalid";
    }
    return "";
}

void ota_task(void* arg)
{
    Job* job = static_cast<Job*>(arg);
    report(job->request_id, "accepted");

    std::string err;
    std::string body;
    Manifest m;
    if (http_get_small(job->manifest_url, body, err) && parse_manifest(body, m, err)) {
        if (!version_is_newer(m.version.c_str(), esp_app_get_description()->version)) {
            report(job->request_id, "up_to_date", m.version.c_str());
        } else {
            report(job->request_id, "downloading", m.version.c_str());
            err = download_and_apply(m);
            if (err.empty()) {
                // Only now: a reset during the download must not look like a rollback.
                save_pending(job->request_id, m.version);
                report(job->request_id, "rebooting", m.version.c_str());
                vTaskDelay(pdMS_TO_TICKS(3000));  // so the status reaches the broker
                esp_restart();
            }
        }
    }
    if (!err.empty()) {
        report(job->request_id, "failed", err.c_str());
    }

    delete job;
    s_running = false;
    vTaskDelete(nullptr);
}

}  // namespace

void ota_init()
{
    const esp_partition_t* invalid = esp_ota_get_last_invalid_partition();
    esp_app_desc_t desc = {};
    if (invalid != nullptr && esp_ota_get_partition_description(invalid, &desc) == ESP_OK) {
        s_last_invalid = desc.version;
    }

    const esp_partition_t* running = esp_ota_get_running_partition();
    esp_ota_img_states_t state;
    if (esp_ota_get_state_partition(running, &state) == ESP_OK && state == ESP_OTA_IMG_PENDING_VERIFY) {
        s_trial = true;
        ESP_LOGW(TAG, "trial boot of %s, waiting for health check", esp_app_get_description()->version);
        return;
    }
    const Pending p = read_pending();
    if (p.present || !p.request_id.empty()) {
        // Older firmware stored only the request ID; then the rejected partition tells the version.
        s_rolled_back = true;
        s_rolled_back_from = p.present ? p.version : s_last_invalid;
        s_rolled_back_request = p.request_id;
        ESP_LOGW(TAG, "rolled back: %s was not confirmed, running %s", p.version.c_str(),
                 esp_app_get_description()->version);
    }
}

bool ota_trial_pending()
{
    return s_trial;
}

void ota_trial_tick(bool healthy, uint32_t uptime)
{
    if (!s_trial) {
        if (!s_rolled_back || !healthy) {
            return;
        }
        if (s_rolled_back_msg > 0 && mqtt_acked(s_rolled_back_msg)) {
            take_request_id();  // erased only once the broker has the report
            s_rolled_back = false;
            return;
        }
        if (uptime >= s_rolled_back_next_s) {
            s_rolled_back_msg = report(s_rolled_back_request, "rolled_back",
                                       s_rolled_back_from.empty() ? nullptr : s_rolled_back_from.c_str());
            s_rolled_back_next_s = uptime + kRolledBackRetryS;
        }
        return;
    }
    if (healthy && uptime >= kTrialConfirmAfterS) {
        esp_ota_mark_app_valid_cancel_rollback();
        s_trial = false;
        report(take_request_id(), "confirmed", esp_app_get_description()->version);
    } else if (uptime >= kTrialGiveUpAfterS) {
        ESP_LOGE(TAG, "trial not confirmed in time, rolling back");
        esp_ota_mark_app_invalid_rollback_and_reboot();
    }
}

void ota_request(const std::string& manifest_url_template, const std::string& request_id)
{
    if (manifest_url_template.empty()) {
        report(request_id, "rejected", "no_manifest_url");
        return;
    }
    if (s_trial) {
        report(request_id, "rejected", "trial_pending");
        return;
    }
    if (s_running.exchange(true)) {
        report(request_id, "rejected", "busy");
        return;
    }

    std::string url = manifest_url_template;
    const size_t pos = url.find("{chip}");
    if (pos != std::string::npos) {
        url.replace(pos, 6, CONFIG_IDF_TARGET);
    }

    Job* job = new Job{url, request_id};
    s_started_s = uptime_s();
    if (xTaskCreate(ota_task, "ota", 8192, job, 4, nullptr) != pdPASS) {
        delete job;
        s_running = false;
        report(request_id, "rejected", "no_memory");
    }
}

bool ota_running()
{
    return s_running;
}

uint32_t ota_running_seconds()
{
    return s_running ? uptime_s() - s_started_s : 0;
}

const char* ota_last_invalid_version()
{
    return s_last_invalid.c_str();
}

const char* ota_app_state()
{
    esp_ota_img_states_t state;
    if (esp_ota_get_state_partition(esp_ota_get_running_partition(), &state) != ESP_OK) {
        return "undefined";
    }
    switch (state) {
    case ESP_OTA_IMG_VALID: return "valid";
    case ESP_OTA_IMG_PENDING_VERIFY: return "pending_verify";
    case ESP_OTA_IMG_NEW: return "new";
    case ESP_OTA_IMG_INVALID: return "invalid";
    case ESP_OTA_IMG_ABORTED: return "aborted";
    default: return "undefined";
    }
}
