#include "sps30_probe.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <utility>

#include "cJSON.h"
#include "logic/measurement.h"
#include "logic/minute_window.h"

namespace {

const char* const kPmNames[4] = {"pm1", "pm2_5", "pm4", "pm10"};
const char* const kRawColumns[kSps30FrameValues] = {"pm1", "pm2_5", "pm4", "pm10", "nc0_5",
                                                    "nc1", "nc2_5", "nc4", "nc10", "size_um"};
const Field kPmFields[4] = {Field::Pm1, Field::Pm25, Field::Pm4, Field::Pm10};

// The sensor sends float32; print it as the shortest float text (3.6, not 3.5999999046).
double as_float32(double v)
{
    char buf[32];
    std::snprintf(buf, sizeof buf, "%.7g", v);
    return std::strtod(buf, nullptr);
}

// Non-finite values become strings ("nan", "inf", "-inf") so the JSON stays valid,
// like str(value) in the MicroPython version.
cJSON* value_item(double v)
{
    if (std::isnan(v)) {
        return cJSON_CreateString("nan");
    }
    if (std::isinf(v)) {
        return cJSON_CreateString(v > 0 ? "inf" : "-inf");
    }
    return cJSON_CreateNumber(as_float32(v));
}

cJSON* int_array(const int* values, int n)
{
    cJSON* a = cJSON_CreateArray();
    for (int i = 0; i < n; ++i) {
        cJSON_AddItemToArray(a, cJSON_CreateNumber(values[i]));
    }
    return a;
}

}  // namespace

const char* sps30_action_name(Sps30Action a)
{
    switch (a) {
    case Sps30Action::Observe: return "observe";
    case Sps30Action::Restart: return "restart";
    case Sps30Action::Reset: return "reset";
    case Sps30Action::Clean: return "clean";
    case Sps30Action::Cancel: return "cancel";
    }
    return "?";
}

bool sps30_action_parse(const char* name, Sps30Action& out)
{
    static const Sps30Action kAll[] = {Sps30Action::Observe, Sps30Action::Restart, Sps30Action::Reset,
                                       Sps30Action::Clean, Sps30Action::Cancel};
    for (Sps30Action a : kAll) {
        if (std::strcmp(name, sps30_action_name(a)) == 0) {
            out = a;
            return true;
        }
    }
    return false;
}

Sps30Probe::~Sps30Probe()
{
    clear_phase_json();
}

void Sps30Probe::clear_phase_json()
{
    cJSON_Delete(info_);
    cJSON_Delete(raw_pm_);
    cJSON_Delete(raw_all_);
    info_ = raw_pm_ = raw_all_ = nullptr;
}

bool Sps30Probe::pm_paused(int64_t now_ms) const
{
    return active_ || (pm_resume_ms_ >= 0 && now_ms < pm_resume_ms_);
}

void Sps30Probe::request(const Sps30Request& r, Sps30Port& port, int64_t now_ms)
{
    const bool same_session = has_session_ && test_id_ == r.test_id;

    if (r.action == Sps30Action::Observe) {
        if (active_ || pm_paused(now_ms) || report_outstanding()) {
            refuse(r);
            return;
        }
        has_session_ = true;
        test_id_ = r.test_id;
        baseline_sent_ = restart_sent_ = false;
        used_restart_ = used_reset_ = used_clean_ = false;
        begin_phase(Sps30Action::Observe, port, now_ms);
        return;
    }

    if (r.action == Sps30Action::Cancel) {
        if (same_session && active_) {
            finish("cancelled");
        } else {
            refuse(r);
        }
        return;
    }

    bool* used = r.action == Sps30Action::Restart ? &used_restart_
               : r.action == Sps30Action::Reset   ? &used_reset_
                                                  : &used_clean_;
    const bool ok = same_session && !active_ && baseline_sent_ && !*used && !report_outstanding() &&
                    (r.action != Sps30Action::Reset || restart_sent_);
    if (!ok) {
        refuse(r);
        return;
    }
    *used = true;
    begin_phase(r.action, port, now_ms);
}

void Sps30Probe::refuse(const Sps30Request& r)
{
    // One slot, as in MicroPython: while a report waits, a refusal produces no answer.
    if (slot_state_ != SlotState::Empty) {
        return;
    }
    cJSON* root = cJSON_CreateObject();
    cJSON_AddStringToObject(root, "test_id", r.test_id);
    cJSON_AddStringToObject(root, "phase", sps30_action_name(r.action));
    cJSON_AddStringToObject(root, "outcome", "refused");
    cJSON_AddNumberToObject(root, "seq", r.seq);
    char* text = cJSON_PrintUnformatted(root);
    cJSON_Delete(root);
    Report rep;
    if (text != nullptr) {
        rep.json = text;
        cJSON_free(text);
    }
    rep.action = r.action;
    put_report(std::move(rep));
}

void Sps30Probe::put_report(Report&& r)
{
    if (slot_state_ == SlotState::Empty) {
        slot_ = std::move(r);
        slot_state_ = SlotState::Ready;
    } else {
        deferred_ = std::move(r);
        has_deferred_ = true;
    }
}

bool Sps30Probe::take_report(std::string& json)
{
    if (slot_state_ != SlotState::Ready) {
        return false;
    }
    json = slot_.json;
    slot_state_ = SlotState::Sending;
    return true;
}

void Sps30Probe::delivered(bool ok)
{
    if (slot_state_ != SlotState::Sending) {
        return;
    }
    if (ok && slot_.phase && slot_.complete) {
        if (slot_.action == Sps30Action::Observe) {
            baseline_sent_ = true;
        } else if (slot_.action == Sps30Action::Restart) {
            restart_sent_ = true;
        }
    }
    slot_ = Report();
    slot_state_ = SlotState::Empty;
    if (has_deferred_) {
        slot_ = std::move(deferred_);
        deferred_ = Report();
        has_deferred_ = false;
        slot_state_ = SlotState::Ready;
    }
}

void Sps30Probe::begin_phase(Sps30Action phase, Sps30Port& port, int64_t now_ms)
{
    clear_phase_json();
    phase_ = phase;
    active_ = true;
    stage_ = Stage::Info;
    next_ms_ = now_ms;
    deadline_ms_ = now_ms + (phase == Sps30Action::Clean ? kCleanTimeoutMs : kPhaseTimeoutMs);
    version_known_ = false;
    fw_major_ = fw_minor_ = 0;
    attempts_ = ready_yes_ = ready_no_ = ready_errors_ = ready_crc_errors_ = 0;
    frames_ = accepted_ = crc_bad_frames_ = read_errors_ = 0;
    range_rejected_ = false;
    for (int i = 0; i < kSps30FrameValues; ++i) {
        crc_bad_all_[i] = 0;
    }
    for (int i = 0; i < 4; ++i) {
        has_minmax_[i] = false;
        crc_bad_fields_[i] = 0;
    }

    info_ = cJSON_CreateObject();
    raw_pm_ = cJSON_CreateArray();
    raw_all_ = cJSON_CreateArray();
    cJSON_AddBoolToObject(info_, "initial_started", port.measuring());
    cJSON_AddBoolToObject(info_, "boot_reset", false);
    cJSON_AddBoolToObject(info_, "status_cleared", false);
}

void Sps30Probe::tick(Sps30Port& port, int64_t now_ms)
{
    if (!active_) {
        return;
    }
    if (now_ms >= deadline_ms_) {
        finish("timeout");
        return;
    }
    if (now_ms < next_ms_) {
        return;
    }
    switch (stage_) {
    case Stage::Info:
        // Short reads (a few ms each); done in one tick.
        step_info(port);
        stage_ = Stage::Intervene;
        [[fallthrough]];
    case Stage::Intervene:
        if (!step_intervene(port, now_ms)) {
            return;  // waits (next_ms_) or the phase ended
        }
        stage_ = Stage::Start;
        [[fallthrough]];
    case Stage::Start:
        if (!step_start(port, now_ms)) {
            return;
        }
        stage_ = Stage::Ready;
        [[fallthrough]];
    case Stage::Ready:
        step_ready(port, now_ms);
        break;
    }
}

void Sps30Probe::step_info(Sps30Port& port)
{
    int major = 0;
    int minor = 0;
    if (port.read_version(major, minor)) {
        version_known_ = true;
        fw_major_ = major;
        fw_minor_ = minor;
        cJSON* fw = cJSON_AddArrayToObject(info_, "firmware");
        cJSON_AddItemToArray(fw, cJSON_CreateNumber(major));
        cJSON_AddItemToArray(fw, cJSON_CreateNumber(minor));
    } else {
        cJSON_AddStringToObject(info_, "version_error", "i2c");
    }
    std::string text;
    if (port.read_product(text)) {
        cJSON_AddStringToObject(info_, "product", text.c_str());
    } else {
        cJSON_AddStringToObject(info_, "product_error", "i2c");
    }
    if (port.read_serial(text)) {
        cJSON_AddStringToObject(info_, "serial", text.c_str());
    } else {
        cJSON_AddStringToObject(info_, "serial_error", "i2c");
    }
    uint32_t interval = 0;
    if (port.read_cleaning_interval(interval)) {
        cJSON_AddNumberToObject(info_, "auto_cleaning_interval_s", interval);
    } else {
        cJSON_AddStringToObject(info_, "cleaning_interval_error", "i2c");
    }
    read_status(port, "status_before");
}

void Sps30Probe::read_status(Sps30Port& port, const char* key)
{
    cJSON* st = cJSON_AddObjectToObject(info_, key);
    if (!version_known_) {
        cJSON_AddStringToObject(st, "unavailable", "version_unknown");
        return;
    }
    // The status register exists from sensor firmware 2.2 on.
    if (fw_major_ < 2 || (fw_major_ == 2 && fw_minor_ < 2)) {
        cJSON_AddBoolToObject(st, "unsupported", true);
        return;
    }
    uint32_t raw = 0;
    if (!port.read_status(raw)) {
        cJSON_DeleteItemFromObject(info_, key);
        char err[40];
        std::snprintf(err, sizeof err, "%s_error", key);
        cJSON_AddStringToObject(info_, err, "i2c");
        return;
    }
    cJSON_AddNumberToObject(st, "raw", raw);
    cJSON_AddBoolToObject(st, "fan_speed", (raw & (1u << 21)) != 0);
    cJSON_AddBoolToObject(st, "laser", (raw & (1u << 5)) != 0);
    cJSON_AddBoolToObject(st, "fan", (raw & (1u << 4)) != 0);
}

bool Sps30Probe::step_intervene(Sps30Port& port, int64_t now_ms)
{
    switch (phase_) {
    case Sps30Action::Restart:
        if (!port.stop_measurement()) {
            cJSON_AddStringToObject(info_, "intervene_error", "i2c");
            finish("command_failed");
            return false;
        }
        cJSON_AddBoolToObject(info_, "stop_sent", true);
        stage_ = Stage::Start;
        next_ms_ = now_ms + 100;  // the sensor needs a moment after Stop
        return false;
    case Sps30Action::Reset:
        if (!port.reset_sensor()) {
            cJSON_AddStringToObject(info_, "intervene_error", "i2c");
            finish("command_failed");
            return false;
        }
        cJSON_AddBoolToObject(info_, "reset_sent", true);
        stage_ = Stage::Start;
        next_ms_ = now_ms + 100;
        return false;
    case Sps30Action::Clean:
        if (!port.measuring()) {
            cJSON_AddStringToObject(info_, "intervene_error", "not_measuring");
            finish("command_failed");
            return false;
        }
        // A failed write may still have reached the sensor: no retry, and PM stays
        // paused for the whole cleaning + settling time even if the phase is cancelled.
        pm_resume_ms_ = now_ms + kCleaningSettleMs;
        if (!port.start_fan_cleaning()) {
            cJSON_AddStringToObject(info_, "intervene_error", "i2c");
            finish("command_failed");
            return false;
        }
        cJSON_AddBoolToObject(info_, "cleaning_command_sent", true);
        cJSON_AddNumberToObject(info_, "cleaning_and_settling_ms", static_cast<double>(kCleaningSettleMs));
        stage_ = Stage::Ready;
        next_ms_ = now_ms + kCleaningSettleMs;
        return false;
    case Sps30Action::Observe:
    case Sps30Action::Cancel:
        break;
    }
    return true;
}

bool Sps30Probe::step_start(Sps30Port& port, int64_t now_ms)
{
    if (port.measuring()) {
        return true;
    }
    if (!port.start_measurement()) {
        cJSON_AddStringToObject(info_, "start_error", "i2c");
        finish("command_failed");
        return false;
    }
    cJSON_AddBoolToObject(info_, "start_sent", true);
    // Datasheet: settling time up to 30 s at low concentrations.
    stage_ = Stage::Ready;
    next_ms_ = now_ms + kStartSettleMs;
    return false;
}

void Sps30Probe::step_ready(Sps30Port& port, int64_t now_ms)
{
    ++attempts_;
    const int ready = port.data_ready();
    if (ready == 1) {
        ++ready_yes_;
        Sps30Frame f;
        if (port.read_frame(f)) {
            add_frame(f);
        } else {
            ++read_errors_;
        }
    } else if (ready == 0) {
        ++ready_no_;
    } else {
        ++ready_errors_;
        if (ready == -2) {
            ++ready_crc_errors_;
        }
    }
    if (frames_ >= kMaxFrames || attempts_ >= kMaxReadyAttempts) {
        read_status(port, "status_after");
        finish("complete");
        return;
    }
    next_ms_ = now_ms + kStepMs;
}

void Sps30Probe::add_frame(const Sps30Frame& f)
{
    Sample pm;
    bool all_crc = true;
    for (int i = 0; i < kSps30FrameValues; ++i) {
        if (!f.crc_ok[i]) {
            ++crc_bad_all_[i];
        }
    }
    for (int i = 0; i < 4; ++i) {
        if (!f.crc_ok[i]) {
            all_crc = false;
            ++crc_bad_fields_[i];
            continue;
        }
        pm.set(kPmFields[i], f.value[i]);
        if (std::isfinite(f.value[i])) {
            if (!has_minmax_[i]) {
                pm_min_[i] = pm_max_[i] = f.value[i];
                has_minmax_[i] = true;
            } else {
                pm_min_[i] = f.value[i] < pm_min_[i] ? f.value[i] : pm_min_[i];
                pm_max_[i] = f.value[i] > pm_max_[i] ? f.value[i] : pm_max_[i];
            }
        }
    }
    // Same PM rule as the minute (0..1000, finite, not all of PM1/PM2.5/PM10 < 1).
    const bool bad = !pm_sample_valid(pm);
    const bool accepted = !bad && all_crc;
    range_rejected_ = range_rejected_ || bad;
    if (!all_crc) {
        ++crc_bad_frames_;
    }
    if (accepted && accepted_ < kMaxFrames) {
        for (int i = 0; i < 4; ++i) {
            accepted_values_[accepted_][i] = f.value[i];
        }
        ++accepted_;
    }

    // Rejected readings stay in the raw trace: null = bad CRC.
    if (cJSON_GetArraySize(raw_pm_) < kMaxTraceRows) {
        cJSON* row = cJSON_CreateArray();
        for (int i = 0; i < 4; ++i) {
            cJSON_AddItemToArray(row, f.crc_ok[i] ? value_item(f.value[i]) : cJSON_CreateNull());
        }
        cJSON_AddItemToArray(row, cJSON_CreateBool(accepted));
        cJSON_AddItemToArray(raw_pm_, row);
    }
    cJSON* all = cJSON_CreateArray();
    for (int i = 0; i < kSps30FrameValues; ++i) {
        cJSON_AddItemToArray(all, f.crc_ok[i] ? value_item(f.value[i]) : cJSON_CreateNull());
    }
    cJSON_AddItemToArray(raw_all_, all);
    ++frames_;
}

void Sps30Probe::finish(const char* outcome)
{
    cJSON* root = cJSON_CreateObject();
    cJSON_AddStringToObject(root, "test_id", test_id_.c_str());
    cJSON_AddStringToObject(root, "phase", sps30_action_name(phase_));
    cJSON_AddStringToObject(root, "outcome", outcome);
    cJSON_AddItemToObject(root, "info", info_);
    info_ = nullptr;

    cJSON* ready = cJSON_AddObjectToObject(root, "ready");
    cJSON_AddNumberToObject(ready, "yes", ready_yes_);
    cJSON_AddNumberToObject(ready, "no", ready_no_);
    cJSON_AddNumberToObject(ready, "errors", ready_errors_);
    cJSON_AddNumberToObject(root, "ready_crc_errors", ready_crc_errors_);
    cJSON_AddItemToObject(root, "crc_bad_all_fields", int_array(crc_bad_all_, kSps30FrameValues));

    cJSON* samples = cJSON_AddObjectToObject(root, "samples");
    cJSON_AddNumberToObject(samples, "requested", kMaxFrames);
    cJSON_AddBoolToObject(samples, "trim", trim_);
    cJSON_AddNumberToObject(samples, "accepted", accepted_);
    cJSON_AddNumberToObject(samples, "crc_bad", crc_bad_frames_);
    cJSON_AddNumberToObject(samples, "read_errors", read_errors_);
    cJSON_AddBoolToObject(samples, "range_rejected", range_rejected_);
    cJSON_AddItemToObject(samples, "raw_pm", raw_pm_);
    raw_pm_ = nullptr;
    // Average only if no frame of the phase broke the PM rule (as for a minute).
    if (accepted_ > 0 && !range_rejected_) {
        cJSON* result = cJSON_AddObjectToObject(samples, "result");
        for (int i = 0; i < 4; ++i) {
            double v[kMaxFrames];
            for (int k = 0; k < accepted_; ++k) {
                v[k] = accepted_values_[k][i];
            }
            cJSON_AddNumberToObject(result, kPmNames[i], as_float32(trimmed_mean(v, accepted_, trim_)));
        }
    } else {
        cJSON_AddNullToObject(samples, "result");
    }
    cJSON* mins = cJSON_AddArrayToObject(samples, "pm_min");
    cJSON* maxs = cJSON_AddArrayToObject(samples, "pm_max");
    for (int i = 0; i < 4; ++i) {
        cJSON_AddItemToArray(mins, has_minmax_[i] ? value_item(pm_min_[i]) : cJSON_CreateNull());
        cJSON_AddItemToArray(maxs, has_minmax_[i] ? value_item(pm_max_[i]) : cJSON_CreateNull());
    }
    cJSON_AddItemToObject(samples, "crc_bad_fields", int_array(crc_bad_fields_, 4));

    cJSON* columns = cJSON_AddArrayToObject(root, "raw_columns");
    for (const char* c : kRawColumns) {
        cJSON_AddItemToArray(columns, cJSON_CreateString(c));
    }
    cJSON_AddItemToObject(root, "raw_all", raw_all_);
    raw_all_ = nullptr;

    char* text = cJSON_PrintUnformatted(root);
    cJSON_Delete(root);
    Report rep;
    if (text != nullptr) {
        rep.json = text;
        cJSON_free(text);
    }
    rep.phase = true;
    rep.action = phase_;
    rep.complete = std::strcmp(outcome, "complete") == 0;
    put_report(std::move(rep));
    active_ = false;
}
