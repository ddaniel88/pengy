// Tests for the sps30_diag command and the SPS30 diagnostic probe (fake sensor, no I2C).
#include <cmath>
#include <cstring>
#include <string>

#include "app_config.h"
#include "cJSON.h"
#include "commands.h"
#include "sps30_probe.h"
#include "unity.h"

namespace {

class FakeSps30 : public Sps30Port {
public:
    bool is_measuring = true;
    int ready = 1;
    double pm[4] = {3.1, 4.2, 4.8, 5.0};
    bool pm25_crc_bad = false;
    int stops = 0;
    int resets = 0;
    int starts = 0;
    int cleans = 0;

    bool read_version(int& major, int& minor) override
    {
        major = 2;
        minor = 3;
        return true;
    }
    bool read_product(std::string& out) override
    {
        out = "00080000";
        return true;
    }
    bool read_serial(std::string& out) override
    {
        out = "TESTSERIAL";
        return true;
    }
    bool read_cleaning_interval(uint32_t& seconds) override
    {
        seconds = 604800;
        return true;
    }
    bool read_status(uint32_t& raw) override
    {
        raw = 0;
        return true;
    }
    int data_ready() override { return ready; }
    bool read_frame(Sps30Frame& f) override
    {
        for (int i = 0; i < kSps30FrameValues; ++i) {
            f.value[i] = i < 4 ? pm[i] : 10.0 + i;
            f.crc_ok[i] = true;
        }
        if (pm25_crc_bad) {
            f.crc_ok[1] = false;
        }
        return true;
    }
    bool stop_measurement() override
    {
        ++stops;
        is_measuring = false;
        return true;
    }
    bool reset_sensor() override
    {
        ++resets;
        is_measuring = false;
        return true;
    }
    bool start_measurement() override
    {
        ++starts;
        is_measuring = true;
        return true;
    }
    bool start_fan_cleaning() override
    {
        ++cleans;
        return is_measuring;
    }
    bool measuring() const override { return is_measuring; }
};

Sps30Request req(Sps30Action action, const char* test_id, int32_t seq)
{
    Sps30Request r;
    r.action = action;
    std::strncpy(r.test_id, test_id, sizeof r.test_id - 1);
    r.seq = seq;
    return r;
}

// Ticks every 3 s (the sampler period) until a report is waiting; returns it parsed.
cJSON* run_until_report(Sps30Probe& p, FakeSps30& port, int64_t& now)
{
    std::string json;
    for (int i = 0; i < 200; ++i) {
        p.tick(port, now);
        if (p.take_report(json)) {
            return cJSON_Parse(json.c_str());
        }
        now += 3000;
    }
    return nullptr;
}

cJSON* take(Sps30Probe& p)
{
    std::string json;
    return p.take_report(json) ? cJSON_Parse(json.c_str()) : nullptr;
}

const char* str(const cJSON* o, const char* key)
{
    const cJSON* v = cJSON_GetObjectItemCaseSensitive(o, key);
    return cJSON_IsString(v) ? v->valuestring : "";
}

const cJSON* obj(const cJSON* o, const char* key)
{
    return cJSON_GetObjectItemCaseSensitive(o, key);
}

AppConfig cfg_with_token()
{
    AppConfig c;
    c.ota_token = "tajna";
    return c;
}

}  // namespace

// --- command parsing ---

void test_command_sps30_diag_parse()
{
    AppConfig c = cfg_with_token();
    const Command ok = command_parse(
        R"({"op":"sps30_diag","token":"tajna","action":"clean","test_id":"kow-1","seq":1765280000})", c);
    TEST_ASSERT_EQUAL(static_cast<int>(CommandOp::Sps30Diag), static_cast<int>(ok.op));
    TEST_ASSERT_EQUAL(static_cast<int>(Sps30Action::Clean), static_cast<int>(ok.sps30.action));
    TEST_ASSERT_EQUAL_STRING("kow-1", ok.sps30.test_id);
    TEST_ASSERT_EQUAL(1765280000, ok.sps30.seq);

    const char* bad[] = {
        R"({"op":"sps30_diag","token":"x","action":"observe","test_id":"t","seq":1})",       // token
        R"({"op":"sps30_diag","action":"observe","test_id":"t","seq":1})",                   // no token
        R"({"op":"sps30_diag","token":"tajna","action":"erase","test_id":"t","seq":1})",     // action
        R"({"op":"sps30_diag","token":"tajna","action":"observe","test_id":"","seq":1})",    // test_id
        R"({"op":"sps30_diag","token":"tajna","action":"observe","test_id":"12345678901234567890123456789012345678901","seq":1})",
        R"({"op":"sps30_diag","token":"tajna","action":"observe","test_id":"t","seq":0})",   // seq
        R"({"op":"sps30_diag","token":"tajna","action":"observe","test_id":"t","seq":1.5})",
        R"({"op":"sps30_diag","token":"tajna","action":"observe","test_id":"t","seq":2147483647})",
        R"({"op":"sps30_diag","token":"tajna","action":"observe","test_id":"t","seq":"5"})",
    };
    for (const char* json : bad) {
        TEST_ASSERT_EQUAL_MESSAGE(static_cast<int>(CommandOp::None), static_cast<int>(command_parse(json, c).op), json);
    }
    c.ota_enabled = false;
    TEST_ASSERT_EQUAL(static_cast<int>(CommandOp::None),
                      static_cast<int>(command_parse(
                          R"({"op":"sps30_diag","token":"tajna","action":"observe","test_id":"t","seq":1})", c).op));
}

// --- probe ---

void test_sps30_observe_reports_without_touching_sensor()
{
    FakeSps30 port;
    Sps30Probe p(true);
    int64_t now = 1000;
    p.request(req(Sps30Action::Observe, "t1", 1), port, now);
    TEST_ASSERT_TRUE(p.pm_paused(now));
    cJSON* r = run_until_report(p, port, now);
    TEST_ASSERT_NOT_NULL(r);
    TEST_ASSERT_FALSE(p.pm_paused(now));
    TEST_ASSERT_EQUAL_STRING("t1", str(r, "test_id"));
    TEST_ASSERT_EQUAL_STRING("observe", str(r, "phase"));
    TEST_ASSERT_EQUAL_STRING("complete", str(r, "outcome"));
    const cJSON* info = obj(r, "info");
    TEST_ASSERT_EQUAL(2, cJSON_GetArraySize(obj(info, "firmware")));
    TEST_ASSERT_EQUAL_STRING("TESTSERIAL", str(info, "serial"));
    TEST_ASSERT_EQUAL(604800, obj(info, "auto_cleaning_interval_s")->valueint);
    TEST_ASSERT_TRUE(cJSON_IsObject(obj(info, "status_before")));
    TEST_ASSERT_TRUE(cJSON_IsObject(obj(info, "status_after")));
    const cJSON* samples = obj(r, "samples");
    TEST_ASSERT_EQUAL(10, obj(samples, "accepted")->valueint);
    TEST_ASSERT_FLOAT_WITHIN(0.001, 4.2, obj(obj(samples, "result"), "pm2_5")->valuedouble);
    TEST_ASSERT_EQUAL(10, cJSON_GetArraySize(obj(r, "raw_all")));
    TEST_ASSERT_EQUAL(10, cJSON_GetArraySize(obj(r, "raw_columns")));
    TEST_ASSERT_EQUAL(0, port.stops + port.resets + port.starts + port.cleans);
    cJSON_Delete(r);
}

void test_sps30_clean_only_after_delivered_observe()
{
    FakeSps30 port;
    Sps30Probe p(true);
    int64_t now = 0;

    // No session yet: refused, short form with seq.
    p.request(req(Sps30Action::Clean, "t1", 1), port, now);
    cJSON* r = take(p);
    TEST_ASSERT_EQUAL_STRING("refused", str(r, "outcome"));
    TEST_ASSERT_EQUAL(1, obj(r, "seq")->valueint);
    cJSON_Delete(r);
    p.delivered(true);

    // observe report not delivered (given up after retries): clean is still refused.
    p.request(req(Sps30Action::Observe, "t1", 2), port, now);
    cJSON_Delete(run_until_report(p, port, now));
    p.delivered(false);
    p.request(req(Sps30Action::Clean, "t1", 3), port, now);
    r = take(p);
    TEST_ASSERT_EQUAL_STRING("refused", str(r, "outcome"));
    cJSON_Delete(r);
    p.delivered(true);
    TEST_ASSERT_EQUAL(0, port.cleans);

    // New session, delivered observe: clean runs once.
    p.request(req(Sps30Action::Observe, "t2", 4), port, now);
    cJSON_Delete(run_until_report(p, port, now));
    p.delivered(true);
    const int64_t clean_at = now;
    p.request(req(Sps30Action::Clean, "t2", 5), port, now);
    p.tick(port, now);
    TEST_ASSERT_EQUAL(1, port.cleans);
    TEST_ASSERT_TRUE(p.pm_paused(clean_at + 39000));
    r = run_until_report(p, port, now);
    TEST_ASSERT_EQUAL_STRING("clean", str(r, "phase"));
    TEST_ASSERT_EQUAL_STRING("complete", str(r, "outcome"));
    TEST_ASSERT_TRUE(cJSON_IsTrue(obj(obj(r, "info"), "cleaning_command_sent")));
    TEST_ASSERT_EQUAL(40000, obj(obj(r, "info"), "cleaning_and_settling_ms")->valueint);
    TEST_ASSERT_TRUE(now >= clean_at + 40000);  // frames only after cleaning + settling
    cJSON_Delete(r);
    p.delivered(true);

    // Once per session.
    p.request(req(Sps30Action::Clean, "t2", 6), port, now);
    r = take(p);
    TEST_ASSERT_EQUAL_STRING("refused", str(r, "outcome"));
    cJSON_Delete(r);
    TEST_ASSERT_EQUAL(1, port.cleans);
}

void test_sps30_reset_only_after_delivered_restart()
{
    FakeSps30 port;
    Sps30Probe p(true);
    int64_t now = 0;
    p.request(req(Sps30Action::Observe, "t", 1), port, now);
    cJSON_Delete(run_until_report(p, port, now));
    p.delivered(true);

    p.request(req(Sps30Action::Reset, "t", 2), port, now);
    cJSON* r = take(p);
    TEST_ASSERT_EQUAL_STRING("refused", str(r, "outcome"));
    cJSON_Delete(r);
    p.delivered(true);

    p.request(req(Sps30Action::Restart, "t", 3), port, now);
    r = run_until_report(p, port, now);
    TEST_ASSERT_EQUAL_STRING("restart", str(r, "phase"));
    TEST_ASSERT_EQUAL_STRING("complete", str(r, "outcome"));
    TEST_ASSERT_TRUE(cJSON_IsTrue(obj(obj(r, "info"), "stop_sent")));
    TEST_ASSERT_TRUE(cJSON_IsTrue(obj(obj(r, "info"), "start_sent")));
    TEST_ASSERT_EQUAL(1, port.stops);
    TEST_ASSERT_EQUAL(1, port.starts);
    cJSON_Delete(r);
    p.delivered(true);

    p.request(req(Sps30Action::Reset, "t", 4), port, now);
    r = run_until_report(p, port, now);
    TEST_ASSERT_EQUAL_STRING("reset", str(r, "phase"));
    TEST_ASSERT_EQUAL_STRING("complete", str(r, "outcome"));
    TEST_ASSERT_EQUAL(1, port.resets);
    TEST_ASSERT_EQUAL(2, port.starts);
    TEST_ASSERT_TRUE(port.is_measuring);
    cJSON_Delete(r);
}

void test_sps30_rejected_frames_stay_in_raw_trace()
{
    FakeSps30 port;
    port.pm[0] = 0.4;  // PM1, PM2.5 and PM10 all < 1: PM rule rejects the frame
    port.pm[1] = 0.6;
    port.pm[2] = 0.8;
    port.pm[3] = 0.9;
    Sps30Probe p(true);
    int64_t now = 0;
    p.request(req(Sps30Action::Observe, "t", 1), port, now);
    cJSON* r = run_until_report(p, port, now);
    const cJSON* samples = obj(r, "samples");
    TEST_ASSERT_EQUAL(0, obj(samples, "accepted")->valueint);
    TEST_ASSERT_TRUE(cJSON_IsTrue(obj(samples, "range_rejected")));
    TEST_ASSERT_TRUE(cJSON_IsNull(obj(samples, "result")));  // no zero, no old value
    const cJSON* row = cJSON_GetArrayItem(obj(samples, "raw_pm"), 0);
    TEST_ASSERT_FLOAT_WITHIN(0.0001, 0.6, cJSON_GetArrayItem(row, 1)->valuedouble);
    TEST_ASSERT_TRUE(cJSON_IsFalse(cJSON_GetArrayItem(row, 4)));
    TEST_ASSERT_EQUAL(10, cJSON_GetArraySize(obj(r, "raw_all")));
    cJSON_Delete(r);
    p.delivered(true);

    // Above 1000 and NaN are rejected too; NaN is kept as the string "nan", bad CRC as null.
    port.pm[0] = 3.0;
    port.pm[1] = 1500.0;
    port.pm[2] = NAN;
    port.pm25_crc_bad = false;
    p.request(req(Sps30Action::Observe, "u", 2), port, now);
    r = run_until_report(p, port, now);
    samples = obj(r, "samples");
    TEST_ASSERT_EQUAL(0, obj(samples, "accepted")->valueint);
    row = cJSON_GetArrayItem(obj(r, "raw_all"), 0);
    TEST_ASSERT_EQUAL(1500, cJSON_GetArrayItem(row, 1)->valueint);
    TEST_ASSERT_EQUAL_STRING("nan", cJSON_GetArrayItem(row, 2)->valuestring);
    cJSON_Delete(r);
    p.delivered(true);

    port.pm[1] = 4.0;
    port.pm[2] = 5.0;
    port.pm25_crc_bad = true;
    p.request(req(Sps30Action::Observe, "v", 3), port, now);
    r = run_until_report(p, port, now);
    samples = obj(r, "samples");
    TEST_ASSERT_EQUAL(0, obj(samples, "accepted")->valueint);
    TEST_ASSERT_EQUAL(10, obj(samples, "crc_bad")->valueint);
    TEST_ASSERT_TRUE(cJSON_IsNull(cJSON_GetArrayItem(cJSON_GetArrayItem(obj(r, "raw_all"), 0), 1)));
    cJSON_Delete(r);
}

void test_sps30_cancel_timeout_and_failed_clean()
{
    FakeSps30 port;
    Sps30Probe p(true);
    int64_t now = 0;

    // Never ready: after 20 attempts the phase ends with complete and no samples.
    port.ready = 0;
    p.request(req(Sps30Action::Observe, "t", 1), port, now);
    cJSON* r = run_until_report(p, port, now);
    TEST_ASSERT_EQUAL_STRING("complete", str(r, "outcome"));
    TEST_ASSERT_EQUAL(20, obj(obj(r, "ready"), "no")->valueint);
    TEST_ASSERT_TRUE(cJSON_IsNull(obj(obj(r, "samples"), "result")));
    cJSON_Delete(r);
    p.delivered(true);

    // Cancel only from the same session; another test_id is refused.
    p.request(req(Sps30Action::Observe, "a", 2), port, now);
    p.request(req(Sps30Action::Cancel, "b", 3), port, now);
    r = take(p);
    TEST_ASSERT_EQUAL_STRING("refused", str(r, "outcome"));
    cJSON_Delete(r);
    p.delivered(true);
    TEST_ASSERT_TRUE(p.active());
    p.request(req(Sps30Action::Cancel, "a", 4), port, now);
    r = take(p);
    TEST_ASSERT_EQUAL_STRING("cancelled", str(r, "outcome"));
    TEST_ASSERT_FALSE(p.active());
    cJSON_Delete(r);
    p.delivered(true);

    // A phase that cannot finish in time ends with timeout.
    p.request(req(Sps30Action::Observe, "c", 5), port, now);
    p.tick(port, now);
    now += Sps30Probe::kPhaseTimeoutMs;
    p.tick(port, now);
    r = take(p);
    TEST_ASSERT_EQUAL_STRING("timeout", str(r, "outcome"));
    cJSON_Delete(r);
    p.delivered(true);

    // Clean while the sensor is not measuring: command_failed, no cleaning command.
    port.ready = 1;
    p.request(req(Sps30Action::Observe, "d", 6), port, now);
    cJSON_Delete(run_until_report(p, port, now));
    p.delivered(true);
    port.is_measuring = false;
    p.request(req(Sps30Action::Clean, "d", 7), port, now);
    p.tick(port, now);
    r = take(p);
    TEST_ASSERT_EQUAL_STRING("command_failed", str(r, "outcome"));
    TEST_ASSERT_EQUAL_STRING("not_measuring", str(obj(r, "info"), "intervene_error"));
    TEST_ASSERT_EQUAL(0, port.cleans);
    TEST_ASSERT_FALSE(p.pm_paused(now));
    cJSON_Delete(r);
}
