"""Failed broker deliveries must not be replayed to a successful broker."""

import ast
import json
from pathlib import Path
import types
import unittest


class MqttBufferRoutingTests(unittest.TestCase):
    def setUp(self):
        names = {"add_minute_to_ram", "flush_minute_ram", "publish_to_all", "flush_all_buffers"}
        tree = ast.parse((Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8"))
        nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
        self.available = {"mqtt_primary": True, "mqtt_secondary": False}
        self.sent = []
        self.attempts = []

        def send(broker, topic, payload):
            self.attempts.append(broker)
            ok = self.available[broker]
            if ok:
                self.sent.append((broker, topic, payload))
            return broker, ok, not ok, False

        def initial(entry, uid, topic, payload, **kwargs):
            return send(entry["name"], topic.encode(), payload)

        def replay(client, config, topic, payload, **kwargs):
            return send(client, topic, payload)

        self.main = {
            "minute_ram_buffer": [], "MINUTE_RAM_LIMIT": 30, "ujson": json,
            "diag_set_stage": lambda *args: None, "wdt_feed": lambda *args: None,
            "_mqtt_publish_entry": initial, "mqtt_client": types.SimpleNamespace(publish=replay),
            "offline_buffer": types.SimpleNamespace(flush_buffer=lambda client, *args: (client, 0)),
            "time": types.SimpleNamespace(time=lambda: 100),
        }
        exec(compile(ast.Module(body=nodes, type_ignores=[]), "main.py", "exec"), self.main)
        self.clients = [
            {"name": name, "cfg": {"base_topic": "test"}, "client": name, "next_retry_ts": 0}
            for name in self.available
        ]

    def publish(self, ts):
        self.main["publish_to_all"](self.clients, None, {}, None, "device",
                                    {"ts": ts, "data": {"pm2_5": 1.7}}, "minute")

    def flush(self):
        self.main["flush_all_buffers"](self.clients, {})

    def test_secondary_failure_never_replays_to_successful_primary(self):
        self.publish(123)
        self.flush()
        self.assertEqual([broker for broker, _, _ in self.sent], ["mqtt_primary"])
        self.assertEqual(self.main["minute_ram_buffer"][0][0], "mqtt_secondary")
        self.available["mqtt_secondary"] = True
        self.flush()
        self.flush()
        self.assertEqual([broker for broker, _, _ in self.sent], ["mqtt_primary", "mqtt_secondary"])
        self.assertEqual(self.main["minute_ram_buffer"], [])

    def test_both_failed_brokers_keep_independent_pending_deliveries(self):
        self.available["mqtt_primary"] = False
        self.publish(123)
        self.available["mqtt_primary"] = True
        self.flush()
        self.assertEqual([broker for broker, _, _ in self.sent], ["mqtt_primary"])
        self.assertEqual([item[0] for item in self.main["minute_ram_buffer"]], ["mqtt_secondary"])

    def test_failed_replay_keeps_backlog_without_retrying_every_item(self):
        self.publish(123)
        self.publish(183)
        self.attempts.clear()
        self.flush()
        self.assertEqual(self.attempts, ["mqtt_secondary"])
        self.assertEqual([json.loads(item[2])["ts"] for item in self.main["minute_ram_buffer"]], [123, 183])

    def test_cooldown_preserves_pending_minute(self):
        self.publish(123)
        self.clients[1]["next_retry_ts"] = 115
        self.attempts.clear()
        self.flush()
        self.assertEqual(self.attempts, [])
        self.assertEqual(len(self.main["minute_ram_buffer"]), 1)

    def test_total_ram_limit_remains_thirty_messages(self):
        for ts in range(35):
            self.main["add_minute_to_ram"]("mqtt_secondary", "test/device/minute", json.dumps({"ts": ts}))
        self.assertEqual(len(self.main["minute_ram_buffer"]), 30)
        self.assertEqual(json.loads(self.main["minute_ram_buffer"][0][2])["ts"], 5)

    def test_success_on_both_brokers_leaves_no_replay(self):
        self.available["mqtt_secondary"] = True
        self.publish(123)
        self.flush()
        self.assertEqual([broker for broker, _, _ in self.sent], ["mqtt_primary", "mqtt_secondary"])
        self.assertEqual(self.main["minute_ram_buffer"], [])


if __name__ == "__main__":
    unittest.main()
