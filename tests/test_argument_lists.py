"""Replay a real System.getArgs handoff and check each required premise independently."""
import hashlib
import os
import platform
import subprocess
import tempfile
import unittest
from pathlib import Path

from backend.elf64 import CODE_OFFSET, write_elf
from backend.idric_x86 import (
    BODY_HEADER, ArtifactError, UnsupportedError, compile_artifact, compile_checked_artifact,
    parse_checked_artifact_bytes,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures/closures"
RETAINED = FIXTURES / "ListPath.one-step"
# argc includes argv[0]. All cases use the same executable for each program.
VECTORS = [
    ((), b"!-", b"-", b"Z"),
    (("",), b"!N", b"E", b"-"),
    (("seen",), b"!Y", b"P", b"-"),
    (("see",), b"!N", b"P", b"-"),
    (("seen!",), b"!N", b"P", b"-"),
    (("β",), b"!N", b"P", b"-"),
    (("a", "b"), b"!-", b"P", b"B"),
    (("b", "a"), b"!-", b"P", b"X"),
    (("a", "c"), b"!-", b"P", b"Y"),
    (("", "b"), b"!-", b"E", b"X"),
    (("a", ""), b"!-", b"P", b"Y"),
    (("a", "b", "c"), b"!-", b"P", b"-"),
    (("seen",) * 34, b"!-", b"P", b"-"),
    (("",) * 1024, b"!-", b"E", b"-"),
]


def changed_artifact(text):
    rows = text.splitlines()
    body = "\n".join([BODY_HEADER, *rows[7:-2], ""]).encode()
    rows[5] = "body_sha256\t" + hashlib.sha256(body).hexdigest()
    return parse_checked_artifact_bytes(("\n".join(rows) + "\n").encode())


class ArgumentListTests(unittest.TestCase):
    def programs(self):
        generated = os.environ.get("IDRIC_ARGUMENT_LIST_HANDOFFS")
        if generated:
            for index, name in enumerate(("ListPath", "Prefix", "PairMatch"), 1):
                yield Path(generated) / (name + ".one-step"), index
        else:
            yield RETAINED, 1

    def test_repeatable_images(self):
        for artifact, _ in self.programs():
            for target in ("linux-x86_64", "netbsd-x86_64"):
                with self.subTest(target=target, source=artifact.stem), tempfile.TemporaryDirectory() as tmp:
                    image = compile_artifact(artifact, Path(tmp) / "program",
                                             source_path=FIXTURES / (artifact.stem + ".idric"), target=target)
                    twin = compile_checked_artifact(image.plan.artifact, target=target)
                    self.assertEqual((image.elf, image.listing), (twin.elf, twin.listing))
                    self.assertIn("argument_indices", image.listing)
                    self.assertIn("argument_vector", image.listing)
                    self.assertNotIn("object at 0x", image.listing)
                    if artifact.stem == "ListPath":
                        self.assertEqual(image.listing.count("mov rax, [r12] ; argc"), 1)
                        self.assertLess(image.listing.index("syscall ; write"),
                                        image.listing.index("mov rax, [r12] ; argc"))

    @unittest.skipUnless((platform.system(), platform.machine()) == ("Linux", "x86_64"), "Linux x86-64")
    def test_linux_observations(self):
        for artifact, index in self.programs():
            with tempfile.TemporaryDirectory() as tmp:
                program = Path(tmp) / "program"
                compile_artifact(artifact, program, source_path=FIXTURES / (artifact.stem + ".idric"))
                for vector in VECTORS:
                    with self.subTest(source=artifact.stem, args=vector[0][:3], count=len(vector[0])):
                        result = subprocess.run([program, *vector[0]], capture_output=True, timeout=5)
                        self.assertEqual((result.stdout, result.stderr, result.returncode), (vector[index], b"", 0))

    @unittest.skipUnless((platform.system(), platform.machine()) == ("Linux", "x86_64"), "Linux x86-64")
    def test_zero_count_entry_stack(self):
        # Linux may supply argv[0] even for execve with an empty argv. This
        # test-only prologue pushes argc=0, null argv/envp, AT_NULL and padding.
        # The generated code and data then execute unchanged and aligned.
        for artifact, index in self.programs():
            with self.subTest(source=artifact.stem), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "program"
                image = compile_artifact(artifact, path, source_path=FIXTURES / (artifact.stem + ".idric"))
                stack = bytes.fromhex("6a 00") * 6
                path.write_bytes(write_elf(stack + image.elf[CODE_OFFSET:]))
                run = subprocess.run([path, "seen"], capture_output=True, timeout=5)
                self.assertEqual((run.stdout, run.stderr, run.returncode),
                                 ((b"!-", b"-", b"0")[index - 1], b"", 0))

    def test_helper_spelling_is_immaterial(self):
        raw = RETAINED.read_text()
        renamed = raw
        for before, after in [("System.getArgs", "Else.fetch"), ("System.{getArgs", "Else.{go"),
                              ("Prelude.Types.", "Other."), ("System.prim__", "Foreign.x__"),
                              ("Prelude.EqOrd.", "Another."), ("ListPath.", "Renamed.")]:
            renamed = renamed.replace(before, after)
        self.assertEqual(compile_checked_artifact(changed_artifact(renamed)).elf,
                         compile_checked_artifact(parse_checked_artifact_bytes(raw.encode())).elf)

    def test_invalid_premises_fail_before_emission(self):
        # Mutate the retained bytes only. No mutant is executed.
        raw = RETAINED.read_text()
        controls = {
            'write inside count': (
                'System.prim__getArgCount(v0)',
                "%let v110 = (Prelude.IO.prim__putChar('!', v0)) in (System.prim__getArgCount(v0))"),
            'single missing argv 0': ('Prelude.Types.pure(v1)', '%con _builtin.NIL()'),
            'single wrong argv index': ('Prelude.Types.pure(v1)', 'Prelude.Types.pure(1)'),
            'count nonworld': ('System.prim__getArgCount(v0)', 'System.prim__getArgCount(0)'),
            'count double': (
                'System.prim__getArgCount(v0)',
                '%let v100 = (System.prim__getArgCount(v0)) in (System.prim__getArgCount(v0))'),
            'count extra read': (
                'System.prim__getArgCount(v0)',
                '%let v100 = (System.prim__getArg(0, v0)) in (System.prim__getArgCount(v0))'),
            'wrong count ABI': ('blodwen-arg-count', 'blodwen-arg-count-missing'),
            'wrong read ABI': ('blodwen-arg"', 'blodwen-other"'),
            'wrong start': ('%let v26 = (0) in (%let v27', '%let v26 = (1) in (%let v27'),
            'wrong last': ('%op -Int(v1, v24)', '%op +Int(v1, v24)'),
            'wrong successor': ('%op +Int(v1, v0)', '%op -Int(v1, v0)'),
            'forced success': ('%op >=Int(v0, v1)', '1'),
            'incorrect cutoff': ('%op >=Int(v0, v1)', '%op >Int(v0, v1)'),
            'index unchanged': ('Prelude.Types.countFrom(v3, v1)', 'Prelude.Types.countFrom(v0, v1)'),
            'recursive argument': ('Prelude.Types.takeUntil(v0, v5)', 'Prelude.Types.takeUntil(v0, v1)'),
            'dropped last': ('%con _builtin.CONS(v2, v4))| %constalt(0)', 'v4)| %constalt(0)'),
            'extra range write': (
                '%let v7 = (v0 @ (v2))',
                "%let v7 = (%let v100 = (Prelude.IO.prim__putChar('!', [__])) in (v0 @ (v2)))"),
            'extra map write': (
                'System.prim__getArg(v0, v1)',
                "%let v100 = (Prelude.IO.prim__putChar('!', v1)) in (System.prim__getArg(v0, v1))"),
            'constant argv index': ('System.prim__getArg(v0, v1)', 'System.prim__getArg(0, v1)'),
            'nonworld argument': ('System.prim__getArg(v0, v1)', 'System.prim__getArg(v0, v0)'),
            'duplicate read': (
                'System.prim__getArg(v0, v1)',
                '%let v100 = (System.prim__getArg(v0, v1)) in (System.prim__getArg(v0, v1))'),
            'traversal recursion': (
                'Prelude.Types.traverse(v0, v1, v9)',
                'Prelude.Types.traverse(v0, v1, v2)'),
            'traversal order': (
                '%let v5 = (v2 @ (v0)) in (%let v6 = (v1 @ (v0)) in (v5 @ (v6)))',
                '%let v6 = (v1 @ (v0)) in (%let v5 = (v2 @ (v0)) in (v5 @ (v6)))'),
            'swapped list cells': (
                '= [1, 0]: %con _builtin.CONS(v1, v0)',
                '= [1, 0]: %con _builtin.CONS(v0, v1)'),
            'unsupported singleton': ('Prelude.Types.pure(v1)', 'Missing.call(v1)'),
            'unsupported zero': ('%let v40 = (%con _builtin.NIL())', '%let v40 = (Missing.call())'),
            'arbitrary recursion': ("%let v22 = ('-')", '%let v22 = (ListPath.main(v0))'),
            'unsupported longer': ("%let v22 = ('-')", '%let v22 = (Missing.call())'),
            'nonworld write before count': (
                'Prelude.IO.prim__putChar(v2, v0)',
                'Prelude.IO.prim__putChar(v2, 0)'),
            'nonworld write in extra-argument arm': (
                'Prelude.IO.prim__putChar(v22, v0)',
                'Prelude.IO.prim__putChar(v22, v22)'),
            'extra zero write': (
                '%let v40 = (%con _builtin.NIL())',
                "%let v40 = (%let v110 = (Prelude.IO.prim__putChar('!', [__])) in (%con _builtin.NIL()))"),
            'wrong empty result': ('v39 @ (v40)', 'v39 @ (v0)'),
            'extra singleton write': (
                'Prelude.Types.pure(v1)',
                "%let v110 = (Prelude.IO.prim__putChar('!', [__])) in (Prelude.Types.pure(v1))"),
            'extra singleton read': (
                'Prelude.Types.pure(v1)',
                '%let v110 = (System.prim__getArg(0, [__])) in (Prelude.Types.pure(v1))'),
            'fake tail': ('<Prelude.Types.{countFrom:0} underapp 1>', '<proved-argument-tail underapp 1>'),
            'fake action': ('<System.{getArgs:17} underapp 1>', '<proved-argument-vector underapp 1>'),
            'missing capture': (
                '<Prelude.Types.{countFrom:0} underapp 1>(v0, v1)',
                '<Prelude.Types.{countFrom:0} underapp 1>(v1)'),
            'fake index capture': (
                '<Prelude.Types.{countFrom:0} underapp 1>(v0, v1)',
                '<Prelude.Types.{countFrom:0} underapp 1>(1, v1)'),
        }
        for label, (before, after) in controls.items():
            with self.subTest(label=label):
                self.assertEqual(raw.count(before), 1)
                artifact = changed_artifact(raw.replace(before, after))
                with self.assertRaises((UnsupportedError, ArtifactError)):
                    compile_checked_artifact(artifact)
