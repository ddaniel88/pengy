# maintenance_handler.py
import ujson
import gc
import machine
import time
import os


class MaintenanceHandler:
    """
    Obrada maintenance komandi pristiglih preko MQTT-a.

    Očekuje JSON payload oblika:
    {
        "op": "ota" | "reboot" | "ping" | ...,
        "token": "...",       # za OTA komandu (obavezno ako postoji security.ota_token)
        ... ostala polja ...
    }

    OTA logika:
    - Poštuje:
        security.ota_enabled (bool, default True)
        security.ota_token (string ili None)
      secure_ota (TLS) je već proverio main() preko require_secure_ota + tls.
    """

    def __init__(self, mqtt_client, config, sensor_manager, base_topic, uid):
        self.mqtt_client = mqtt_client
        self.config = config
        self.sensor_manager = sensor_manager
        self.base_topic = base_topic
        self.uid = uid

        # OTA state
        self.ota_requested = False
        self._ota_payload = None
        self.sps30_request = None
        self._sps30_seq = None
        self.ota_status = []
        self.ota_active = False
        self._ota_sequence = 0

    # ----------------------------------------------------------------------
    # PUBLIC API
    # ----------------------------------------------------------------------

    def handle_command(self, topic, msg, retained=False):
        """
        MQTT callback. Topic je bytes, msg je bytes.
        """
        try:
            try:
                payload_str = msg.decode("utf-8")
            except Exception:
                payload_str = msg.decode("utf-8", "ignore")

            gc.collect()

            data = ujson.loads(payload_str)
        except Exception as exc:
            print("[Maintenance] Invalid JSON in command:", exc)
            return

        if not isinstance(data, dict):
            return
        op = data.get("op")
        if not op:
            print("[Maintenance] Command without 'op' field, ignoring.")
            return

        op = str(op).lower()
        print("[Maintenance] CMD op =", op)

        if op == "sps30_diag":
            self._handle_sps30(data, retained)
        elif op == "ota":
            self._handle_ota(data, retained)
        elif op == "reboot":
            self._handle_reboot()
        elif op == "ping":
            self._handle_ping()
        else:
            print("[Maintenance] Unknown op:", op)

    def _handle_sps30(self, data, retained):
        # Persist a monotonic sequence BEFORE enqueueing any sensor action.
        # Fail closed on damaged storage; never replay an intervention on boot.
        sec = self.config.get("security", {})
        expected = sec.get("ota_token")
        if retained or not sec.get("ota_enabled", True):
            return
        if not expected or data.get("token") != expected:
            return
        test_id = data.get("test_id")
        seq = data.get("seq")
        action = data.get("action")
        if (not isinstance(test_id, str) or not 1 <= len(test_id) <= 40
                or type(seq) is not int or not 0 < seq < 2147483647
                or action not in ("observe", "restart", "reset", "clean", "cancel")
                or self.sps30_request is not None):
            return
        try:
            if self._sps30_seq is None:
                try:
                    os.stat("sps30_command.json")
                except OSError:
                    self._sps30_seq = 0
                else:
                    with open("sps30_command.json") as stream:
                        self._sps30_seq = ujson.loads(stream.read())["seq"]
            if seq <= self._sps30_seq:
                return
            with open("sps30_command.json.tmp", "w") as stream:
                stream.write(ujson.dumps({"seq": seq}))
            os.rename("sps30_command.json.tmp", "sps30_command.json")
            if hasattr(os, "sync"):
                os.sync()
            self._sps30_seq = seq
            self.sps30_request = {"action": action, "test_id": test_id, "seq": seq}
        except Exception:
            print("[SPS30] Command journal unavailable; action refused")

    def consume_sps30_request(self):
        request = self.sps30_request
        self.sps30_request = None
        return request

    def consume_ota_request(self):
        """
        Glavni loop zove ovo da vidi da li je OTA tražen.
        Vraća: (requested: bool, ota_payload: dict|None)
        Ako requested == True, handler resetuje svoj interni flag.
        """
        if not self.ota_requested:
            return False, None

        payload = self._ota_payload
        self.ota_requested = False
        self._ota_payload = None
        self.ota_active = True
        return True, payload

    # ----------------------------------------------------------------------
    # INTERNAL HANDLERS
    # ----------------------------------------------------------------------

    def _ota_report(self, request_id, status, reason=None):
        report = {"request_id":request_id, "status":status}
        if reason:
            report["reason"] = reason
        if len(self.ota_status) < 4:
            self.ota_status.append(report)

    def consume_ota_status(self):
        return self.ota_status.pop(0) if self.ota_status else None

    def _handle_ota(self, data, retained=False):
        """
        OTA komanda – poštuje security flagove iz config-a:
        security.ota_enabled (default True)
        security.ota_token (ako postoji, komanda mora da ima isti 'token')

        require_secure_ota je već ispoštovan u main.py preko izbora MQTT endpointa
        (init_mqtt_clients).
        """
        security_cfg = self.config.get("security", {})
        request_id = data.get("request_id")
        if request_id is not None and (not isinstance(request_id, str) or not 1 <= len(request_id) <= 48
                or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for c in request_id)):
            return
        if request_id is None:
            self._ota_sequence += 1
            request_id = "legacy-" + str(self._ota_sequence)

        if retained:
            self._ota_report(request_id, "rejected", "retained_command")
            return

        ota_enabled = security_cfg.get("ota_enabled", True)
        if not ota_enabled:
            self._ota_report(request_id, "rejected", "ota_disabled")
            print("[OTA] Ignoring OTA – security.ota_enabled = False")
            return

        expected_token = security_cfg.get("ota_token", None)
        if expected_token:
            msg_token = data.get("token")
            if not msg_token or str(msg_token) != str(expected_token):
                self._ota_report(request_id, "rejected", "unauthorized")
                print("[OTA] Token mismatch or missing. Ignoring OTA.")
                return

        if self.ota_requested or self.ota_active:
            self._ota_report(request_id, "rejected", "request_pending")
            return
        target = data.get("device")
        if target is not None and target != self.uid:
            self._ota_report(request_id, "rejected", "wrong_device")
            return
        url, digest = data.get("manifest_url"), data.get("manifest_sha256")
        if (url is None) != (digest is None):
            self._ota_report(request_id, "rejected", "override_requires_url_and_hash")
            return
        if url is not None:
            secure = security_cfg.get("require_secure_ota", False)
            if (target != self.uid or not isinstance(url, str) or not 1 <= len(url) <= 512
                    or not url.startswith(("https://",) if secure else ("https://", "http://"))
                    or not isinstance(digest, str) or len(digest) != 64
                    or any(c not in "0123456789abcdef" for c in digest)):
                self._ota_report(request_id, "rejected", "invalid_manifest_override")
                return
        # Store only reviewed fields, never keep or report the command token.
        request = {"request_id":request_id}
        if url is not None:
            request.update(manifest_url=url, manifest_sha256=digest)
        print("[OTA] Authenticated request accepted", request_id)
        self.ota_requested = True
        self._ota_payload = request
        self._ota_report(request_id, "accepted")

    def _handle_reboot(self):
        print("[Maintenance] Reboot requested – rebooting device.")
        time.sleep(0.5)
        machine.reset()

    def _handle_ping(self):
        """
        Jednostavna 'ping' komanda – za sada samo ispiše log.
        Po želji kasnije možeš da dodaš odgovor preko MQTT-a.
        """
        print("[Maintenance] Ping received.")
