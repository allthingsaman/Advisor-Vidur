"""Tests for get_server.py. No internet, no Oracle account and no real keys needed.

Run:  python3 -m unittest -v test_get_server   (from this folder)
"""

import base64
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

import get_server as fs

SETTINGS = {"name": "my-server", "cores": 2.0, "memory_gb": 12.0, "disk_gb": 50,
            "network": "my-net", "ssh_public_key": Path("/nowhere/key.pub"),
            "compartment_id": "", "telegram_bot_token": "", "telegram_chat_id": ""}


class SigningTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def signature_from(self, headers):
        return base64.b64decode(
            headers["authorization"].split('signature="')[1].rstrip('"'))

    def test_get_request_is_signed_over_target_host_and_date(self):
        headers, signed = fs.sign(self.key, "t/u/f", "GET", "iaas.x.oraclecloud.com",
                                  "/20160918/instances?a=b%20c",
                                  "Tue, 01 Dec 2026 10:00:00 GMT", None)
        self.assertEqual(signed, "(request-target): get /20160918/instances?a=b%20c\n"
                                 "host: iaas.x.oraclecloud.com\n"
                                 "date: Tue, 01 Dec 2026 10:00:00 GMT")
        self.assertIn('headers="(request-target) host date"', headers["authorization"])
        self.assertIn('keyId="t/u/f"', headers["authorization"])
        self.key.public_key().verify(self.signature_from(headers), signed.encode(),
                                     padding.PKCS1v15(), hashes.SHA256())

    def test_post_request_also_signs_the_body(self):
        body = b'{"shape":"x"}'
        headers, signed = fs.sign(self.key, "t/u/f", "POST", "h", "/p", "d", body)
        self.assertEqual(headers["content-length"], str(len(body)))
        self.assertIn("x-content-sha256: " + headers["x-content-sha256"], signed)
        self.assertTrue(signed.startswith("(request-target): post /p\n"))
        self.key.public_key().verify(self.signature_from(headers), signed.encode(),
                                     padding.PKCS1v15(), hashes.SHA256())

    def test_fingerprint_has_oracles_shape(self):
        self.assertRegex(fs.fingerprint_of(self.key), r"^([0-9a-f]{2}:){15}[0-9a-f]{2}$")


class AnswersTest(unittest.TestCase):
    def test_out_of_capacity_means_try_again(self):
        answer = {"code": "InternalError", "message": "Out of host capacity."}
        self.assertEqual(fs.classify(500, answer), "capacity")

    def test_too_many_requests_means_slow_down(self):
        self.assertEqual(fs.classify(429, {"code": "TooManyRequests"}), "slow-down")

    def test_a_refused_key_or_a_limit_stops_the_loop(self):
        self.assertEqual(fs.classify(401, {"code": "NotAuthenticated"}), "stop")
        self.assertEqual(fs.classify(400, {"code": "LimitExceeded"}), "stop")
        self.assertEqual(fs.classify(400, {"code": "InvalidParameter"}), "stop")

    def test_a_server_hiccup_is_retried(self):
        self.assertEqual(fs.classify(503, {"code": "ServiceUnavailable"}), "retry")
        self.assertEqual(fs.classify(502, None), "retry")


class RequestTest(unittest.TestCase):
    def test_the_request_carries_the_choices_and_a_public_address(self):
        cfg = {"compartment": "ocid1.tenancy.oc1..x"}
        body = fs.create_request(cfg, SETTINGS, "AD-1", "image", "subnet", "ssh-ed25519 AAA")
        self.assertEqual(body["displayName"], "my-server")
        self.assertEqual(body["shape"], "VM.Standard.A1.Flex")
        self.assertEqual(body["shapeConfig"], {"ocpus": 2.0, "memoryInGBs": 12.0})
        self.assertEqual(body["sourceDetails"]["bootVolumeSizeInGBs"], 50)
        self.assertTrue(body["createVnicDetails"]["assignPublicIp"])
        self.assertEqual(body["metadata"]["ssh_authorized_keys"], "ssh-ed25519 AAA")


class FreeRoomTest(unittest.TestCase):
    def a1(self, cores, memory, name="other"):
        return {"displayName": name, "shape": fs.SHAPE, "lifecycleState": "RUNNING",
                "shapeConfig": {"ocpus": cores, "memoryInGBs": memory}}

    def test_an_empty_account_has_room(self):
        self.assertIsNone(fs.free_room_problem([], SETTINGS))

    def test_a_full_account_has_no_room(self):
        self.assertIn("above the free size",
                      fs.free_room_problem([self.a1(2, 12)], SETTINGS))

    def test_a_small_server_fits_next_to_another_small_one(self):
        small = dict(SETTINGS, cores=1.0, memory_gb=6.0)
        self.assertIsNone(fs.free_room_problem([self.a1(1, 6)], small))

    def test_servers_of_other_types_do_not_count(self):
        micro = {"shape": "VM.Standard.E2.1.Micro", "shapeConfig": {"ocpus": 1, "memoryInGBs": 1}}
        self.assertIsNone(fs.free_room_problem([micro], SETTINGS))

    def test_a_server_is_found_by_its_name(self):
        servers = [self.a1(1, 6, "a"), self.a1(1, 6, "my-server")]
        self.assertEqual(fs.same_name(servers, "my-server")["displayName"], "my-server")
        self.assertIsNone(fs.same_name(servers, "b"))


class ChoicesTest(unittest.TestCase):
    def load(self, **changes):
        values = dict(name="web", network="net", ssh_key="~/.ssh/k.pub", cores=2,
                      memory=12, free_cores=2, free_memory=12)
        text = fs.SETTINGS_TEMPLATE.format(**values)
        for old, new in changes.items():
            text = text.replace(old, new)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.ini"
            path.write_text(text)
            return fs.load_settings(path)

    def test_the_file_written_by_setup_can_be_read_back(self):
        s = self.load()
        self.assertEqual((s["name"], s["cores"], s["memory_gb"], s["disk_gb"]),
                         ("web", 2.0, 12.0, 50))
        self.assertEqual(s["network"], "net")
        self.assertEqual(s["ssh_public_key"], Path("~/.ssh/k.pub").expanduser())
        self.assertEqual(s["telegram_bot_token"], "")

    def test_a_size_above_the_free_limit_is_refused(self):
        with self.assertRaises(fs.Stop) as caught:
            self.load(**{"cores = 2": "cores = 4"})
        self.assertIn("above the free size", str(caught.exception))
        with self.assertRaises(fs.Stop):
            self.load(**{"memory_gb = 12": "memory_gb = 24"})

    def test_a_word_where_a_number_belongs_is_caught(self):
        with self.assertRaises(fs.Stop):
            self.load(**{"cores = 2": "cores = two"})


class OracleSettingsTest(unittest.TestCase):
    PREVIEW = """[DEFAULT]
user=ocid1.user.oc1..aaaa
fingerprint=aa:bb:cc:dd:ee:ff:00:11:22:33:44:55:66:77:88:99
tenancy=ocid1.tenancy.oc1..bbbb
region=ap-mumbai-1
key_file=<path to your private keyfile> # TODO
"""

    def test_oracles_preview_text_is_understood(self):
        s = fs.parse_oracle_settings(self.PREVIEW)
        self.assertIsNone(fs.oracle_settings_problem(s))
        self.assertEqual(s["region"], "ap-mumbai-1")

    def test_regions_of_other_shapes_are_accepted(self):
        for region in ("us-ashburn-1", "eu-frankfurt-1", "ap-hyderabad-1", "me-abudhabi-1"):
            s = fs.parse_oracle_settings(self.PREVIEW.replace("ap-mumbai-1", region))
            self.assertIsNone(fs.oracle_settings_problem(s), region)

    def test_a_half_paste_is_caught(self):
        s = fs.parse_oracle_settings("[DEFAULT]\nuser=ocid1.user.oc1..aaaa\n")
        self.assertIn("tenancy", fs.oracle_settings_problem(s))


class LoopTest(unittest.TestCase):
    """The loop, with Oracle replaced by a fake."""

    def run_loop(self, answers, servers=()):
        calls = []

        def fake_call(cfg, method, service, path, params=None, body=None, timeout=90):
            calls.append((method, path))
            return answers.pop(0)

        cfg = {"tenancy": "t", "compartment": "t"}
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(fs, "LOCK_FILE", Path(folder) / "lock"), \
                mock.patch.object(fs, "PID_FILE", Path(folder) / "pid"), \
                mock.patch.object(fs, "LOG_FILE", Path(folder) / "log"), \
                mock.patch.object(fs, "load_everything", return_value=(dict(SETTINGS), cfg)), \
                mock.patch.object(fs, "read_ssh_key", return_value="ssh-ed25519 A"), \
                mock.patch.object(fs, "find_zones", return_value=["AD-1", "AD-2"]), \
                mock.patch.object(fs, "find_image", return_value={"id": "img"}), \
                mock.patch.object(fs, "find_subnet", return_value=({}, {"id": "sub"})), \
                mock.patch.object(fs, "find_servers", return_value=list(servers)), \
                mock.patch.object(fs, "finish") as finish, \
                mock.patch.object(fs, "telegram") as telegram, \
                mock.patch.object(fs, "desktop_note"), \
                mock.patch.object(fs.signal, "signal"), \
                mock.patch.object(fs, "call", side_effect=fake_call), \
                mock.patch.object(fs.time, "sleep"):
            code = fs.run()
        return code, calls, finish, telegram

    def test_it_tries_every_zone_and_keeps_going_until_oracle_says_yes(self):
        full = (500, {"code": "InternalError", "message": "Out of host capacity."})
        code, calls, finish, _ = self.run_loop(
            [full, full,                              # round 1: both zones full
             (429, {"code": "TooManyRequests"}),      # round 2: told to slow down
             full, (200, {"id": "new"})])             # round 3: the second zone has room
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 5)
        finish.assert_called_once()

    def test_it_never_creates_a_second_server_with_the_same_name(self):
        existing = {"id": "old", "displayName": "my-server", "lifecycleState": "RUNNING"}
        code, calls, finish, _ = self.run_loop([], servers=[existing])
        self.assertEqual(code, 0)
        self.assertEqual(calls, [])          # no create request was sent
        finish.assert_called_once()

    def test_it_stops_before_asking_when_the_free_size_is_used_up(self):
        other = {"id": "o", "displayName": "other", "shape": fs.SHAPE,
                 "lifecycleState": "RUNNING",
                 "shapeConfig": {"ocpus": 2, "memoryInGBs": 12}}
        code, calls, finish, telegram = self.run_loop([], servers=[other])
        self.assertEqual(code, 2)
        self.assertEqual(calls, [])
        finish.assert_not_called()

    def test_a_refusal_stops_it_and_tells_the_owner(self):
        code, calls, finish, telegram = self.run_loop(
            [(400, {"code": "LimitExceeded", "message": "limit"})])
        self.assertEqual(code, 2)
        self.assertEqual(len(calls), 1)
        finish.assert_not_called()
        telegram.assert_called_once()


if __name__ == "__main__":
    unittest.main()
