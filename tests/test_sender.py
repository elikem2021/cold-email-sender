import json, sys, tempfile, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sender

NOW = datetime(2026, 1, 10, tzinfo=timezone.utc)
OLD, NEW = (NOW - timedelta(days=5)).isoformat(), (NOW - timedelta(days=1)).isoformat()


class Pick(unittest.TestCase):
    def test_first_skips_sent_suppressed_duplicates_and_caps(self):
        rows = [{"email": e} for e in ("a@x.com", "B@x.com", "b@x.com", "c@x.com", "", "d@x.com", "e@x.com")]
        self.assertEqual(sender.pick_first(rows, {"a@x.com": OLD}, {"c@x.com": "bounced"}, 2), ["b@x.com", "d@x.com"])

    def test_followup_skips_recent_opened_suppressed_and_done(self):
        sent = {"ok@x.com": OLD, "new@x.com": NEW, "open@x.com": OLD, "stop@x.com": OLD, "done@x.com": OLD}
        got = sender.pick_followup(sent, {"done@x.com": NEW}, {"stop@x.com": "asked to stop"}, {"open@x.com"}, NOW, 3, 10)
        self.assertEqual(got, ["ok@x.com"])

    def test_bad_first_names_fall_back(self):
        self.assertEqual(sender.first_name({"first_name": "info123"}), "there")
        self.assertEqual(sender.first_name({"first_name": "anne-marie"}), "Anne-marie")


class Run(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.cfg = Path(self.dir.name) / "c.json"
        self.cfg.write_text(json.dumps({"from": "A <a@real.test>", "reply_to": "a@real.test", "sender_name": "A",
                                        "mailing_address": "1 St", "seconds_between": 0}))
        self.args = ["--config", str(self.cfg), "--data", self.dir.name]

    def test_preview_never_calls_the_api(self):
        with mock.patch.object(sender.Resend, "call") as call:
            sender.main(["first", *self.args])
        call.assert_not_called()
        self.assertFalse((Path(self.dir.name) / "sent.json").exists())

    def test_send_logs_and_does_not_repeat_and_respects_bounces(self):
        posts = []
        def call(_self, method, path, payload=None):
            if method == "POST":
                posts.append(payload["to"][0]); return {}
            return {"data": [{"id": "1", "to": ["lee@example.com"], "last_event": "bounced", "created_at": "2026-01-01"}]}
        with mock.patch.dict("os.environ", {"RESEND_API_KEY": "test"}), mock.patch.object(sender.Resend, "call", call):
            sender.main(["first", "--send", *self.args]); sender.main(["first", "--send", *self.args])
        self.assertEqual(posts, ["sam@example.com"])

    def test_nothing_sends_if_bounces_cannot_be_checked(self):
        posts = []
        def call(_self, method, path, payload=None):
            if method == "GET": raise OSError("down")
            posts.append(payload)
        with mock.patch.dict("os.environ", {"RESEND_API_KEY": "test"}), mock.patch.object(sender.Resend, "call", call):
            with self.assertRaises(OSError):
                sender.main(["first", "--send", *self.args])
        self.assertEqual(posts, [])

    def test_unsub_is_honoured(self):
        sender.main(["unsub", "SAM@example.com", *self.args])
        sup = json.loads((Path(self.dir.name) / "suppressed.json").read_text())
        self.assertEqual(sender.pick_first([{"email": "sam@example.com"}], {}, sup, 5), [])

    def test_example_sender_cannot_send(self):
        with self.assertRaises(SystemExit):
            sender.main(["first", "--send", "--data", self.dir.name])


if __name__ == "__main__":
    unittest.main()
