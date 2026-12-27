"""Adversarial IR; scripts/check_process_arguments.py runs the compiler-source witness."""
import platform
import subprocess
import tempfile
import unittest
from pathlib import Path

from backend.idric_x86 import (
    ARGUMENT_AT_FFI, ARGUMENT_COUNT_FFI, UnsupportedError,
    compile_checked_artifact, parse_checked_artifact_bytes,
)
from test_checked_scalar import artifact_bytes


def build(body, count_declaration=ARGUMENT_COUNT_FFI):
    definitions = [f"M.main = [0]: {body}", f"M.count = {count_declaration}",
                   f"M.arg = {ARGUMENT_AT_FFI}"]
    return compile_checked_artifact(parse_checked_artifact_bytes(artifact_bytes(definitions)))


def build_choice(body):
    definitions = [f"M.main = [0]: {body}", f"M.count = {ARGUMENT_COUNT_FFI}",
                   "M.Some = Constructor tag Just 0 arity 1 newtype by Nothing",
                   "M.Empty = Constructor tag Just 1 arity 0 newtype by Nothing"]
    return compile_checked_artifact(parse_checked_artifact_bytes(artifact_bytes(definitions)))


class ProcessArgumentTests(unittest.TestCase):
    def assert_choice_outputs(self, body, cases):
        compiled = build_choice(body)
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "constructor-choice"
            path.write_bytes(compiled.elf)
            path.chmod(0o755)
            for args, expected in cases:
                with self.subTest(arguments=args):
                    run = subprocess.run([path, *args], capture_output=True, timeout=5)
                    self.assertEqual((run.returncode, run.stdout, run.stderr), (0, expected, b""))

    @unittest.skipUnless((platform.system(), platform.machine()) == ("Linux", "x86_64"), "Linux x86-64")
    def test_constructor_branch_keeps_the_selected_fields_and_effects(self):
        # A single ELF must choose among nested constructors at runtime. Only
        # the selected arm can write, and the continuation must run once.
        body = (
            "%let v1 = (M.count(v0)) in ("
            "%let v2 = (Prelude.IO.prim__putChar(33, v0)) in ("
            "%let v3 = (%case v1 of { "
            "%constalt(1) => %let v4 = (Prelude.IO.prim__putChar(65, v0)) in (%con M.Some(88)) "
            "Just %case v1 of { "
            "%constalt(2) => %let v4 = (Prelude.IO.prim__putChar(66, v0)) in (%con M.Some(89)) "
            "Just %con M.Empty() } }) in ("
            "%let v5 = (Prelude.IO.prim__putChar(58, v0)) in ("
            "%case v3 of { %conalt M.Some(v6) => Prelude.IO.prim__putChar(v6, v0)| "
            "%conalt M.Empty() => Prelude.IO.prim__putChar(45, v0) Nothing }))))"
        )
        self.assert_choice_outputs(body, (([], b"!A:X"), (["1"], b"!B:Y"), (["1", "2"], b"!:-")))

    @unittest.skipUnless((platform.system(), platform.machine()) == ("Linux", "x86_64"), "Linux x86-64")
    def test_unused_constructor_choice_preserves_selected_effect(self):
        body = (
            "%let v1 = (M.count(v0)) in ("
            "%let v2 = (%case v1 of { "
            "%constalt(1) => %let v3 = (Prelude.IO.prim__putChar(65, v0)) in (%con M.Some(88)) "
            "Just %let v3 = (Prelude.IO.prim__putChar(66, v0)) in (%con M.Empty()) }) in ("
            "Prelude.IO.prim__putChar(33, v0)))"
        )
        self.assert_choice_outputs(body, (([], b"A!"), (["1"], b"B!")))

    def test_constructor_choice_keeps_unsafe_runtime_arm_in_scope(self):
        body = (
            "%let v1 = (M.count(v0)) in ("
            "%let v2 = (%case v1 of { %constalt(1) => %con M.Some(65) "
            "Just %con M.Some(300) }) in ("
            "%case v2 of { %conalt M.Some(v3) => Prelude.IO.prim__putChar(v3, v0) Nothing }))"
        )
        with self.assertRaisesRegex(UnsupportedError, "putchar_not_one_byte"):
            build_choice(body)

    def test_unused_constructor_choice_still_checks_every_runtime_effect(self):
        start = ("%let v1 = (M.count(v0)) in ("
                 "%let v2 = (%case v1 of { %constalt(1) => %con M.Some(65) ")
        for tail, reason in (
                ("Nothing", "unreachable_case_reached"),
                ("Just %let v3 = (M.unknown(v0)) in (%con M.Empty())", "unsupported_call"),
                ("Just %let v3 = (Prelude.IO.prim__putChar(300, v0)) in (%con M.Empty())",
                 "putchar_not_one_byte")):
            with self.subTest(tail=tail), self.assertRaisesRegex(UnsupportedError, reason):
                build_choice(start + tail + " }) in (Prelude.IO.prim__putChar(33, v0)))")

    def test_repeated_constructor_choices_share_the_specialization_budget(self):
        # A small input would otherwise distribute the final write into 2^14 arms.
        body = "Prelude.IO.prim__putChar(33, v0)"
        for variable in range(2, 16):
            body = (f"%let v{variable} = (%case v1 of {{ %constalt(1) => %con M.Some(65) "
                    f"Just %con M.Empty() }}) in ({body})")
        with self.assertRaisesRegex(UnsupportedError, "specialization_budget"):
            build_choice(f"%let v1 = (M.count(v0)) in ({body})")

    def test_constructor_choice_cannot_escape_or_mix_with_scalars(self):
        start = "%let v1 = (M.count(v0)) in (%case v1 of { %constalt(1) => %con M.Some(65) Just "
        for fallback, reason in (("%con M.Some(66)", "escaping_constructor"),
                                 ("66", "observable_constructor")):
            with self.subTest(fallback=fallback), self.assertRaisesRegex(UnsupportedError, reason):
                build_choice(start + fallback + " })")

    def test_foreign_abi_is_checked(self):
        body = "%let v1 = (M.count(v0)) in (Prelude.IO.prim__putChar(65, v0))"
        for declaration in (ARGUMENT_COUNT_FFI.replace("IORes Int", "IORes String"),
                            ARGUMENT_COUNT_FFI.replace("idris2_getArgCount", "unrelated")):
            with self.subTest(declaration=declaration), self.assertRaisesRegex(UnsupportedError, "unsupported_call"):
                build(body, declaration)

    def test_argument_address_and_unproved_count_cannot_be_written_as_bytes(self):
        with self.assertRaisesRegex(UnsupportedError, "string_as_scalar"):
            build("%let v1 = (M.arg(0, v0)) in (Prelude.IO.prim__putChar(v1, v0))")
        with self.assertRaisesRegex(UnsupportedError, "putchar_not_one_byte"):
            build("%let v1 = (M.count(v0)) in (Prelude.IO.prim__putChar(v1, v0))")

    def test_range_proof_checks_each_possible_runtime_arm(self):
        # A fake argc or checking only the first branch would incorrectly accept the bad write.
        with self.assertRaisesRegex(UnsupportedError, "putchar_not_one_byte"):
            build("%let v1 = (M.count(v0)) in (%case v1 of { "
                  "%constalt(1) => Prelude.IO.prim__putChar(65, v0) Just Prelude.IO.prim__putChar(300, v0) })")
        with self.assertRaisesRegex(UnsupportedError, "unreachable_case_reached"):
            build("%let v1 = (M.count(v0)) in (%case v1 of { "
                  "%constalt(1) => Prelude.IO.prim__putChar(65, v0) Nothing })")

    @unittest.skipUnless((platform.system(), platform.machine()) == ("Linux", "x86_64"), "Linux x86-64")
    def test_out_of_range_index_exits_before_next_effect(self):
        for index in ("-1", "v2", "9223372036854775807"):
            with self.subTest(index=index):
                compiled = build("%let v1 = (Prelude.IO.prim__putChar(33, v0)) in ("
                                 "%let v2 = (M.count(v0)) in ("
                                 f"%let v3 = (M.arg({index}, v0)) in (Prelude.IO.prim__putChar(88, v0))))")
                with tempfile.TemporaryDirectory() as work:
                    path = Path(work) / "invalid-index"
                    path.write_bytes(compiled.elf)
                    path.chmod(0o755)
                    run = subprocess.run([path, "one", "two"], capture_output=True)
                self.assertEqual((run.returncode, run.stdout, run.stderr), (2, b"!", b""))

    @unittest.skipUnless((platform.system(), platform.machine()) == ("Linux", "x86_64"), "Linux x86-64")
    def test_argv_zero_and_literal_bytes(self):
        for literal in ("", "é", "program"):
            with self.subTest(literal=literal):
                index = 0 if literal else 1
                compiled = build(f"%let v1 = (M.arg({index}, v0)) in ("
                                 f'%let v2 = (%op ==String("{literal}", v1)) in ('
                                 "%case v2 of { %constalt(1) => Prelude.IO.prim__putChar(89, v0) "
                                 "Just Prelude.IO.prim__putChar(78, v0) }))")
                with tempfile.TemporaryDirectory() as work:
                    path = Path(work) / "check-name"
                    path.write_bytes(compiled.elf)
                    path.chmod(0o755)
                    for name, expected in ((literal, b"Y"), (literal + "x", b"N")):
                        argv = [name] if index == 0 else ["program", name]
                        run = subprocess.run(argv, executable=path, capture_output=True)
                        self.assertEqual((run.returncode, run.stdout, run.stderr), (0, expected, b""))
