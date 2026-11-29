"""Offline regression controls for credential binding and assertion verification."""
import base64
import io
import tempfile
from contextlib import redirect_stdout
import hashlib
import importlib.machinery
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import subprocess
import types

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec


loader = importlib.machinery.SourceFileLoader(
    "companion", str(Path(__file__).with_name("kait2en-touchid-crypto")))
app = types.ModuleType("companion")
loader.exec_module(app)


class BuiltInHashTests(unittest.TestCase):
    def run_command(self, arguments, stdout, status=0):
        output = io.StringIO()
        result = subprocess.CompletedProcess([], status, stdout)
        with patch("sys.argv", ["crypto", "hash", *arguments]), \
                patch.object(app.subprocess, "run", return_value=result) as run, \
                patch.object(app, "token_info") as token, redirect_stdout(output):
            try:
                app.main()
            finally:
                token.assert_not_called()
        return [str(value) for value in run.call_args.args[0]], output.getvalue()

    def test_ecdh2_result_on_linux(self):
        digest = "ab" * 32
        argv, output = self.run_command(["--ecdh2", "/test/ecdh2", "--vectors", "/keys"],
                                        f"derive-ok pid=12 ss_sha256={digest}\n".encode())
        self.assertEqual(argv, ["/test/ecdh2", "derive", "/keys/h.blob", "/keys/peer.pub"])
        self.assertEqual(output, digest + "\n")

    def test_sepctl_uses_live_context_and_compares_actual_digest(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            digest = "12" * 32
            (root / "commitment.txt").write_text(digest + "\n")
            args = ["--sepctl", "/test/sepctl", "--device", "/dev/null",
                    "--client-id", "7", "--bag-handle", "-501", "--acm-context",
                    "/run/test/context", "--vectors", temp]
            argv, output = self.run_command(args, f"sha256={digest}\ncommitment matched\n".encode())
            self.assertEqual(argv, ["/test/sepctl", "derive", "/dev/null", "7", "-501",
                                    "/run/test/context", str(root / "h.blob"),
                                    str(root / "peer.pub"), digest])
            self.assertEqual(output, digest + "\n")
            for response, status in [(b"sha256=" + b"a" * 64 + b"\n", 0),
                                     (b"commitment matched\n", 0),
                                     (f"sha256={digest}\n".encode(), 1)]:
                with self.subTest(response=response, status=status), self.assertRaises(ValueError):
                    self.run_command(args, response, status)


class AssertionTests(unittest.TestCase):
    def assert_with_flags(self, flags, *, corrupt=False):
        key = ec.generate_private_key(ec.SECP256R1())
        pem = key.public_key().public_bytes(serialization.Encoding.PEM,
                                             serialization.PublicFormat.SubjectPublicKeyInfo)
        profile = {"key": pem.decode(), "id": app.b64(b"fixture-credential")}
        secret = bytes(range(32))
        libfido = app.command

        def exchange(tool, *options, data):
            if "-G" not in options:
                return libfido(tool, *options, data=data)
            nonce, rp, _, _ = data.decode().splitlines()
            ext = b"\xa1\x6bhmac-secret\x58\x20" + bytes(32)
            auth = hashlib.sha256(rp.encode()).digest() + bytes([flags]) + bytes(4) + ext
            sig = key.sign(auth + base64.b64decode(nonce), ec.ECDSA(hashes.SHA256()))
            if corrupt:
                sig = sig[:-1] + bytes([sig[-1] ^ 1])
            return app.lines(nonce, rp, app.b64(bytes([0x58, len(auth)]) + auth),
                             app.b64(sig), app.b64(secret))
        with patch.object(app, "command", side_effect=exchange):
            result = app.derive(SimpleNamespace(device="/dev/fixture", verification="pin"),
                                profile, app.b64(os.urandom(32)))
        self.assertEqual(result, secret)

    def test_signed_assertion_with_presence_and_verification(self):
        self.assert_with_flags(0x85)

    def test_missing_user_verification_fails(self):
        with self.assertRaises(subprocess.CalledProcessError):
            self.assert_with_flags(0x81)

    def test_wrong_signature_fails(self):
        with self.assertRaises(subprocess.CalledProcessError):
            self.assert_with_flags(0x85, corrupt=True)

    def test_relying_party_and_challenge_are_checked(self):
        with self.assertRaises(ValueError):
            app.check_prefix(["other", app.RP], "nonce")
        with self.assertRaises(ValueError):
            app.check_prefix(["nonce", "elsewhere.local"], "nonce")


if __name__ == "__main__":
    unittest.main()
