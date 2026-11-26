# Skipper C3: disabled SC/SPS30/web services omitted to fit HiveMQ TLS.
import network
import socket
import time
import ujson
import machine
import ntptime
import led_status
import os
import gc
import aqi_utils
import pengy_diag as pdiag
from net import mqtt_client
import offline_buffer
from maintenance_handler import MaintenanceHandler
from ota import ota_state
import ota_recovery
ota_manager = None
from sensors.manager import SensorManager
from sensors.factory import create_sensors
from sensors.pm_validation import first_value, PM25_KEYS, PM10_KEYS, sanitize_pm
get_last_sc = None
FIRMWARE_VERSION = '2026-11-13_08'
CONFIG_FILE = 'config.json'
UNIX_EPOCH_OFFSET = 946684800
NTP_SERVERS = ['time.google.com', 'time.cloudflare.com', 'pool.ntp.org', '0.rs.pool.ntp.org', '1.rs.pool.ntp.org']
MINUTE_RAM_LIMIT = 30
minute_ram_buffer = []
config = None
device_meta = {}
sensor_manager = None
last_ntp_sync_ts = 0
_rtc = machine.RTC()

def init_watchdog(cfg: dict):
    """Best-effort WDT init. Returns wdt or None."""
    try:
        wcfg = (cfg or {}).get('watchdog', {})
        enabled = wcfg.get('enabled', True)
        if not enabled:
            print('[WDT] disabled by config')
            return None
        timeout_ms = int(wcfg.get('timeout_ms', 120000) or 120000)
        wdt = machine.WDT(timeout=timeout_ms)
        print('[WDT] enabled, timeout_ms =', timeout_ms)
        return wdt
    except Exception as exc:
        print('[WDT] unavailable/failed:', exc)
        return None

def wdt_feed(wdt):
    try:
        if wdt:
            wdt.feed()
    except Exception:
        pass

def diag_set_stage(stage: str):
    pdiag.set_stage(stage)

def diag_get_stage():
    return pdiag.get_stage()

def diag_clear():
    pdiag.clear_crash()

def load_config():
    try:
        with open(CONFIG_FILE, 'r') as f:
            return ujson.loads(f.read())
    except Exception:
        return None

def wait_for_network_ready(timeout_seconds: int=30, wdt=None) -> bool:
    """
    Čeka da:
    - STA connected
    - ifconfig ima IP/GW/DNS != 0.0.0.0
    - DNS resolve radi (getaddrinfo)
    """
    import network, socket, time
    sta = network.WLAN(network.STA_IF)
    start = time.ticks_ms()
    while time.ticks_diff(time.ticks_ms(), start) < timeout_seconds * 1000:
        wdt_feed(wdt)
        if not sta.isconnected():
            diag_set_stage('SLEEP_MS_NW-')
            time.sleep_ms(300)
            continue
        ip, mask, gw, dns = sta.ifconfig()
        if ip != '0.0.0.0' and gw != '0.0.0.0' and (dns != '0.0.0.0'):
            try:
                socket.getaddrinfo('time.google.com', 123)
                return True
            except OSError:
                pass
        diag_set_stage('SLEEP_MS_NW')
        time.sleep_ms(400)
    return False

def disable_wifi_powersave(sta):
    try:
        sta.config(pm=0)
        print('[WiFi] Power-save OFF (pm=0)')
        return True
    except Exception as e1:
        try:
            sta.config(powersave=False)
            print('[WiFi] Power-save OFF (powersave=False)')
            return True
        except Exception as e2:
            print('[WiFi] Power-save setting unsupported:', e1, '|', e2)
            return False

def _time_is_set() -> bool:
    return time.time() > 100000

def sync_time_utc_once(host: str) -> bool:
    import socket
    try:
        socket.setdefaulttimeout(5)
    except AttributeError:
        pass
    ntptime.host = host
    try:
        ntptime.settime()
        print('[NTP] synced via', host)
        return True
    except Exception as exc:
        print('[NTP] failed via', host, ':', exc)
        return False

def ensure_time_synced(min_interval_s: int=3600, force: bool=False) -> bool:
    """
    Pozovi pre publish-a / pre SC upload-a.
    - ne blokira boot
    - ne zove NTP prečesto
    """
    global last_ntp_sync_ts
    now = time.time()
    if not force and last_ntp_sync_ts and (now - last_ntp_sync_ts < min_interval_s):
        return _time_is_set()
    if not force and _time_is_set():
        last_ntp_sync_ts = now
        return True
    hosts = NTP_SERVERS
    for h in hosts:
        if sync_time_utc_once(h):
            last_ntp_sync_ts = time.time()
            return True
    return False

def connect_wifi(ssid: str, password: str, timeout_seconds: int=20, wdt=None):
    sta = network.WLAN(network.STA_IF)
    sta.active(True)
    disable_wifi_powersave(sta)
    try:
        sta.disconnect()
    except:
        pass
    if not sta.isconnected():
        try:
            sta.connect(ssid, password)
        except Exception as exc:
            print('WiFi connect error:', exc)
            return (sta, False)
        start = time.time()
        while not sta.isconnected() and time.time() - start < timeout_seconds:
            wdt_feed(wdt)
            diag_set_stage('SLEEP_MS_CN')
            time.sleep(1)
    return (sta, sta.isconnected())

def ensure_wifi_connected(wifi_cfg, sta, wdt=None) -> bool:
    """
    Non-blocking runtime WiFi reconnect:
    - samo jedan pokušaj, bez sleep/backoff spirale
    """
    ssid = wifi_cfg.get('ssid')
    password = wifi_cfg.get('password')
    if not ssid:
        return False
    if sta.isconnected():
        return True
    print('[WiFi] Disconnected → reconnecting (kick)...')
    try:
        sta.disconnect()
    except:
        pass
    try:
        sta.connect(ssid, password)
    except Exception as exc:
        print('[WiFi] connect error:', exc)
        return False
    start = time.time()
    while not sta.isconnected() and time.time() - start < 8:
        wdt_feed(wdt)
        diag_set_stage('SLEEP_MS_WF')
        time.sleep_ms(250)
    ok = sta.isconnected()
    print('[WiFi] Reconnect:', 'OK' if ok else 'FAIL')
    if ok:
        diag_set_stage('WAIT_NET_READY_RECONNECT')
        wait_for_network_ready(timeout_seconds=10, wdt=wdt)
        diag_set_stage('IDLE')
    return ok

def add_minute_to_ram(broker_name: str, topic: str, payload: str):
    global minute_ram_buffer
    minute_ram_buffer.append((broker_name, topic, payload))
    if len(minute_ram_buffer) > MINUTE_RAM_LIMIT:
        minute_ram_buffer.pop(0)

def flush_minute_ram(mqtt_client_instance, cfg, broker_name):
    global minute_ram_buffer
    if not minute_ram_buffer:
        return mqtt_client_instance
    still = []
    failed = False
    for target, topic, payload in minute_ram_buffer:
        if target != broker_name or failed:
            still.append((target, topic, payload))
            continue
        diag_set_stage('FLUSH_RAM_MINUTE_PUBLISH_BEGIN')
        mqtt_client_instance, ok, net_err, _ = mqtt_client.publish(mqtt_client_instance, {'mqtt': cfg}, topic.encode(), payload, retain=False, message_type='minute', from_flush=True)
        if ok:
            diag_set_stage('FLUSH_RAM_MINUTE_PUBLISH_OK')
        elif net_err:
            diag_set_stage('FLUSH_RAM_MINUTE_PUBLISH_NET_ERR')
        else:
            diag_set_stage('FLUSH_RAM_MINUTE_PUBLISH_FAIL')
        if not ok and net_err:
            still.append((target, topic, payload))
            failed = True
    minute_ram_buffer = still
    return mqtt_client_instance

def init_mqtt_clients(config, sensor_manager, uid):
    """
    Connect-on-demand:
    - ne konektujemo MQTT na boot-u
    - samo pripremimo config + runtime state
    """
    mqtt_clients = []

    def add_section(name):
        cfg = config.get(name, {})
        if not cfg.get('enabled', False):
            print(name, 'disabled.')
            return
        mqtt_clients.append({'name': name, 'cfg': cfg, 'client': None, 'next_retry_ts': 0, 'cooldown_s': 15})
    add_section('mqtt_primary')
    add_section('mqtt_secondary')
    ota_slot = None
    sec_opts = config.get('security', {})
    require_secure_ota = sec_opts.get('require_secure_ota', False)
    for entry in mqtt_clients:
        cfg = entry['cfg']
        if not cfg.get('allow_ota_commands', False):
            continue
        if require_secure_ota and (not cfg.get('tls', False)):
            print('[OTA] Ignoring', entry['name'], 'because secure OTA required.')
            continue
        base_topic = cfg.get('base_topic', 'pengy/rs/nis')
        cmd_topic = '{}/{}/cmd/#'.format(base_topic, uid)
        ota_slot = entry
        ota_slot.update({'subscribed': False, 'maintenance': None, 'cmd_topic': cmd_topic, 'next_retry_ts': 0, 'cooldown_s': 30})
        print('[OTA] Will use', entry['name'], 'for OTA commands.')
        break
    return (mqtt_clients, ota_slot)

def publish_to_all(mqtt_clients, ota_slot, config, sensor_manager, uid, payload_dict, msg_type, wdt=None):
    diag_set_stage('MQTT_PREPARE_' + msg_type.upper())
    diag_set_stage('MQTT_JSON_BEGIN_' + msg_type.upper())
    payload = ujson.dumps(payload_dict)
    diag_set_stage('MQTT_JSON_OK_' + msg_type.upper())
    ok_any = False
    for entry in mqtt_clients:
        wdt_feed(wdt)
        diag_set_stage('MQTT_PUBLISH_' + msg_type.upper())
        cfg = entry['cfg']
        topic = '{}/{}/{}'.format(cfg['base_topic'], uid, msg_type)
        diag_set_stage('MQTT_PUBLISH_CALL_' + msg_type.upper())
        diag_set_stage('MQTT_BEFORE_PUBLISH_' + msg_type.upper())
        client, ok, net_err, did_reconnect = _mqtt_publish_entry(entry, uid, topic, payload, retain=cfg.get('retain', False), msg_type=msg_type, from_flush=False)
        diag_set_stage('MQTT_AFTER_PUBLISH_' + msg_type.upper())
        diag_set_stage('MQTT_AFTER_PUBLISH_BEFORE_LOOP_' + msg_type.upper())
        ok_any = ok_any or ok
        if ok and msg_type == 'diag':
            entry['last_diag_ok'] = True
        if not ok and net_err:
            print('[MQTT] Failed on', entry['name'], 'net err')
            if msg_type == 'minute':
                add_minute_to_ram(entry['name'], topic, payload)
        if ota_slot and entry['name'] == ota_slot['name']:
            ota_slot['client'] = client
            if did_reconnect:
                ota_slot['subscribed'] = False
            _ensure_ota_subscribed(ota_slot, config, sensor_manager, uid)
    diag_set_stage('MQTT_AFTER_ALL_' + msg_type.upper())
    diag_set_stage('MQTT_DONE_' + msg_type.upper())
    return ok_any

def _mqtt_publish_entry(entry, uid, topic, payload, retain, msg_type, from_flush=False):
    """
    entry: dict {cfg, client, next_retry_ts, cooldown_s}
    Vraca updated client i ok flag.
    """
    diag_set_stage('MQTT_ENTRY_' + msg_type.upper())
    sta = network.WLAN(network.STA_IF)
    if not sta.isconnected():
        diag_set_stage('MQTT_WIFI_DISCONNECTED')
        return (entry['client'], False, False, False)
    now = time.time()
    if entry['next_retry_ts'] and now < entry['next_retry_ts']:
        diag_set_stage('MQTT_COOLDOWN_SKIP')
        return (entry['client'], False, False, False)
    client, ok, net_err, did_reconnect = mqtt_client.publish(entry['client'], {'mqtt': entry['cfg']}, topic.encode(), payload, retain=retain, message_type=msg_type, from_flush=from_flush)
    entry['client'] = client
    if ok:
        diag_set_stage('MQTT_RESULT_OK_' + msg_type.upper())
    elif net_err:
        diag_set_stage('MQTT_RESULT_NET_ERR_' + msg_type.upper())
    else:
        diag_set_stage('MQTT_RESULT_FAIL_' + msg_type.upper())
    if net_err:
        entry['next_retry_ts'] = now + entry.get('cooldown_s', 15)
    else:
        entry['next_retry_ts'] = 0
    return (client, ok, net_err, did_reconnect)

def _ensure_ota_subscribed(ota_slot, config, sensor_manager, uid):
    """
    Posle reconnect-a ili prvog connect-a:
    - napravi MaintenanceHandler ako treba
    - subscribe na cmd topic
    """
    if not ota_slot or not ota_slot.get('client'):
        return
    if ota_slot.get('maintenance') is None:
        base_topic = ota_slot['cfg'].get('base_topic', 'pengy/rs/nis')
        ota_slot['maintenance'] = MaintenanceHandler(ota_slot['client'], config, sensor_manager, base_topic, uid)
    if not ota_slot.get('subscribed'):
        ok = mqtt_client.setup_downlink(ota_slot['client'], ota_slot['cmd_topic'], ota_slot['maintenance'].handle_command)
        ota_slot['subscribed'] = bool(ok)

def perform_minute_sampling(sensor_manager, samples_per_min, trim_extremes, uid, mqtt_clients, config, external_mgr, now):
    """
    Radi jedan minut merenja (samples_per_min merenja).
    Vraća:
        minute_data_payload (dict)
    """
    measurement = sensor_manager.measure_minute_all(samples_count=samples_per_min, interval_seconds=2, trim_extremes=trim_extremes)
    measurement = sanitize_pm(measurement)
    pm25 = first_value(measurement, PM25_KEYS)
    pm10 = first_value(measurement, PM10_KEYS)
    aqi = aqi_utils.get_aqi_level(pm25=pm25, pm10=pm10)
    led_status.set_aqi_level(aqi)
    supported = sensor_manager.get_supported_fields()
    normalized = {}
    for key in supported:
        if key in measurement and measurement[key] is not None:
            normalized[key] = measurement[key]
    ensure_time_synced(min_interval_s=3600, force=False)
    payload = {'device': uid, 'ts': now, 'data': normalized}
    try:
        external_mgr.send_all(normalized)
    except Exception as exc:
        print('[External] uploader error:', exc)
    return (payload, pm25, pm10)

def add_sensor_diagnostics(payload, manager):
    """Attach optional RAM-only snapshots to an existing diagnostic message."""
    try:
        snapshots = manager.get_diagnostics()
        if snapshots:
            payload['sensor_diagnostics'] = snapshots
    except Exception:
        pass
    try:
        state = ota_state.load_state()
        payload['ota'] = {k: state.get(k) for k in ('state', 'current_version', 'pending_version', 'last_error', 'request_id')}
    except Exception:
        pass

def publish_sps30_capture(manager, ota_slot, uid, wdt=None):
    if not ota_slot or not ota_slot.get('client') or (not ota_slot.get('subscribed')):
        return
    for sensor in manager.sensors:
        capture = getattr(sensor, 'capture', None)
        if capture is None:
            continue
        try:
            report = capture.take_due()
            if report is None:
                return
            report.update(device=uid, fw=FIRMWARE_VERSION)
            topic = '{}/{}/sps30_raw'.format(ota_slot['cfg']['base_topic'], uid)
            wdt_feed(wdt)
            _, ok, _, reconnected = _mqtt_publish_entry(ota_slot, uid, topic, ujson.dumps(report), retain=False, msg_type='sps30_raw', from_flush=True)
            capture.sent(ok)
            if reconnected:
                ota_slot['subscribed'] = False
            wdt_feed(wdt)
        except Exception:
            capture.sent(False)
        return

def calculate_aggregated(measurements, agg_window):
    measurements = [sanitize_pm(m) for m in measurements or [] if m]
    if not measurements:
        return None
    all_keys = set()
    for m in measurements:
        if m:
            all_keys.update(m.keys())
    agg = {}
    for k in all_keys:
        values = [m[k] for m in measurements if m and isinstance(m.get(k), (int, float))]
        agg[k] = sum(values) / len(values) if values else None
    if not agg:
        return None
    now = time.time() + UNIX_EPOCH_OFFSET
    return {'ts': now, 'minutes': agg_window, 'data': agg}

def publish_ota_status(ota_slot, uid, report, wdt=None):
    if not ota_slot or not ota_slot.get('client'):
        return False
    try:
        payload = {'device': uid, 'fw': FIRMWARE_VERSION, 'ota': report}
        topic = '{}/{}/ota_status'.format(ota_slot['cfg']['base_topic'], uid)
        wdt_feed(wdt)
        _, ok, _, reconnected = _mqtt_publish_entry(ota_slot, uid, topic, ujson.dumps(payload), retain=False, msg_type='ota_status', from_flush=True)
        if reconnected:
            ota_slot['subscribed'] = False
            maintenance = ota_slot.get('maintenance')
            if maintenance:
                _ensure_ota_subscribed(ota_slot, maintenance.config, maintenance.sensor_manager, uid)
        wdt_feed(wdt)
        return ok
    except Exception:
        return False

def handle_ota_cycle(maintenance, config, wdt=None, ota_slot=None, uid=None):
    """
    Proverava da li je OTA zatražen i pokreće update.
    Ako OTA uspe → machine.reset() i ova funkcija se ne vraća.
    """
    global ota_manager
    if not maintenance:
        return
    for _ in range(4):
        report = maintenance.consume_ota_status()
        if report is None:
            break
        publish_ota_status(ota_slot, uid, report, wdt)
    requested, ota_data = maintenance.consume_ota_request()
    if not requested:
        return
    print('[OTA] Update requested → running OTA')
    led_status.set_mode('OTA_IN_PROGRESS')
    try:
        if ota_manager is None:
            from ota import ota_manager
        ok = ota_manager.start_update(config, feed=lambda: wdt_feed(wdt), request=ota_data, on_status=lambda status, details: publish_ota_status(ota_slot, uid, dict(details, request_id=ota_data['request_id'], status=status), wdt))
    except Exception:
        ok = False
        publish_ota_status(ota_slot, uid, {'request_id': ota_data['request_id'], 'status': 'failed', 'reason': 'updater_exception'}, wdt)
    finally:
        maintenance.ota_active = False
    if ok:
        return
    print('[OTA] Update failed')
    try:
        led_status.set_mode('OTA_ERROR')
    except:
        pass

def check_ota_trial(ota_slot, started_ms):
    if not ota_recovery.pending():
        return
    elapsed = time.ticks_diff(time.ticks_ms(), started_ms)
    if ota_slot and ota_slot.get('subscribed') and ota_slot.get('last_diag_ok') and (elapsed >= 30000):
        ota_state.mark_successful(FIRMWARE_VERSION)
        ota_recovery.confirm(FIRMWARE_VERSION)
        return True
    elif elapsed >= 180000:
        print('[OTA] Trial has no confirmed command connection; retrying boot')
        machine.reset()

def flush_all_buffers(mqtt_clients, config):
    """
    Flush file-based offline buffer + RAM minute buffer.
    """
    for entry in mqtt_clients:
        cfg = entry['cfg']
        diag_set_stage('FLUSH_FILE_BUFFER_BEGIN')
        client = entry['client']
        flush_cfg = dict(config)
        flush_cfg['mqtt'] = cfg
        client, _ = offline_buffer.flush_buffer(client, flush_cfg, mqtt_client.publish)
        entry['client'] = client
        diag_set_stage('FLUSH_FILE_BUFFER_DONE')
        diag_set_stage('FLUSH_RAM_MINUTE_BEGIN')
        if not entry.get('next_retry_ts') or time.time() >= entry['next_retry_ts']:
            entry['client'] = flush_minute_ram(entry['client'], cfg, entry['name'])
        diag_set_stage('FLUSH_RAM_MINUTE_DONE')

def _sc_pick(m: dict, keys):
    """Pick first numeric value, including zero."""
    for k in keys:
        v = m.get(k)
        if isinstance(v, (int, float)):
            return v
    return None

def sc_accumulate(acc_sum: dict, acc_cnt: dict, m: dict):
    """Accumulate canonical fields used by SensorCommunityUploader."""
    if not m:
        return
    m = sanitize_pm(m)
    pm1 = _sc_pick(m, ['pm1', 'pm1_0', 'pm01'])
    pm25 = _sc_pick(m, ['pm25', 'pm2_5', 'pm_2_5'])
    pm10 = _sc_pick(m, ['pm10', 'pm10_0', 'pm_10'])
    pm4 = _sc_pick(m, ['pm4', 'pm4_0', 'pm_4', 'pm_4_0', 'pm4.0'])
    temp = _sc_pick(m, ['temperature', 'temp'])
    hum = _sc_pick(m, ['humidity', 'hum'])
    pres = _sc_pick(m, ['pressure', 'press'])

    def add(key, val):
        if val is None:
            return
        acc_sum[key] = acc_sum.get(key, 0.0) + float(val)
        acc_cnt[key] = acc_cnt.get(key, 0) + 1
    add('pm1', pm1)
    add('pm25', pm25)
    add('pm10', pm10)
    add('pm4', pm4)
    add('temperature', temp)
    add('humidity', hum)
    add('pressure', pres)

def sc_build_avg(acc_sum: dict, acc_cnt: dict) -> dict:
    """Return averaged dict (same shape your uploader expects), or None."""
    if not acc_cnt:
        return None
    out = {}

    def avg(key):
        c = acc_cnt.get(key, 0)
        if c <= 0:
            return None
        return acc_sum.get(key, 0.0) / c
    for k in ('pm1', 'pm25', 'pm10', 'pm4', 'temperature', 'humidity', 'pressure'):
        v = avg(k)
        if v is not None:
            out[k] = v
    return out if out else None

def sc_reset(acc_sum: dict, acc_cnt: dict):
    acc_sum.clear()
    acc_cnt.clear()

def main():
    global config, device_meta, sensor_manager, get_last_sc
    led_status.set_startup_white()
    reset_cause = machine.reset_cause()
    last_stage = diag_get_stage()
    last_stage_name = last_stage.get('stage') if isinstance(last_stage, dict) else None
    last_stage_ms = None
    try:
        if isinstance(last_stage, dict) and last_stage.get('ts') is not None:
            delta_ms = int((time.time() - int(last_stage['ts'])) * 1000)
            if 0 <= delta_ms <= 7 * 24 * 60 * 60 * 1000:
                last_stage_ms = delta_ms
            else:
                last_stage_ms = None
    except Exception:
        last_stage_ms = None
    diag_set_stage('BOOT_START')
    diag_sent = False
    config = load_config()
    if not config:
        print('Config missing → entering setup mode')
        import setup
        setup.run_setup_mode()
        return
    led_status.configure(config.get('led'))
    periodic_diag_last_ts = 0
    PERIODIC_DIAG_S = int(config.get('recovery', {}).get('periodic_diag_s', 600) or 600)
    SAFE_MODE_S = int(config.get('recovery', {}).get('safe_mode_after_wdt_s', 600) or 600)
    safe_mode_until = 0
    if reset_cause == 3:
        safe_mode_until = time.time() + SAFE_MODE_S
        print('[SAFE] WDT reset detected → safe mode for', SAFE_MODE_S, 's')
    boot_ts = time.time()
    BOOT_QUIET_S = int(config.get('power', {}).get('boot_quiet_s', 20) or 20)
    diag_next_try_ts = 0
    DIAG_RETRY_S = 10
    wdt = init_watchdog(config)
    diag_set_stage('BOOT_WIFI_CONNECT')
    wifi_cfg = config.get('wifi', {})
    ssid = wifi_cfg.get('ssid')
    password = wifi_cfg.get('password')
    sta, wifi_ok = connect_wifi(ssid, password, wdt=wdt)
    print('WiFi:', 'OK' if wifi_ok else 'FAIL')
    if wifi_ok:
        diag_set_stage('WAIT_NET_READY_BOOT')
        wait_for_network_ready(timeout_seconds=15, wdt=wdt)
        diag_set_stage('IDLE')
    device_meta = config.get('device', {})
    uid = device_meta.get('uid', 'unknown')
    diag_set_stage('BOOT_INIT_SENSORS')
    sensors = create_sensors(device_meta)
    sensor_manager = SensorManager(sensors)
    diag_set_stage('BOOT_INIT_MQTT')
    mqtt_clients, ota_slot = init_mqtt_clients(config, sensor_manager, uid)
    # Reserve TLS handshake memory before allocating boot reports and runtime windows.
    if ota_slot and sta.isconnected():
        wdt_feed(wdt)
        client = mqtt_client.connect_mqtt({'mqtt': ota_slot['cfg']})
        wdt_feed(wdt)
        if client:
            ota_slot['client'] = client
            _ensure_ota_subscribed(ota_slot, config, sensor_manager, uid)
    diag_set_stage('BOOT_EXTERNAL_MANAGER')
    external_mgr = None
    diag_set_stage('BOOT_READY')
    last_sc_ts = 0
    sampling_cfg = config.get('sampling', {})
    samples_per_min = sampling_cfg.get('samples_per_min', 5)
    trim_extremes = sampling_cfg.get('trim', True)
    agg_window = sampling_cfg.get('agg_window', 10)
    minute_measurements = []
    last_minute_ts = time.time() + UNIX_EPOCH_OFFSET
    last_flush_ts = last_minute_ts
    if not ota_recovery.pending():
        ota_state.mark_successful(FIRMWARE_VERSION)
    ota_health_start_ms = time.ticks_ms()
    WIFI_COOLDOWN_S = 15
    wifi_next_retry_ts = 0
    OTA_PROBE_S = 30
    ota_next_probe_ts = 0
    wifi_fail_count = 0
    sensor_fail_streak = 0
    SENSOR_FAIL_THRESHOLD = int(config.get('recovery', {}).get('sensor_fail_threshold', 3) or 3)
    while True:
        try:
            wdt_feed(wdt)
            diag_set_stage('MAIN_LOOP_TICK')
            now_raw = time.time()
            in_safe_mode = safe_mode_until and time.time() < safe_mode_until
            if not sta.isconnected():
                if now_raw >= wifi_next_retry_ts:
                    diag_set_stage('WIFI_RECONNECT')
                    ok = ensure_wifi_connected(wifi_cfg, sta, wdt=wdt)
                    diag_set_stage('IDLE')
                    if ok:
                        wifi_fail_count = 0
                    else:
                        wifi_fail_count += 1
                    wifi_next_retry_ts = now_raw + WIFI_COOLDOWN_S
            else:
                wifi_next_retry_ts = 0
                wifi_fail_count = 0
            if wifi_fail_count >= 5:
                print('[WiFi] Hard reset STA interface')
                try:
                    diag_set_stage('WIFI_HARD_RESET_STA')
                    sta.active(False)
                    time.sleep_ms(500)
                    sta.active(True)
                    disable_wifi_powersave(sta)
                    wifi_fail_count = 0
                    wifi_next_retry_ts = now_raw + 5
                    diag_set_stage('IDLE')
                except Exception as exc:
                    print('[WiFi] Hard reset failed:', exc)
            now = now_raw + UNIX_EPOCH_OFFSET
            diag_set_stage('LED_STATUS_TICK')
            led_status.set_wifi_fail_mode(not sta.isconnected())
            led_status.tick()
            diag_set_stage('STATUS_SERVER_HANDLE')
            if not diag_sent:
                if time.time() - boot_ts >= BOOT_QUIET_S and sta.isconnected() and (now_raw >= diag_next_try_ts):
                    diag_set_stage('MQTT_PUBLISH_DIAG')
                    prev_crash, prev_crash_count = pdiag.peek_crash()
                    net_fail = None
                    try:
                        net_fail = pdiag.get_net_fail()
                    except Exception:
                        net_fail = None
                    diag_payload = {'device': uid, 'ts': now, 'fw': FIRMWARE_VERSION, 'reset_cause': reset_cause, 'last_stage': last_stage.get('stage') if last_stage else None, 'last_stage_ms': last_stage_ms, 'mem_free': gc.mem_free(), 'mem_alloc': gc.mem_alloc(), 'wifi': sta.isconnected(), 'wifi_fail_count': wifi_fail_count, 'rssi': sta.status('rssi') if sta.isconnected() else None, 'uptime_ms': time.ticks_ms(), 'net_op': net_fail.get('op') if net_fail else None, 'net_errno': net_fail.get('errno') if net_fail else None, 'kind': 'boot'}
                    if prev_crash:
                        diag_payload['prev_crash'] = prev_crash
                        diag_payload['prev_crash_count'] = prev_crash_count
                    add_sensor_diagnostics(diag_payload, sensor_manager)
                    ok_any = publish_to_all(mqtt_clients, ota_slot, config, sensor_manager, uid, diag_payload, 'diag', wdt=wdt)
                    diag_set_stage('BOOT_DIAG_PUBLISH_RETURNED')
                    diag_next_try_ts = now_raw + DIAG_RETRY_S
                    if ok_any:
                        diag_sent = True
                        if prev_crash:
                            pdiag.clear_crash()
                        try:
                            pdiag.clear_net_fail()
                        except Exception:
                            pass
                        diag_set_stage('IDLE')
                elif now_raw >= diag_next_try_ts:
                    diag_next_try_ts = now_raw + DIAG_RETRY_S
            try:
                net_fail = pdiag.get_net_fail()
            except Exception:
                net_fail = None
            should_send_periodic = False
            if sta.isconnected() and time.time() - boot_ts >= BOOT_QUIET_S and (not in_safe_mode):
                if periodic_diag_last_ts == 0:
                    periodic_diag_last_ts = now_raw
                elif net_fail and now_raw - periodic_diag_last_ts >= 30:
                    should_send_periodic = True
                elif now_raw - periodic_diag_last_ts >= PERIODIC_DIAG_S:
                    should_send_periodic = True
            if should_send_periodic:
                diag_set_stage('MQTT_PUBLISH_DIAG_PERIODIC')
                diag_payload = {'device': uid, 'ts': now, 'fw': FIRMWARE_VERSION, 'mem_free': gc.mem_free(), 'mem_alloc': gc.mem_alloc(), 'wifi': sta.isconnected(), 'wifi_fail_count': wifi_fail_count, 'rssi': sta.status('rssi') if sta.isconnected() else None, 'uptime_ms': time.ticks_ms(), 'net_op': net_fail.get('op') if net_fail else None, 'net_errno': net_fail.get('errno') if net_fail else None, 'kind': 'periodic', 'reset_cause_last': reset_cause}
                add_sensor_diagnostics(diag_payload, sensor_manager)
                ok_any = publish_to_all(mqtt_clients, ota_slot, config, sensor_manager, uid, diag_payload, 'diag', wdt=wdt)
                diag_set_stage('PERIODIC_DIAG_PUBLISH_RETURNED')
                periodic_diag_last_ts = now_raw
                if ok_any and net_fail:
                    try:
                        pdiag.clear_net_fail()
                    except Exception:
                        pass
                diag_set_stage('IDLE')
            diag_set_stage('OTA_PROBE_SECTION')
            if ota_slot and (not ota_slot.get('client')):
                if sta.isconnected() and now_raw >= ota_next_probe_ts:
                    ota_next_probe_ts = now_raw + OTA_PROBE_S
                    if now_raw >= ota_slot['next_retry_ts']:
                        print('[OTA] probe connect...')
                        diag_set_stage('OTA_PROBE_CONNECT')
                        wdt_feed(wdt)
                        c = mqtt_client.connect_mqtt({'mqtt': ota_slot['cfg']})
                        wdt_feed(wdt)
                        diag_set_stage('IDLE')
                        if c:
                            ota_slot['client'] = c
                            ota_slot['subscribed'] = False
                            ota_slot['next_retry_ts'] = 0
                            _ensure_ota_subscribed(ota_slot, config, sensor_manager, uid)
                        else:
                            ota_slot['next_retry_ts'] = now_raw + ota_slot.get('cooldown_s', 30)
            diag_set_stage('OTA_DOWNLINK_SECTION')
            if ota_slot and ota_slot.get('client'):
                try:
                    diag_set_stage('OTA_CHECK_MSG_BEGIN')
                    wdt_feed(wdt)
                    ota_slot['client'].check_msg()
                    wdt_feed(wdt)
                    diag_set_stage('OTA_CHECK_MSG_OK')
                    diag_set_stage('IDLE')
                except:
                    diag_set_stage('OTA_CHECK_MSG_FAIL')
                    try:
                        ota_slot['client'].disconnect()
                    except:
                        pass
                    ota_slot['client'] = None
                    ota_slot['subscribed'] = False
                    diag_set_stage('IDLE')
            maintenance = ota_slot['maintenance'] if ota_slot else None
            diag_set_stage('OTA_CYCLE')
            handle_ota_cycle(maintenance, config, wdt, ota_slot, uid)
            diag_set_stage('IDLE')
            if check_ota_trial(ota_slot, ota_health_start_ms):
                publish_ota_status(ota_slot, uid, {'request_id': ota_state.load_state().get('request_id'), 'status': 'confirmed', 'version': FIRMWARE_VERSION}, wdt)
            if not in_safe_mode:
                pass
            diag_set_stage('SC_SECTION')
            diag_set_stage('MINUTE_SECTION')
            if now - last_minute_ts >= 60:
                wdt_feed(wdt)
                diag_set_stage('MEASURE_MINUTE')
                payload, pm25, pm10 = perform_minute_sampling(sensor_manager, samples_per_min, trim_extremes, uid, mqtt_clients, config, external_mgr, now)
                diag_set_stage('IDLE')
                for sensor in sensor_manager.sensors:
                    if getattr(sensor, 'capture', None) is not None:
                        sensor._capture_call('output', payload)
                if pm25 is None and pm10 is None:
                    sensor_fail_streak += 1
                    print('[Sensor] fail streak:', sensor_fail_streak)
                else:
                    sensor_fail_streak = 0
                if sensor_fail_streak >= SENSOR_FAIL_THRESHOLD:
                    print('[Sensor] reinitializing sensors after failures')
                    try:
                        sensors = create_sensors(device_meta)
                        sensor_manager = SensorManager(sensors)
                    except Exception as exc:
                        print('[Sensor] reinit failed:', exc)
                    sensor_fail_streak = 0
                    wdt_feed(wdt)
                if payload and isinstance(payload, dict) and ('data' in payload):
                    pass
                diag_set_stage('SLEEP_MS_500')
                time.sleep_ms(500)
                wdt_feed(wdt)
                if time.time() - boot_ts < BOOT_QUIET_S:
                    pass
                elif not in_safe_mode and payload['data']:
                    diag_set_stage('MQTT_PUBLISH_MINUTE')
                    publish_to_all(mqtt_clients, ota_slot, config, sensor_manager, uid, payload, 'minute', wdt=wdt)
                    diag_set_stage('MINUTE_PUBLISH_RETURNED')
                else:
                    pass
                print('Sent minute (timer:', now - last_minute_ts, ') PM2.5', pm25, 'PM10', pm10)
                minute_measurements.append(payload['data'])
                if len(minute_measurements) >= agg_window:
                    agg = calculate_aggregated(minute_measurements, agg_window)
                    if agg and (not in_safe_mode):
                        agg_payload = {'device': uid, 'ts': agg['ts'], 'minutes': agg_window, 'data': agg['data']}
                        diag_set_stage('MQTT_PUBLISH_AGG')
                        publish_to_all(mqtt_clients, ota_slot, config, sensor_manager, uid, agg_payload, 'agg', wdt=wdt)
                        diag_set_stage('AGG_PUBLISH_RETURNED')
                    minute_measurements = []
                last_minute_ts = now
            if now - last_flush_ts >= 30:
                if not in_safe_mode:
                    diag_set_stage('FLUSH_BUFFERS_BEGIN')
                    wdt_feed(wdt)
                    flush_all_buffers(mqtt_clients, config)
                    wdt_feed(wdt)
                    last_flush_ts = now
                    diag_set_stage('FLUSH_BUFFERS_DONE')
                    diag_set_stage('IDLE')
            if led_status.is_off():
                led_status.restore()
            diag_set_stage('IDLE')
            diag_set_stage('MAIN_SLEEP_300')
            time.sleep_ms(300)
        except Exception as exc:
            try:
                stage = diag_get_stage()
                wifi_ok = bool(sta.isconnected()) if 'sta' in locals() else None
                rssi = sta.status('rssi') if wifi_ok else None
                ts_now = time.time() + UNIX_EPOCH_OFFSET
                pdiag.record_crash(exc, stage=stage, ts=ts_now, wifi=wifi_ok, rssi=rssi)
                _last, _count = pdiag.peek_crash()
            except Exception:
                _count = 1
            if _count >= 3:
                machine.reset()
            diag_set_stage('SLEEP_MS')
            time.sleep_ms(300)
try:
    main()
except Exception as exc:
    print('FATAL ERROR:', exc)
    try:
        stage = diag_get_stage()
        ts_now = time.time() + UNIX_EPOCH_OFFSET
        pdiag.record_crash(exc, stage=stage, ts=ts_now, wifi=None, rssi=None)
    except Exception:
        pass
    machine.reset()
