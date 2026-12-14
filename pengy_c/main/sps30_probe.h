// On-demand SPS30 diagnostics and service actions ("sps30_diag" command).
//
// Same protocol and report as the MicroPython version (c3_mini/sensors/sps30_probe.py,
// sps30_service.py), so the same tool (c3_mini/tools/rico_mqtt.py) works with both:
//
//   observe  starts a new session (test_id): reads firmware version, product, serial,
//            auto-cleaning interval and status register, takes up to 10 frames, reports.
//            Does not change the sensor state.
//   restart  stop measurement -> start (30 s settling) -> frames -> report
//   reset    soft reset of the sensor -> start (30 s settling) -> frames -> report
//   clean    manual fan cleaning -> 40 s cleaning + settling -> frames -> report
//   cancel   ends the current phase with outcome "cancelled"
//
// restart, reset and clean are accepted only in the same session after the observe report
// was delivered, each at most once per session; reset only after a delivered restart report.
// While a phase runs, and for 40 s after the clean command, the sampler does not use
// SPS30 values for the minute (other sensors keep working); missing PM is never
// replaced with zeros or old values.
//
// The class has no ESP-IDF dependency: time is passed in, hardware access goes through
// Sps30Port. It runs in the sampler task (the only task that uses I2C).
#pragma once

#include <cstdint>
#include <string>

constexpr int kSps30FrameValues = 10;  // pm1, pm2_5, pm4, pm10, nc0_5, nc1, nc2_5, nc4, nc10, size_um

struct Sps30Frame {
    double value[kSps30FrameValues] = {};
    bool crc_ok[kSps30FrameValues] = {};
};

// Hardware operations the probe needs. Each returns false on an I2C or CRC error.
class Sps30Port {
public:
    virtual ~Sps30Port() = default;
    virtual bool read_version(int& major, int& minor) = 0;
    virtual bool read_product(std::string& out) = 0;
    virtual bool read_serial(std::string& out) = 0;
    virtual bool read_cleaning_interval(uint32_t& seconds) = 0;
    virtual bool read_status(uint32_t& raw) = 0;
    // 1 = data ready, 0 = not ready, -1 = I2C error, -2 = CRC/format error
    virtual int data_ready() = 0;
    // Reads one frame; a field with a bad CRC has crc_ok=false. false = I2C error.
    virtual bool read_frame(Sps30Frame& out) = 0;
    virtual bool stop_measurement() = 0;
    virtual bool reset_sensor() = 0;
    virtual bool start_measurement() = 0;
    virtual bool start_fan_cleaning() = 0;
    virtual bool measuring() const = 0;
};

enum class Sps30Action : uint8_t { Observe, Restart, Reset, Clean, Cancel };

const char* sps30_action_name(Sps30Action a);
bool sps30_action_parse(const char* name, Sps30Action& out);

struct Sps30Request {
    Sps30Action action = Sps30Action::Observe;
    char test_id[41] = {};
    int32_t seq = 0;
};

struct cJSON;

class Sps30Probe {
public:
    static constexpr int64_t kStartSettleMs = 30000;
    static constexpr int64_t kCleaningSettleMs = 40000;
    static constexpr int64_t kPhaseTimeoutMs = 120000;
    static constexpr int64_t kCleanTimeoutMs = 180000;
    static constexpr int64_t kStepMs = 2000;
    static constexpr int kMaxFrames = 10;
    static constexpr int kMaxReadyAttempts = 20;
    static constexpr int kMaxTraceRows = 16;

    explicit Sps30Probe(bool trim = true) : trim_(trim) {}
    ~Sps30Probe();
    Sps30Probe(const Sps30Probe&) = delete;
    Sps30Probe& operator=(const Sps30Probe&) = delete;

    // A validated command (token, seq already checked). Either starts a phase or
    // prepares a "refused" report (only if the report slot is free, as in MicroPython).
    void request(const Sps30Request& r, Sps30Port& port, int64_t now_ms);

    // One step; called on every sampler tick (also when nothing is running).
    void tick(Sps30Port& port, int64_t now_ms);

    // true while a phase runs or during cleaning + settling: SPS30 values are not used.
    bool pm_paused(int64_t now_ms) const;
    bool active() const { return active_; }

    // Report waiting to be sent (JSON object, the value of "sensor_diagnostics.Sps30Sensor").
    // Returns false if there is none or the previous one is still being sent.
    bool take_report(std::string& json);
    // Result of sending the last handed-out report (true = acknowledged by the broker,
    // false = given up). Only a delivered "complete" report unlocks the next action.
    void delivered(bool ok);
    bool report_outstanding() const { return slot_state_ != SlotState::Empty || has_deferred_; }

private:
    enum class Stage : uint8_t { Info, Intervene, Start, Ready };
    enum class SlotState : uint8_t { Empty, Ready, Sending };

    struct Report {
        std::string json;
        bool phase = false;     // false = "refused"
        Sps30Action action = Sps30Action::Observe;
        bool complete = false;
    };

    void begin_phase(Sps30Action phase, Sps30Port& port, int64_t now_ms);
    void finish(const char* outcome);
    void step_info(Sps30Port& port);
    bool step_intervene(Sps30Port& port, int64_t now_ms);
    bool step_start(Sps30Port& port, int64_t now_ms);
    void step_ready(Sps30Port& port, int64_t now_ms);
    void read_status(Sps30Port& port, const char* key);
    void add_frame(const Sps30Frame& f);
    void refuse(const Sps30Request& r);
    void put_report(Report&& r);
    void clear_phase_json();

    bool trim_;

    // session
    bool has_session_ = false;
    std::string test_id_;
    bool baseline_sent_ = false;
    bool restart_sent_ = false;
    bool used_restart_ = false;
    bool used_reset_ = false;
    bool used_clean_ = false;
    int64_t pm_resume_ms_ = -1;  // end of cleaning + settling

    // current phase
    bool active_ = false;
    Sps30Action phase_ = Sps30Action::Observe;
    Stage stage_ = Stage::Info;
    int64_t next_ms_ = 0;
    int64_t deadline_ms_ = 0;
    bool version_known_ = false;
    int fw_major_ = 0;
    int fw_minor_ = 0;
    int attempts_ = 0;
    int ready_yes_ = 0;
    int ready_no_ = 0;
    int ready_errors_ = 0;
    int ready_crc_errors_ = 0;
    int crc_bad_all_[kSps30FrameValues] = {};
    int frames_ = 0;
    int accepted_ = 0;
    int crc_bad_frames_ = 0;
    int read_errors_ = 0;
    bool range_rejected_ = false;
    double accepted_values_[kMaxFrames][4] = {};
    bool has_minmax_[4] = {};
    double pm_min_[4] = {};
    double pm_max_[4] = {};
    int crc_bad_fields_[4] = {};
    cJSON* info_ = nullptr;
    cJSON* raw_pm_ = nullptr;
    cJSON* raw_all_ = nullptr;

    // one report slot (+ one phase report that finished while a "refused" was being sent)
    SlotState slot_state_ = SlotState::Empty;
    Report slot_;
    bool has_deferred_ = false;
    Report deferred_;
};
