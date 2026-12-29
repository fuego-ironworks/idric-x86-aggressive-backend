"""First checked process exits on a supported output path."""
import hashlib
import os
import platform
import subprocess
import tempfile
import unittest
from pathlib import Path

from backend.idric_x86 import (
    ArtifactError, BODY_HEADER, UnsupportedError, compile_artifact,
    compile_checked_artifact, parse_checked_artifact_bytes,
)


SOURCE = Path(__file__).resolve().parents[1] / "fixtures/closures"
HANDOFF = Path(os.environ.get("IDRIC_EXIT_HANDOFFS", SOURCE))
TARGETS = ("linux-x86_64", "netbsd-x86_64")
VECTORS = ((), ("",), ("a",), ("same", "extra"), ("β",), ("",) * 64)


class CheckedExitTests(unittest.TestCase):
    def test_image_identity(self):
        for name in ("ExitImmediate", "ExitPath"):
            for target in TARGETS:
                with self.subTest(name=name, target=target), tempfile.TemporaryDirectory() as tmp:
                    c = compile_artifact(HANDOFF / (name + ".one-step"), Path(tmp) / "program",
                                         source_path=SOURCE / (name + ".idric"), target=target)
                    self.assertEqual(c.elf, compile_checked_artifact(c.plan.artifact, target=target).elf)
                    self.assertIn("ud2 ; exit must not return", c.listing)

    @unittest.skipUnless((platform.system(), platform.machine()) == ("Linux", "x86_64"), "Linux x86-64")
    def test_native_exit_status_and_effects(self):
        for name in ("ExitImmediate", "ExitPath"):
            with tempfile.TemporaryDirectory() as tmp:
                program = Path(tmp) / "program"
                compile_artifact(HANDOFF / (name + ".one-step"), program,
                                 source_path=SOURCE / (name + ".idric"))
                for args in VECTORS:
                    with self.subTest(name=name, args=args[:2], count=len(args)):
                        run = subprocess.run([program, *args], capture_output=True, timeout=5)
                        if name == "ExitImmediate":
                            expected = (74, b"!")
                        elif len(args) != 1:
                            expected = (64, b"")
                        elif not args[0]:
                            expected = (66, b"")
                        else:
                            expected = (0, b"Y")
                        self.assertEqual((run.returncode, run.stdout, run.stderr), (*expected, b""))

    def test_wrong_abi_operands_and_range(self):
        raw = (SOURCE / "ExitImmediate.one-step").read_text()
        for before, after in [
            ("C:exit", "C:other"),
            ("libc 6\", \"node:lambda:c => process.exit", "libc 5\", \"node:lambda:c => process.exit"),
            ("process.exit(c)", "process.exit(1)"),
            ("[Int, %World] -> IORes Unit", "[Int, Int] -> IORes Unit"),
            ("System.prim__exit(v2, v1)", "System.prim__exit(v2, v2)"),
            ("System.prim__exit(v2, v1)", "System.prim__exit([__], v1)"),
            ("System.prim__exit(v2, v1)", "System.prim__exit(v2)"),
            ("%let v12 = (74)", "%let v12 = (-1)"),
            ("%let v12 = (74)", "%let v12 = (256)"),
        ]:
            self.assertEqual(raw.count(before), 1)
            rows = raw.replace(before, after).splitlines()
            body = "\n".join([BODY_HEADER, *rows[7:-2], ""]).encode()
            rows[5] = "body_sha256\t" + hashlib.sha256(body).hexdigest()
            artifact = parse_checked_artifact_bytes(("\n".join(rows) + "\n").encode())
            for target in TARGETS:
                with self.subTest(change=after, target=target):
                    with self.assertRaises((ArtifactError, UnsupportedError)):
                        compile_checked_artifact(artifact, target=target)
