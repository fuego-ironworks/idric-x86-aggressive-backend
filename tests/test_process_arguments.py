"""Adversarial IR and observer checks. Real emission runs in scripts/check_process_arguments.py."""
import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.idric_x86 import (
    ARGUMENT_AT_FFI, ARGUMENT_COUNT_FFI, ArtifactError, UnsupportedError,
    compile_artifact, compile_checked_artifact, parse_checked_artifact_bytes,
    render_execution_receipt, run_native,
)
from test_checked_scalar import artifact_bytes


ROOT = Path(__file__).resolve().parents[1]
# Unmodified output of compiler 29420f7, retained by the compiler-produced
# closure job in run 52136037531 (artifact 17986663613).
HANDOFF = ROOT / "fixtures/closures/ProcessArguments.one-step"


def probe_observer(output, fault):
    """Replay only frontend emission. Compile both targets and run the real Linux ELF."""
    from scripts import check_process_arguments as observer

    if fault == "expectation":
        observer.CASES = tuple((label, args, b"!N" if label == "second-argument" else expected)
                               for label, args, expected in observer.CASES)
    original_run = subprocess.run

    def run(command, *args, **kwargs):
        if command[:2] == [output / "_/edric", "--emit-one-step"]:
            shutil.copyfile(HANDOFF, command[-1])
            return subprocess.CompletedProcess(command, 0)
        result = original_run(command, *args, **kwargs)
        if fault == "status" and command[1:] == ["first", "zebra"]:
            result.returncode = 3
        return result

    def compile_once(artifact, program, *args, **kwargs):
        image = compile_artifact(artifact, program, *args, **kwargs)
        if fault == "repeat" and program.name == "netbsd-x86_64-2.elf":
            program.write_bytes(image.elf[:-1])
        return image

    with patch.object(subprocess, "run", run), patch.object(observer, "compile_artifact", compile_once):
        observer.main(output, output)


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
    @unittest.skipUnless((platform.system(), platform.machine()) == ("Linux", "x86_64"), "Linux x86-64")
    def test_observer_detects_each_fault_even_under_optimization(self):
        probe = ("import sys; from pathlib import Path; sys.path.insert(0, 'tests'); "
                 "from test_process_arguments import probe_observer; "
                 "probe_observer(Path(sys.argv[1]), sys.argv[2])")
        cases = (("control", None),
                 ("expectation", "second-argument: expected b'!N', observed b'!Y'"),
                 ("status", "stderr=b'', exit=3"),
                 ("repeat", "netbsd-x86_64: ELF changed"))
        env = os.environ.copy()
        env.pop("PYTHONOPTIMIZE", None)
        for flags in ([], ["-O"]):
            for fault, diagnostic in cases:
                with self.subTest(flags=flags, fault=fault), tempfile.TemporaryDirectory() as work:
                    receipt = Path(work) / "native-arguments.tsv"
                    receipt.write_text("stale result\n")
                    run = subprocess.run([sys.executable, *flags, "-c", probe, work, fault],
                                         cwd=ROOT, env=env, capture_output=True, text=True, timeout=15)
                    if diagnostic:
                        self.assertEqual(run.returncode, 1, run.stderr)
                        self.assertIn(diagnostic, run.stderr)
                        self.assertFalse(receipt.exists())
                    else:
                        self.assertEqual(run.returncode, 0, run.stderr)
                        self.assertEqual(len(receipt.read_text().splitlines()), 10)
                        self.assertIn("second-argument\t3\t2159\t0", receipt.read_text())

    @unittest.skipUnless((platform.system(), platform.machine()) == ("Linux", "x86_64"), "Linux x86-64")
    def test_generated_program_ignores_path_and_binds_receipt_to_image(self):
        def pair(a, b):
            return build(f"%let v1 = (Prelude.IO.prim__putChar({a}, v0)) in ("
                         f"Prelude.IO.prim__putChar({b}, v0))")

        with tempfile.TemporaryDirectory() as work:
            cases = [(Path(work) / "left", pair(65, 66), b"AB"),
                     (Path(work) / "right", pair(66, 65), b"BA")]
            for directory, image, _ in cases:
                directory.mkdir()
                program = directory / "program"
                program.write_bytes(image.elf)
                program.chmod(0o755)
            previous = Path.cwd()
            try:
                for (directory, image, expected), (other, opposite, wrong) in zip(cases, reversed(cases)):
                    os.chdir(directory)
                    with patch.dict(os.environ, {"PATH": str(other)}):
                        self.assertEqual(subprocess.check_output(["program"]), wrong)
                        for name in (Path("./program"), directory / "program"):
                            run = run_native(name, expected_elf=image.elf)
                            self.assertEqual((run.returncode, run.stdout, run.stderr), (0, expected, b""))
                            receipt = render_execution_receipt(image, run, "1" * 40, wrong)
                            self.assertIn("stage\tsemantic_result\tFAIL", receipt)
                            with self.assertRaisesRegex(ArtifactError, "execution_image_mismatch"):
                                render_execution_receipt(opposite, run, "1" * 40, expected)
                            with self.assertRaisesRegex(ArtifactError, "execution_image_mismatch"):
                                run_native(name, expected_elf=opposite.elf)
                Path("program").unlink()
                with patch.dict(os.environ, {"PATH": str(cases[0][0])}):
                    with self.assertRaises(FileNotFoundError):
                        run_native(Path("program"))
            finally:
                os.chdir(previous)

    @unittest.skipUnless((platform.system(), platform.machine()) == ("Linux", "x86_64"), "Linux x86-64")
    def test_runner_preserves_relative_argv_zero(self):
        image = build('%let v1 = (M.arg(0, v0)) in ('
                      '%let v2 = (%op ==String(v1, "program")) in ('
                      '%case v2 of { %constalt(1) => Prelude.IO.prim__putChar(88, v0) '
                      'Just Prelude.IO.prim__putChar(78, v0) }))')
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "program"
            path.write_bytes(image.elf)
            path.chmod(0o755)
            previous = Path.cwd()
            try:
                os.chdir(work)
                self.assertEqual(run_native(Path("program")).stdout, b"X")
                self.assertEqual(run_native(path).stdout, b"N")
            finally:
                os.chdir(previous)

    def test_retained_handoff_checks_each_used_foreign_declaration(self):
        raw = HANDOFF.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         "3f88b1289cc945021853edc14ef12aec4b083282ce4dadbb3ff1c7aa18568bd6")
        artifact = parse_checked_artifact_bytes(raw)
        source = (ROOT / "examples/autogenerated/process-arguments/ProcessArguments.idric").read_bytes()
        self.assertEqual(hashlib.sha256(source).hexdigest(), artifact.source_sha256)
        declarations = dict(artifact.definitions)
        for target in ("linux-x86_64", "netbsd-x86_64"):
            original = compile_checked_artifact(artifact, target=target)

            def lower(items):
                # These altered inputs are refusal probes, never compiler evidence or executed.
                body = [f"{key} = {value}" for key, value in items]
                data = artifact_bytes(body, source, with_prelude_output=False)
                return compile_checked_artifact(parse_checked_artifact_bytes(data), target=target)

            reordered = lower([("Unrelated.value", "[0]: 0"), *reversed(artifact.definitions)])
            self.assertEqual(original.elf, reordered.elf)
            for name, symbol, params, result in (
                    ("ProcessArguments.argument_count", "idris2_getArgCount", "[%World]", "IORes Int"),
                    ("ProcessArguments.argument_at", "idris2_getArg", "[Int, %World]", "IORes String"),
                    ("Prelude.IO.prim__putChar", "putchar", "[Char, %World]", "IORes Unit")):
                declaration = declarations[name]
                rest = [(k, v) for k, v in artifact.definitions if k != name]
                for token, change in ((symbol, "unrelated"), (params, "[%World, String]"),
                                      (result, "IORes Char"), (None, None), ("redirect", None)):
                    with self.subTest(target=target, name=name, token=token):
                        items = rest
                        reason = "unsupported_putchar_declaration" if symbol == "putchar" else "unsupported_call"
                        if token == "redirect":
                            items = [(k, v.replace(name + "(", "Other.missing("))
                                     for k, v in artifact.definitions]
                            reason = "unsupported_call"
                        elif token is not None:
                            self.assertIn(token, declaration)
                            items = [*rest, (name, declaration.replace(token, change))]
                        with self.assertRaisesRegex(UnsupportedError, reason):
                            lower(items)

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
