#!/usr/bin/env python3
"""Checked Idriç one-step-at-a-time form to direct x86-64 ELF64.

This module consumes compiler output only.  It never parses or recognizes
Idriç source text and has no alternate compiler or toolchain route.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import platform
import re
import struct
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Sequence

try:
    from backend.elf64 import CODE_OFFSET, write_elf
except ModuleNotFoundError:  # direct `python backend/idric_x86.py ...`
    from elf64 import CODE_OFFSET, write_elf

ARTIFACT_HEADER = "EDRIC_ONE_STEP\t1"
BODY_HEADER = "EDRIC_ONE_STEP_BODY\t1"
RECEIPT_HEADER = "IDRIC_X86_EXECUTION\t1"
BACKEND_REPOSITORY = "fuego-ironworks/idric-x86-aggressive-backend"
SHA256 = re.compile(r"[0-9a-f]{64}\Z")
GIT_HEAD = re.compile(r"[0-9a-f]{40}\Z")
VARIABLE = re.compile(r"v([0-9]+)\Z")
INTEGER = re.compile(r"-?(?:0|[1-9][0-9]*)\Z")
FUNCTION = re.compile(r"\[([^]]*)\]: (.*)\Z")

I64_MIN = -(1 << 63)
I64_MAX = (1 << 63) - 1


class ArtifactError(ValueError):
    def __init__(self, code: str, detail: str):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


class UnsupportedError(ValueError):
    def __init__(self, code: str, detail: str):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class FunctionDef:
    name: str
    arguments: tuple[int, ...]
    body_text: str
    expression: Expr | None = None
    specialization_rows: tuple[PlanRow, ...] = ()


@dataclass(frozen=True)
class CheckedArtifact:
    raw: bytes
    source_sha256: str
    compiler_head: str
    representation: str
    body_sha256: str
    definitions: tuple[tuple[str, str], ...]

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.raw).hexdigest()


class Expr:
    pass


@dataclass(frozen=True)
class ArgumentCount(Expr):
    pass


@dataclass(frozen=True)
class ArgumentAt(Expr):
    index: Expr


@dataclass(frozen=True)
class ArgumentEquals(Expr):
    address: Var
    literal: bytes


@dataclass(frozen=True)
class TextLiteral(Expr):
    data: bytes


# Match the complete compiler-owned foreign declaration, including its ABI.
# A user declaration of the same binding may have a different qualified name.
ARGUMENT_COUNT_FFI = ('Foreign call ["scheme:blodwen-arg-count", '
                      '"C:idris2_getArgCount, libidris2_support, idris_support.h", '
                      '"node:lambda:() => process.argv.length - 1"] [%World] -> IORes Int')
ARGUMENT_AT_FFI = ('Foreign call ["scheme:blodwen-arg", '
                   '"C:idris2_getArg, libidris2_support, idris_support.h", '
                   '"node:lambda:n => process.argv[n + 1]"] [Int, %World] -> IORes String')
PROCESS_EXIT_FFI = ('Foreign call ["C:exit, libc 6", "node:lambda:c => process.exit(c)"] '
                    '[Int, %World] -> IORes Unit')
PUT_CHAR_FFI = ('Foreign call ["C:putchar,libc 6", "node:lambda:x=>process.stdout.write(x)", '
                '"browser:lambda:x=>console.log(x)"] [Char, %World] -> IORes Unit')


@dataclass(frozen=True)
class Var(Expr):
    number: int


@dataclass(frozen=True)
class Literal(Expr):
    value: int


@dataclass(frozen=True)
class Let(Expr):
    variable: int
    value: Expr
    body: Expr


@dataclass(frozen=True)
class Operation(Expr):
    name: str
    arguments: tuple[Expr, ...]


@dataclass(frozen=True)
class Call(Expr):
    name: str
    arguments: tuple[Expr, ...]


@dataclass(frozen=True)
class Erased(Expr):
    """An erased argument or expression, never an integer."""


@dataclass(frozen=True)
class Partial(Expr):
    target: str
    missing: int
    arguments: tuple[Expr, ...]


@dataclass(frozen=True)
class Apply(Expr):
    closure: Expr
    argument: Expr


@dataclass(frozen=True)
class ConstCase(Expr):
    scrutinee: Expr
    alternatives: tuple[tuple[int, Expr], ...]
    default: Expr | None


@dataclass(frozen=True)
class ConstructorArm:
    name: str
    fields: tuple[int, ...]
    body: Expr


@dataclass(frozen=True)
class ConstructorCase(Expr):
    scrutinee: Expr
    alternatives: tuple[ConstructorArm, ...]
    default: Expr | None


@dataclass(frozen=True)
class PlanRow:
    function: str
    item: str
    realization: str
    detail: str


@dataclass(frozen=True)
class ScalarPlan:
    artifact: CheckedArtifact
    entry: str
    functions: tuple[FunctionDef, ...]
    rows: tuple[PlanRow, ...]


@dataclass(frozen=True)
class CompiledImage:
    elf: bytes
    listing: str
    plan: ScalarPlan


def _fields(line: str, count: int, where: str) -> list[str]:
    fields = line.split("\t")
    if len(fields) != count:
        raise ArtifactError("malformed_row", f"{where}: expected {count} tab-separated fields")
    return fields


def parse_checked_artifact_bytes(raw: bytes) -> CheckedArtifact:
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ArtifactError("artifact_not_utf8", str(error)) from error
    if not text.endswith("\n"):
        raise ArtifactError("missing_final_newline", "artifact must end in one newline")
    if "\r" in text or "\x00" in text:
        raise ArtifactError("invalid_artifact_byte", "CR and NUL are forbidden")
    lines = text[:-1].split("\n")
    if len(lines) < 10 or lines[0] != ARTIFACT_HEADER:
        raise ArtifactError("wrong_artifact_header", f"expected {ARTIFACT_HEADER!r}")

    source = _fields(lines[1], 2, "source_sha256")
    if source[0] != "source_sha256" or not SHA256.fullmatch(source[1]):
        raise ArtifactError("malformed_source_digest", source[1] if len(source) > 1 else "missing")
    compiler = _fields(lines[2], 3, "compiler_head")
    if (compiler[0] != "compiler_head" or compiler[1] != "isomorphisms/Idric"
            or not GIT_HEAD.fullmatch(compiler[2])):
        raise ArtifactError("malformed_compiler_head", "full isomorphisms/Idric revision required")
    if lines[3] != "core_typecheck\tPASS":
        raise ArtifactError("core_typecheck_not_pass", lines[3])
    representation = _fields(lines[4], 2, "representation")
    if representation != ["representation", "idris2-anf-show-0.8.0"]:
        raise ArtifactError("unsupported_representation", representation[-1])
    body_digest = _fields(lines[5], 2, "body_sha256")
    if body_digest[0] != "body_sha256" or not SHA256.fullmatch(body_digest[1]):
        raise ArtifactError("malformed_body_digest", body_digest[-1])
    if lines[6] != "definitions_begin" or lines[-2:] != ["definitions_end", "end"]:
        raise ArtifactError("malformed_definition_boundary", "definitions_begin/end and final end required")

    definition_lines = lines[7:-2]
    if not definition_lines:
        raise ArtifactError("empty_definitions", "compiler emitted no one-step definitions")
    body = (BODY_HEADER + "\n" + "\n".join(definition_lines) + "\n").encode()
    actual_body_digest = hashlib.sha256(body).hexdigest()
    if actual_body_digest != body_digest[1]:
        raise ArtifactError("body_digest_mismatch", f"{body_digest[1]} vs {actual_body_digest}")

    definitions: list[tuple[str, str]] = []
    names: set[str] = set()
    for number, line in enumerate(definition_lines, start=8):
        if " = " not in line:
            raise ArtifactError("malformed_definition", f"row {number}")
        name, value = line.split(" = ", 1)
        if not name or name in names:
            code = "duplicate_definition" if name in names else "empty_definition_name"
            raise ArtifactError(code, name)
        names.add(name)
        definitions.append((name, value))
    return CheckedArtifact(raw, source[1], compiler[2], representation[1], body_digest[1],
                           tuple(definitions))


def parse_checked_artifact(path: Path) -> CheckedArtifact:
    return parse_checked_artifact_bytes(path.read_bytes())


def _matching(text: str, opening: int, left: str = "(", right: str = ")") -> int:
    if opening >= len(text) or text[opening] != left:
        raise ArtifactError("malformed_one_step_expression", f"expected {left!r} at {opening}")
    depth = 0
    quote: str | None = None
    escaped = False
    for index in range(opening, len(text)):
        char = text[index]
        if quote is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in {"'", '"'}:
            quote = char
        elif char == left:
            depth += 1
        elif char == right:
            depth -= 1
            if depth == 0:
                return index
    raise ArtifactError("unclosed_one_step_expression", text[opening:opening + 80])


def _outer_parentheses(text: str) -> bool:
    return text.startswith("(") and _matching(text, 0) == len(text) - 1


def _split_top_level(text: str, separator: str) -> list[str]:
    result: list[str] = []
    start = 0
    parens = braces = 0
    quote: str | None = None
    escaped = False
    index = 0
    while index < len(text):
        char = text[index]
        if quote is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            index += 1
            continue
        if char in {"'", '"'}:
            quote = char
        elif char == "(":
            parens += 1
        elif char == ")":
            parens -= 1
        elif char == "{":
            braces += 1
        elif char == "}":
            braces -= 1
        elif parens == 0 and braces == 0 and text.startswith(separator, index):
            result.append(text[start:index])
            start = index + len(separator)
            index = start
            continue
        index += 1
    result.append(text[start:])
    return result


def _split_case_default(text: str) -> tuple[str, str | None]:
    parens = braces = 0
    quote: str | None = None
    escaped = False
    candidate: tuple[int, str] | None = None
    for index, char in enumerate(text):
        if quote is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in {"'", '"'}:
            quote = char
        elif char == "(":
            parens += 1
        elif char == ")":
            parens -= 1
        elif char == "{":
            braces += 1
        elif char == "}":
            braces -= 1
        elif parens == 0 and braces == 0:
            if text.startswith(" Nothing", index):
                candidate = (index, "Nothing")
            elif text.startswith(" Just ", index):
                candidate = (index, text[index + 6:])
    if candidate is None:
        raise ArtifactError("malformed_case_default", text)
    at, default = candidate
    return text[:at], None if default == "Nothing" else default


def parse_expression(source: str) -> Expr:
    text = source.strip()
    while _outer_parentheses(text):
        text = text[1:-1].strip()

    if text in {"[__]", "___", "%MkWorld"}:
        return Erased()
    variable = VARIABLE.fullmatch(text)
    if variable:
        return Var(int(variable.group(1)))
    if INTEGER.fullmatch(text):
        value = int(text)
        if not I64_MIN <= value <= I64_MAX:
            raise UnsupportedError("integer_out_of_range", text)
        return Literal(value)
    if text.startswith('"'):
        # Leave escaped ANF spellings to a future full string decoder.
        if not re.fullmatch(r'"[^"\\\x00-\x1f]*"', text):
            raise UnsupportedError("unsupported_string_literal", text)
        return TextLiteral(text[1:-1].encode("utf-8"))
    if text.startswith("'"):
        try:
            value = ast.literal_eval(text)
        except (SyntaxError, ValueError) as error:
            raise ArtifactError("malformed_character", text) from error
        if not isinstance(value, str) or len(value) != 1:
            raise ArtifactError("malformed_character", text)
        return Literal(ord(value))

    let = re.match(r"%let v([0-9]+) = ", text)
    if let:
        opening = let.end()
        if opening >= len(text) or text[opening] != "(":
            raise ArtifactError("malformed_let", text)
        value_end = _matching(text, opening)
        marker = " in ("
        if not text.startswith(marker, value_end + 1):
            raise ArtifactError("malformed_let", text)
        body_open = value_end + 1 + len(marker) - 1
        body_end = _matching(text, body_open)
        if body_end != len(text) - 1:
            raise ArtifactError("trailing_one_step_expression", text[body_end + 1:])
        return Let(int(let.group(1)), parse_expression(text[opening + 1:value_end]),
                   parse_expression(text[body_open + 1:body_end]))

    if text.startswith("%op "):
        opening = text.find("(", 4)
        if opening < 0 or _matching(text, opening) != len(text) - 1:
            raise ArtifactError("malformed_operation", text)
        name = text[4:opening]
        arguments = text[opening + 1:-1]
        items = () if not arguments else tuple(parse_expression(item)
                                               for item in _split_top_level(arguments, ", "))
        return Operation(name, items)

    if text.startswith("%case "):
        marker = " of { "
        marker_at = text.find(marker, 6)
        if marker_at < 0 or not text.endswith(" }"):
            raise ArtifactError("malformed_case", text)
        scrutinee = parse_expression(text[6:marker_at])
        cases_text, default_text = _split_case_default(text[marker_at + len(marker):-2])
        clauses = _split_top_level(cases_text, "| ")
        if cases_text.startswith("%conalt "):
            arms = []
            for clause in clauses:
                match = re.match(r"%conalt (.+?)\(([^()]*)\) => ", clause)
                if match is None:
                    raise ArtifactError("malformed_constructor_case", clause)
                name, field_text = match.groups()
                fields = field_text.split(", ") if field_text else []
                if any(not VARIABLE.fullmatch(field) for field in fields) or len(set(fields)) != len(fields):
                    raise ArtifactError("malformed_constructor_fields", clause)
                arms.append(ConstructorArm(name, tuple(int(field[1:]) for field in fields),
                                           parse_expression(clause[match.end():])))
            default = None if default_text is None else parse_expression(default_text)
            return ConstructorCase(scrutinee, tuple(arms), default)
        alternatives: list[tuple[int, Expr]] = []
        for alternative in clauses:
            match = re.match(r"%constalt\((-?[0-9]+)\) => ", alternative)
            if not match:
                raise UnsupportedError("unsupported_case_alternative", alternative)
            alternatives.append((int(match.group(1)), parse_expression(alternative[match.end():])))
        default = None if default_text is None else parse_expression(default_text)
        return ConstCase(scrutinee, tuple(alternatives), default)

    partial = re.match(r"<(.+) underapp ([0-9]+)>\(", text)
    if partial:
        opening = partial.end() - 1
        if _matching(text, opening) != len(text) - 1:
            raise ArtifactError("malformed_partial_application", text)
        arguments = text[opening + 1:-1]
        items = () if not arguments else tuple(
            parse_expression(item) for item in _split_top_level(arguments, ", "))
        return Partial(partial.group(1), int(partial.group(2)), items)
    if text.startswith("<") or " underapp " in text:
        raise UnsupportedError("under_application", text)
    application = re.match(r"(v[0-9]+|\[__\]) @ \(", text)
    if application:
        opening = application.end() - 1
        if _matching(text, opening) != len(text) - 1:
            raise ArtifactError("malformed_closure_application", text)
        return Apply(parse_expression(application.group(1)),
                     parse_expression(text[opening + 1:-1]))
    if " @ " in text:
        raise UnsupportedError("closure_application", text)
    opening = text.find("(")
    if opening > 0 and _matching(text, opening) == len(text) - 1:
        name = text[:opening]
        argument_text = text[opening + 1:-1]
        arguments = () if not argument_text else tuple(
            parse_expression(item) for item in _split_top_level(argument_text, ", ")
        )
        return Call(name, arguments)
    raise UnsupportedError("unsupported_one_step_expression", text)


def parse_functions(artifact: CheckedArtifact) -> dict[str, FunctionDef]:
    functions: dict[str, FunctionDef] = {}
    for name, definition in artifact.definitions:
        match = FUNCTION.fullmatch(definition)
        if not match:
            continue
        arguments_text, body = match.groups()
        arguments: list[int] = []
        if arguments_text.strip():
            for item in arguments_text.split(", "):
                if not item.isdigit():
                    raise ArtifactError("malformed_function_argument", f"{name}: {item}")
                arguments.append(int(item))
        functions[name] = FunctionDef(name, tuple(arguments), body)
    return functions


def _main_name(functions: Mapping[str, FunctionDef]) -> str:
    candidates = [name for name in functions
                  if name == "main" or (name.endswith(".main") and "{" not in name)]
    if len(candidates) != 1:
        raise UnsupportedError("entry_function_count", f"expected one checked main, got {candidates}")
    return candidates[0]


def _let_variables(expression: Expr) -> set[int]:
    if isinstance(expression, Let):
        return {expression.variable} | _let_variables(expression.value) | _let_variables(expression.body)
    if isinstance(expression, (Operation, Call)):
        result: set[int] = set()
        for argument in expression.arguments:
            result |= _let_variables(argument)
        return result
    if isinstance(expression, ConstCase):
        result = _let_variables(expression.scrutinee)
        for _, alternative in expression.alternatives:
            result |= _let_variables(alternative)
        if expression.default is not None:
            result |= _let_variables(expression.default)
        return result
    return set()


@dataclass(frozen=True)
class KnownClosure:
    target: str
    missing: int
    captured: tuple[KnownValue, ...]


@dataclass(frozen=True)
class KnownConstructor:
    name: str
    fields: tuple[KnownValue, ...]


@dataclass(frozen=True)
class KnownArgument:
    address: Var


Binding = tuple[int, Expr]


@dataclass(frozen=True)
class ConstructorChoice:
    scrutinee: Var | Literal
    arms: tuple[tuple[int | None, tuple[Binding, ...], KnownConstructor | ConstructorChoice], ...]


KnownValue = Var | Literal | Erased | KnownClosure | KnownConstructor | KnownArgument | TextLiteral | ConstructorChoice


class KnownClosureSpecializer:
    """Bounded, first-order specialization of checked ANF, not a source interpreter.

    Each scalar computation is emitted once into a fresh lexical binding. Closures
    and erased values are compile-time shapes; captures refer to already bound
    machine values, never to expressions that could repeat an effect. Saturation
    expands the exact named body; recursion and closure-valued case joins are not
    supported by this deliberately small route.
    """

    def __init__(self, functions: Mapping[str, FunctionDef], entry: str,
                 constructors: Mapping[str, int] | None = None,
                 argument_primitives: Mapping[str, str] | None = None,
                 *, put_char_declaration: str | None = None, exit_declaration: str | None = None):
        self.functions = functions
        self.constructors = {} if constructors is None else constructors
        self.argument_primitives = argument_primitives or {}
        self.put_char_declaration = put_char_declaration
        self.exit_declaration = exit_declaration
        self.entry = entry
        self.next_variable = max(functions[entry].arguments, default=-1) + 1
        arguments = functions[entry].arguments
        # Used only as putChar's unused native-world operand.
        self.world = Var(arguments[0]) if arguments else Literal(0)
        self.active: list[str] = []
        self.rows: list[PlanRow] = []
        self.changed = False
        self.budget = 20000
        self.parsed: dict[str, Expr] = {}

    @staticmethod
    def scalar(value: KnownValue, where: str) -> Var | Literal:
        if isinstance(value, Erased):
            raise UnsupportedError("observable_erased_value", where)
        if isinstance(value, (KnownArgument, TextLiteral)):
            raise UnsupportedError("string_as_scalar", where)
        if isinstance(value, (KnownConstructor, ConstructorChoice)):
            raise UnsupportedError("observable_constructor", where)
        if not isinstance(value, (Var, Literal)):
            raise UnsupportedError("observable_closure_value", where)
        return value

    @staticmethod
    def require_atoms(arguments: Sequence[Expr], where: str) -> None:
        if any(not isinstance(argument, (Var, Literal, Erased, TextLiteral)) for argument in arguments):
            raise UnsupportedError("non_atomic_operand", where)

    def bind(self, bindings: list[Binding], expression: Expr) -> Var:
        number = self.next_variable
        self.next_variable += 1
        bindings.append((number, expression))
        return Var(number)

    @staticmethod
    def finish(bindings: Sequence[Binding], result: Expr) -> Expr:
        for number, value in reversed(bindings):
            result = Let(number, value, result)
        return result

    def check_constructor(self, name: str, count: int) -> None:
        if name not in self.constructors:
            raise UnsupportedError("unsupported_constructor", name)
        if self.constructors[name] != count:
            raise ArtifactError("constructor_arity", f"{name}: expected {self.constructors[name]}, got {count}")

    def arity(self, target: str) -> int:
        # Both direct calls and partial applications pass this check. A
        # familiar name alone cannot justify emitting a write syscall.
        if target == "System.prim__exit":
            if self.exit_declaration != PROCESS_EXIT_FFI:
                raise UnsupportedError("unsupported_exit_declaration", target)
            return 2
        if target == "Prelude.IO.prim__putChar":
            if self.put_char_declaration != PUT_CHAR_FFI:
                raise UnsupportedError("unsupported_putchar_declaration", target)
            return 2
        if target in self.argument_primitives:
            return 1 if self.argument_primitives[target] == ARGUMENT_COUNT_FFI else 2
        if target not in self.functions:
            if target.startswith("%con "):
                raise UnsupportedError("unsupported_constructor", target)
            raise UnsupportedError("unsupported_call", target)
        return len(self.functions[target].arguments)

    def call(self, target: str, arguments: tuple[KnownValue, ...],
             bindings: list[Binding]) -> KnownValue:
        if target.startswith("%con "):
            name = target[5:]
            self.check_constructor(name, len(arguments))
            self.changed = True
            self.rows.append(PlanRow(self.active[-1], name, "known_constructor", f"fields={len(arguments)}"))
            return KnownConstructor(name, arguments)
        arity = self.arity(target)
        if len(arguments) != arity:
            code = "putchar_arity" if target == "Prelude.IO.prim__putChar" else "call_arity"
            raise ArtifactError(code, f"{target}: {len(arguments)} vs {arity}")
        if target in self.argument_primitives:
            if not isinstance(arguments[-1], (Erased, Literal, Var)):
                raise UnsupportedError("invalid_world_argument", target)
            self.changed = True
            self.rows.append(PlanRow(self.active[-1], target, "process_argument", "original process stack"))
            if self.argument_primitives[target] == ARGUMENT_COUNT_FFI:
                return self.bind(bindings, ArgumentCount())
            index = self.scalar(arguments[0], target + " index")
            return KnownArgument(self.bind(bindings, ArgumentAt(index)))
        if target == "System.prim__exit":
            if not isinstance(arguments[1], Erased):
                raise UnsupportedError("invalid_world_argument", target)
            status = self.scalar(arguments[0], target + " status")
            self.changed = True
            return self.bind(bindings, Call(target, (status, self.world)))
        if target == "Prelude.IO.prim__putChar":
            byte = self.scalar(arguments[0], target + " character")
            # The world slot is not observable by this particular native
            # primitive. Erased arguments are never replaced by zero as data.
            world = arguments[1]
            if isinstance(world, (KnownArgument, TextLiteral)):
                raise UnsupportedError("invalid_world_argument", target)
            if isinstance(world, (KnownConstructor, ConstructorChoice)):
                raise UnsupportedError("observable_constructor", target + " world")
            if isinstance(world, KnownClosure):
                raise UnsupportedError("observable_closure_value", target + " world")
            return self.bind(bindings, Call(target, (byte, self.world)))
        if target in self.active:
            raise UnsupportedError("recursive_call", " -> ".join((*self.active, target)))
        function = self.functions[target]
        if len(set(function.arguments)) != len(function.arguments):
            raise ArtifactError("duplicate_function_argument", target)
        if target not in self.parsed:
            self.parsed[target] = (function.expression if function.expression is not None
                                   else parse_expression(function.body_text))
        self.active.append(target)
        try:
            return self.evaluate(self.parsed[target], dict(zip(function.arguments, arguments)),
                                 bindings, target)
        finally:
            self.active.pop()

    def charge(self, where: str, cost: int = 1) -> None:
        self.budget -= cost
        if self.budget < 0:
            raise UnsupportedError("specialization_budget", where)

    def evaluate(self, expression: Expr, environment: Mapping[int, KnownValue],
                 bindings: list[Binding], where: str) -> KnownValue:
        self.charge(where)
        if isinstance(expression, TextLiteral):
            self.changed = True
            return expression
        if isinstance(expression, Literal):
            return expression
        if isinstance(expression, Erased):
            self.changed = True
            return expression
        if isinstance(expression, Var):
            if expression.number not in environment:
                raise ArtifactError("unknown_temporary", f"{where}.v{expression.number}")
            return environment[expression.number]
        if isinstance(expression, Let):
            value = self.evaluate(expression.value, environment, bindings, where)
            if isinstance(value, ConstructorChoice):
                return self.continue_choice(expression, value, environment, bindings, where)
            extended = dict(environment)
            extended[expression.variable] = value
            return self.evaluate(expression.body, extended, bindings, where)
        if isinstance(expression, Operation):
            self.require_atoms(expression.arguments, expression.name)
            values = tuple(self.evaluate(item, environment, bindings, where) for item in expression.arguments)
            if expression.name == "==String" and len(values) == 2:
                left, right = values
                if isinstance(left, TextLiteral):
                    left, right = right, left
                if not isinstance(left, KnownArgument) or not isinstance(right, TextLiteral):
                    raise UnsupportedError("unsupported_string_comparison", where)
                return self.bind(bindings, ArgumentEquals(left.address, right.data))
            arguments = tuple(self.scalar(value, where + " " + expression.name) for value in values)
            return self.bind(bindings, Operation(expression.name, arguments))
        if isinstance(expression, Call):
            self.require_atoms(expression.arguments, expression.name)
            arguments = tuple(self.evaluate(item, environment, bindings, where)
                              for item in expression.arguments)
            return self.call(expression.name, arguments, bindings)
        if isinstance(expression, Partial):
            self.changed = True
            self.require_atoms(expression.arguments, expression.target)
            arity = self.arity(expression.target)
            if expression.missing <= 0 or len(expression.arguments) + expression.missing != arity:
                raise ArtifactError("partial_application_arity",
                                    f"{expression.target}: arity={arity}, "
                                    f"captured={len(expression.arguments)}, missing={expression.missing}")
            captured = tuple(self.evaluate(item, environment, bindings, where)
                             for item in expression.arguments)
            self.rows.append(PlanRow(where, expression.target, "closure_capture",
                                     f"arity={arity}; captured={len(captured)}; missing={expression.missing}"))
            return KnownClosure(expression.target, expression.missing, captured)
        if isinstance(expression, Apply):
            self.changed = True
            self.require_atoms((expression.closure, expression.argument), where + " application")
            closure = self.evaluate(expression.closure, environment, bindings, where)
            argument = self.evaluate(expression.argument, environment, bindings, where)
            if isinstance(closure, Erased):
                raise UnsupportedError("observable_erased_value", where + " closure target")
            if not isinstance(closure, KnownClosure):
                raise UnsupportedError("unknown_closure_target", where)
            captured = (*closure.captured, argument)
            missing = closure.missing - 1
            self.rows.append(PlanRow(where, closure.target, "closure_apply",
                                     f"captured={len(captured)}; missing={missing}; "
                                     f"argument={'erased' if isinstance(argument, Erased) else 'value'}"))
            if missing:
                return KnownClosure(closure.target, missing, captured)
            self.rows.append(PlanRow(where, closure.target, "closure_saturated",
                                     "exact named body; ordered arguments"))
            return self.call(closure.target, captured, bindings)
        if isinstance(expression, ConstructorCase):
            self.require_atoms((expression.scrutinee,), where + " constructor case")
            value = self.evaluate(expression.scrutinee, environment, bindings, where)
            if not isinstance(value, KnownConstructor):
                raise UnsupportedError("unknown_constructor_scrutinee", where)
            by_name = {}
            for arm in expression.alternatives:
                self.check_constructor(arm.name, len(arm.fields))
                if arm.name in by_name:
                    raise ArtifactError("duplicate_constructor_arm", arm.name)
                by_name[arm.name] = arm
            self.changed = True
            if value.name in by_name:
                arm = by_name[value.name]
                bound = dict(environment)
                bound.update(zip(arm.fields, value.fields))
                self.rows.append(PlanRow(where, value.name, "constructor_match", f"fields={len(arm.fields)}"))
                return self.evaluate(arm.body, bound, bindings, where)
            if expression.default is None:
                raise UnsupportedError("unmatched_constructor", value.name)
            self.rows.append(PlanRow(where, value.name, "constructor_default", "known nonmatching alternative"))
            return self.evaluate(expression.default, environment, bindings, where)
        if isinstance(expression, ConstCase):
            self.require_atoms((expression.scrutinee,), where + " case")
            scrutinee = self.scalar(self.evaluate(expression.scrutinee, environment, bindings, where),
                                    where + " case scrutinee")
            branches: list[tuple[int | None, list[Binding], KnownValue]] = []
            for constant, body in expression.alternatives:
                branch: list[Binding] = []
                branches.append((constant, branch, self.evaluate(body, environment, branch, where)))
            if expression.default is not None:
                branch = []
                branches.append((None, branch, self.evaluate(expression.default, environment, branch, where)))
            if not branches:
                raise ArtifactError("empty_case", where)
            return self.join_case(scrutinee, branches, bindings, where)
        raise AssertionError(type(expression))

    def continue_choice(self, expression: Let, value: ConstructorChoice,
                        environment: Mapping[int, KnownValue], bindings: list[Binding],
                        where: str) -> KnownValue:
        # A constructor carries a shape, not a scalar branch result. Specialize
        # the continuation inside each arm, after that arm's effects. The emitted
        # runtime case executes only one continuation. Charge the same budget
        # for every revisited arm and copied binding, even on nested choices.
        branches = []
        for constant, prefix, constructor in value.arms:
            self.charge(where, 1 + len(prefix))
            branch = list(prefix)
            if isinstance(constructor, ConstructorChoice):
                result = self.continue_choice(expression, constructor, environment, branch, where)
            else:
                extended = dict(environment)
                extended[expression.variable] = constructor
                result = self.evaluate(expression.body, extended, branch, where)
            branches.append((constant, branch, result))
        return self.join_case(value.scrutinee, branches, bindings, where)

    def join_case(self, scrutinee: Var | Literal,
                  branches: list[tuple[int | None, list[Binding], KnownValue]],
                  bindings: list[Binding], where: str) -> KnownValue:
        if all(isinstance(result, (KnownConstructor, ConstructorChoice))
               for _, _, result in branches):
            self.changed = True
            self.rows.append(PlanRow(where, "case", "constructor_choice", f"arms={len(branches)}"))
            return ConstructorChoice(scrutinee, tuple(
                (constant, tuple(branch), result) for constant, branch, result in branches))
        erased = all(isinstance(value, Erased) for _, _, value in branches)
        if any(isinstance(value, KnownClosure) for _, _, value in branches):
            raise UnsupportedError("closure_case_result", where)
        if not erased and any(isinstance(value, Erased) for _, _, value in branches):
            raise UnsupportedError("incompatible_case_result", where)
        if erased:
            self.changed = True
        alternatives: list[tuple[int, Expr]] = []
        default = None
        for constant, branch, value in branches:
            lowered = self.finish(branch, Literal(0) if erased else self.scalar(value, where))
            if constant is None:
                default = lowered
            else:
                alternatives.append((constant, lowered))
        joined = self.bind(bindings, ConstCase(scrutinee, tuple(alternatives), default))
        return Erased() if erased else joined

    def run(self) -> tuple[Expr, tuple[PlanRow, ...]] | None:
        bindings: list[Binding] = []
        result = self.call(self.entry, tuple(Erased() for _ in self.functions[self.entry].arguments), bindings)
        if isinstance(result, (KnownArgument, TextLiteral)):
            raise UnsupportedError("escaping_string", self.entry)
        if isinstance(result, (KnownConstructor, ConstructorChoice)):
            raise UnsupportedError("escaping_constructor", self.entry)
        if isinstance(result, KnownClosure):
            raise UnsupportedError("escaping_closure", self.entry)
        if isinstance(result, Erased):
            self.changed = True
        if not self.changed:
            # Keep the existing first-order native call convention. The walk
            # above still proves erased entry arguments cannot become data.
            return None
        expression = self.finish(bindings, Literal(0) if isinstance(result, Erased) else result)
        return expression, tuple(self.rows)


# Symbolic indices used only while proving [0 .. argc - 1]. Real temporaries
# are nonnegative. The opaque sentinels cannot occur in a checked program.
class _Index(Var):
    """A proof atom, distinct from all parsed Var instances."""


_INDEX = _Index(-1)
_NEXT = _Index(-2)
_TAIL = object()
_RESULT = object()


@dataclass(frozen=True, eq=False)
class _Marker:
    kind: str

    def __str__(self):
        return self.kind


_INDICES = KnownConstructor(_Marker("argument-indices"), ())
_DEFERRED = _Marker("proved-argument-tail")
_VECTOR_ACTION = _Marker("proved-argument-vector")
_VECTOR = _Marker("argument-vector")
_NIL = KnownConstructor("_builtin.NIL", ())


def _cell(head, tail):
    return KnownConstructor("_builtin.CONS", (head, tail))


def _replace(items, index, value):
    return items[:index] + (value,) + items[index + 1:]


class _Demand(Exception):
    pass


@dataclass
class _Induction:
    target: str
    successor: tuple | None
    traversal: bool
    called: bool = False
    read: bool = False
    applied: bool = False


class ArgumentListSpecializer(KnownClosureSpecializer):
    """Fuse a proved finite index stream and its ordered argv traversal.

    Retry only a recursive program with both checked argument primitives.
    No helper names, input arity limit or source patterns are assumed. The
    hypotheses cannot escape the proof, and any unproved operation or effect
    during an induction step rejects fusion.
    """

    def run(self):
        prefix = None
        n = self.count_slot = Var(self.next_variable)
        self.next_variable += 1
        self.proof = None
        self.site = None
        self.last = set()
        self.invocations = []
        self.unrolling = False
        bodies = {}
        # [0 .. argc - 1] has a separate singleton implementation. Prove
        # the open-ended family before considering the two small counts.
        for count in (n, Literal(1), Literal(0)):
            self.count = count
            # Use identical names in the common prefix and disjoint names
            # after the count. Preserve the original order of earlier IO.
            self.tail_start = self.next_variable
            self.next_variable = n.number + 1
            self.counted = self.proved_vector = self.applied = self.checking_small = False
            result = super().run()
            if result is None or not (self.counted and self.proved_vector and self.applied and self.site):
                raise UnsupportedError("unproved_argument_list", self.entry)
            body = result[0]
            before = []
            while isinstance(body, Let):
                before.append((body.variable, body.value))
                body = body.body
                if before[-1] == (n.number, ArgumentCount()):
                    break
            else:
                raise UnsupportedError("conditional_argument_count", self.entry)
            if prefix is not None and before != prefix:
                raise UnsupportedError("unstable_argument_prefix", self.entry)
            prefix = before
            bodies[count] = body
        body = ConstCase(n, ((0, bodies[Literal(0)]), (1, bodies[Literal(1)])), bodies[n])
        return self.finish(prefix, body), tuple(self.rows)

    def bind(self, bindings, expression):
        proof = self.proof
        if isinstance(expression, ArgumentCount) and not proof:
            if self.counted:
                raise UnsupportedError("duplicate_argument_count", self.entry)
            self.counted = True
            bindings.append((self.count_slot.number, expression))
            self.next_variable = max(self.tail_start, self.next_variable)
            return self.count
        if isinstance(expression, ArgumentAt) and not proof and not self.checking_small:
            raise UnsupportedError("extra_argument_read", self.entry)
        if isinstance(expression, ArgumentAt) and proof and proof.traversal:
            if proof.read or proof.applied or expression.index != _INDEX:
                raise UnsupportedError("unproved_argument_read", proof.target)
            proof.read = True
            return _INDEX
        if isinstance(expression, Operation):
            name, args = expression.name, expression.arguments
            if name == "cast-Integer-Int" and len(args) == 1 and isinstance(args[0], Literal):
                return args[0]
            if len(args) == 2 and all(isinstance(a, Literal) for a in args):
                a, b = (item.value for item in args)
                value = {"-Int": a - b, "+Int": a + b, ">Int": a > b, ">=Int": a >= b,
                         "<Int": a < b, "<=Int": a <= b, "==Int": a == b}.get(name)
                if value is not None and I64_MIN <= value <= I64_MAX:
                    return Literal(int(value))
            if not proof and isinstance(self.count, Var):
                if name == ">Int" and args == (self.count, Literal(0)):
                    return Literal(1)
                if name == "-Int" and args == (self.count, Literal(1)):
                    last = super().bind(bindings, expression)
                    self.last.add(last)
                    return last
                if name == "<Int" and len(args) == 2 and args[0] == Literal(0) and args[1] in self.last:
                    return Literal(1)
            if proof and not proof.traversal:
                if name == ">=Int" and len(args) == 2 and args[0] == _INDEX and args[1] in self.last:
                    return Literal(int(proof.successor is None))
                if name == "+Int" and args == (_INDEX, Literal(1)) and proof.successor is not None:
                    return _NEXT
        if proof:
            raise UnsupportedError("unproved_argument_effect", proof.target)
        return super().bind(bindings, expression)

    def prove_indices(self, target, args, pos, capture):
        # Replace just the head and its matching thunk capture. The recursive
        # call must carry the same predicate and step, advancing both by one.
        thunk = args[pos].fields[1]

        def with_head(index):
            tail = KnownClosure(thunk.target, thunk.missing, _replace(thunk.captured, capture, index))
            return _replace(args, pos, _cell(index, tail))

        for successor in (None, with_head(_NEXT)):
            proof = self.proof = _Induction(target, successor, False)
            result = super().call(target, with_head(_INDEX), [])
            if (result != _cell(_INDEX, _NIL if successor is None else _RESULT)
                    or proof.called != (successor is not None)):
                raise UnsupportedError("unproved_argument_range", target)
        self.proof = None
        self.rows.append(PlanRow(target, "range", "argument_indices", "0 through argc-1"))
        return _INDICES

    def prove_traversal(self, target, args):
        if sum(a is _INDICES for a in args) != 1:
            raise UnsupportedError("unproved_argument_traversal", target)
        pos = args.index(_INDICES)
        # Empty gives pure []; cons must read exactly the symbolic head,
        # then perform the deferred tail action, preserving both results.
        for nonempty in (False, True):
            successor = _replace(args, pos, _TAIL) if nonempty else None
            proof = self.proof = _Induction(target, successor, True)
            argument = _cell(_INDEX, _TAIL) if nonempty else _NIL
            action = super().call(target, _replace(args, pos, argument), [])
            if not isinstance(action, KnownClosure) or action.missing != 1 or proof.read:
                raise UnsupportedError("unproved_argument_action", target)
            result = self.call(action.target, (*action.captured, Erased()), [])
            if (result != (_cell(KnownArgument(_INDEX), _RESULT) if nonempty else _NIL)
                    or (proof.called, proof.read, proof.applied) != (nonempty,) * 3):
                raise UnsupportedError("unproved_argument_traversal", target)
        self.proof = None
        self.rows.append(PlanRow(target, "traversal", "argument_vector", "one ordered read per index"))
        if self.proved_vector:
            raise UnsupportedError("duplicate_argument_traversal", target)
        self.proved_vector = True
        return KnownClosure(_VECTOR_ACTION, 1, ())

    def check_small(self, target, action):
        # Prove the actual count-consuming function separately at 0 and 1.
        # A successful general induction says nothing about these paths.
        if self.proved_vector or not isinstance(action, KnownClosure) or action.missing != 1:
            raise UnsupportedError("unproved_small_argument_action", target)
        self.proved_vector = self.checking_small = True
        probe = []
        value = self.call(action.target, (*action.captured, Erased()), probe)
        self.checking_small = False
        if self.count == Literal(0):
            valid = not probe and value == _NIL
        else:
            valid = (len(probe) == 1 and probe[0][1] == ArgumentAt(Literal(0))
                     and value == _cell(KnownArgument(Var(probe[0][0])), _NIL))
        if not valid:
            raise UnsupportedError("unproved_small_argument_list", target)
        return KnownClosure(_VECTOR_ACTION, 1, ())

    def call(self, target, arguments, bindings):
        proof = self.proof
        if target is _DEFERRED:
            if not (proof and proof.read and not proof.applied and arguments == (Erased(),)):
                raise UnsupportedError("unproved_argument_order", self.entry)
            proof.applied = True
            return _RESULT
        if target is _VECTOR_ACTION:
            if proof or self.applied or arguments != (Erased(),):
                raise UnsupportedError("unproved_argument_world", self.entry)
            self.applied = True
            if self.count == Literal(0):
                return _NIL
            if self.count == Literal(1):
                return _cell(KnownArgument(super().bind(bindings, ArgumentAt(Literal(0)))), _NIL)
            return KnownConstructor(_VECTOR, (Literal(0),))
        primitive = target in self.argument_primitives or target == "Prelude.IO.prim__putChar"
        if primitive and arguments[-1:] != (Erased(),):
            raise UnsupportedError("unproved_argument_world", target)
        if proof and target == proof.target:
            if proof.called or arguments != proof.successor:
                raise UnsupportedError("unproved_argument_recursion", target)
            proof.called = True
            return KnownClosure(_DEFERRED, 1, ()) if proof.traversal else _RESULT
        if target in self.active and not self.unrolling:
            old = next((args for name, args in reversed(self.invocations) if name == target), ())
            # Only unfold an immediately captured closure at saturation, or
            # a single structural call from a singleton list to the empty list.
            captured = any(isinstance(x, KnownClosure) and x.target == target and x.missing == 1
                           and arguments == (*x.captured, Erased()) for x in old)
            final = (not proof and self.count == Literal(1)
                     and any(isinstance(x, KnownConstructor) and x.name == "_builtin.CONS"
                             and len(x.fields) == 2 and x.fields[1] == _NIL and arguments == _replace(old, i, _NIL)
                             for i, x in enumerate(old)))
            if captured or final:
                self.unrolling = True
                stack = self.active
                self.active = [name for name in stack if name != target]
                try:
                    return super().call(target, arguments, bindings)
                finally:
                    self.active = stack
                    self.unrolling = False
        if not proof and target in self.functions and isinstance(self.count, Var):
            for pos, item in enumerate(arguments):
                if (isinstance(item, KnownConstructor) and item.name == "_builtin.CONS"
                        and len(item.fields) == 2 and item.fields[0] == Literal(0) and isinstance(item.fields[1], KnownClosure)):
                    thunk = item.fields[1]
                    hits = [i for i, x in enumerate(thunk.captured) if x == Literal(0)]
                    if thunk.missing == 1 and len(hits) == 1:
                        return self.prove_indices(target, arguments, pos, hits[0])
        self.invocations.append((target, arguments))
        start = len(bindings)
        try:
            value = super().call(target, arguments, bindings)
            if value is self.count and bindings[start:] not in ([], [(self.count_slot.number, ArgumentCount())]):
                raise UnsupportedError("unproved_argument_count", target)
            # Identify the checked function mapping this very argc value to
            # the proved action. Revisit that same site for both small counts.
            if isinstance(self.count, Var):
                if isinstance(value, KnownClosure) and value.target is _VECTOR_ACTION:
                    positions = [i for i, arg in enumerate(arguments) if arg is self.count]
                    if len(positions) == 1:
                        if self.site or any(Var(i) not in self.last for i, _ in bindings[start:]):
                            raise UnsupportedError("unproved_argument_site", target)
                        self.site = (target, positions[0])
            elif target == self.site[0]:
                if arguments[self.site[1]] is not self.count or len(bindings) != start:
                    raise UnsupportedError("unproved_argument_site", target)
                return self.check_small(target, value)
            return value
        except _Demand:
            if len(bindings) != start:
                raise UnsupportedError("unproved_argument_effect", target)
            return self.prove_traversal(target, arguments)
        finally:
            self.invocations.pop()

    def evaluate(self, expression, environment, bindings, where):
        if isinstance(expression, ConstCase):
            self.require_atoms((expression.scrutinee,), where)
            test = self.evaluate(expression.scrutinee, environment, bindings, where)
            if isinstance(test, Literal):
                for number, body in expression.alternatives:
                    if number == test.value:
                        return self.evaluate(body, environment, bindings, where)
                if expression.default is None:
                    raise UnsupportedError("uncovered_argument_case", where)
                return self.evaluate(expression.default, environment, bindings, where)
            if self.proof:
                raise UnsupportedError("unproved_argument_condition", where)
        if isinstance(expression, ConstructorCase) and isinstance(expression.scrutinee, Var):
            number = expression.scrutinee.number
            value = environment.get(number)
            if value is _INDICES:
                if self.proof:
                    raise UnsupportedError("unproved_argument_demand", where)
                raise _Demand
            if isinstance(value, KnownConstructor) and value.name is _VECTOR:
                if self.proof:
                    raise UnsupportedError("unproved_argument_demand", where)
                # Two initial cells are guaranteed. Each subsequent cell
                # is reached only in the previous nonempty continuation.
                offset = value.fields[0].value
                branch = [] if offset >= 2 else bindings
                address = super().bind(branch, ArgumentAt(Literal(offset)))
                cons = _cell(KnownArgument(address), KnownConstructor(_VECTOR, (Literal(offset + 1),)))
                more = super().evaluate(expression, {**environment, number: cons}, branch, where)
                if offset < 2:
                    return more
                empty = []
                end = super().evaluate(expression, {**environment, number: _NIL}, empty, where)
                return self.join_case(self.count, [(offset, empty, end), (None, branch, more)], bindings, where)
        return super().evaluate(expression, environment, bindings, where)


@dataclass(frozen=True)
class IntRange:
    low: int
    high: int


# None denotes a typed argv string address. Only a string operation may use it.
ProofValue = IntRange | None


class ExactRangeProof:
    """Prove the deliberately bounded scalar route before emitting machine code.

    The proof tracks intervals, including exact constants, to establish that
    every reachable scalar fits signed i64 and each putChar fits one byte.  Lowering still emits the original arithmetic, comparisons, branches,
    and calls; no proved result is substituted into the executable.
    """

    def __init__(self, functions: Mapping[str, FunctionDef]):
        self.functions = functions
        self.active: list[str] = []

    @staticmethod
    def bounded(low: int, high: int, where: str) -> IntRange:
        if low < I64_MIN or high > I64_MAX:
            raise UnsupportedError("unproved_integer_range", f"{where}: [{low}, {high}]")
        return IntRange(low, high)

    @staticmethod
    def scalar(value: ProofValue, where: str) -> IntRange:
        if value is None:
            raise UnsupportedError("string_as_scalar", where)
        return value

    def expression(self, expression: Expr, environment: Mapping[int, ProofValue], where: str) -> ProofValue:
        def scalar(item: Expr) -> IntRange:
            return self.scalar(self.expression(item, environment, where), where)

        if isinstance(expression, Literal):
            return self.bounded(expression.value, expression.value, where)
        if isinstance(expression, ArgumentCount):
            return IntRange(0, I64_MAX)
        if isinstance(expression, ArgumentAt):
            scalar(expression.index)
            return None  # Index bounds are checked at the actual use.
        if isinstance(expression, ArgumentEquals):
            if self.expression(expression.address, environment, where) is not None:
                raise UnsupportedError("expected_argument_string", where)
            return IntRange(0, 1)
        if isinstance(expression, Var):
            if expression.number not in environment:
                raise UnsupportedError("unproved_runtime_value", f"{where}: v{expression.number}")
            return environment[expression.number]
        if isinstance(expression, Let):
            value = self.expression(expression.value, environment, where)
            extended = dict(environment)
            extended[expression.variable] = value
            return self.expression(expression.body, extended, where)
        if isinstance(expression, Operation):
            arguments = [scalar(item) for item in expression.arguments]
            if expression.name == "cast-Integer-Int" and len(arguments) == 1:
                return arguments[0]
            if expression.name in {"cast-Int-Char", "cast-Integer-Char"} and len(arguments) == 1:
                value = arguments[0]
                if value.low < 0 or value.high > 255:
                    raise UnsupportedError("putchar_not_one_byte", f"{where}: {value}")
                return value
            if len(arguments) == 2:
                left, right = arguments
                if expression.name in {"+Int", "+Integer"}:
                    return self.bounded(left.low + right.low, left.high + right.high, where)
                if expression.name in {"-Int", "-Integer"}:
                    return self.bounded(left.low - right.high, left.high - right.low, where)
                if expression.name in {"*Int", "*Integer"}:
                    products = [x * y for x in (left.low, left.high) for y in (right.low, right.high)]
                    return self.bounded(min(products), max(products), where)
                if expression.name in {"<Int", "<Integer"}:
                    return IntRange(int(left.high < right.low), int(left.low < right.high))
                if expression.name in {"<=Int", "<=Integer"}:
                    return IntRange(int(left.high <= right.low), int(left.low <= right.high))
                if expression.name in {"==Int", "==Integer"}:
                    equal = left.low == left.high == right.low == right.high
                    overlap = left.low <= right.high and right.low <= left.high
                    return IntRange(int(equal), int(overlap))
            raise UnsupportedError("unsupported_operation", expression.name)
        if isinstance(expression, Call):
            arguments = [self.expression(item, environment, where) for item in expression.arguments]
            if expression.name == "System.prim__exit":
                if len(arguments) != 2:
                    raise ArtifactError("exit_arity", str(len(arguments)))
                status = self.scalar(arguments[0], where)
                if status.low < 0 or status.high > 255:
                    raise UnsupportedError("exit_status_not_one_byte", f"{where}: {status}")
                return IntRange(0, 0)
            if expression.name == "Prelude.IO.prim__putChar":
                if len(arguments) != 2:
                    raise ArtifactError("putchar_arity", str(len(arguments)))
                byte = self.scalar(arguments[0], where)
                if byte.low < 0 or byte.high > 255:
                    raise UnsupportedError("putchar_not_one_byte", f"{where}: {byte}")
                return IntRange(0, 0)
            return self.call(expression.name, arguments)
        if isinstance(expression, ConstCase):
            test = scalar(expression.scrutinee)
            covered = set()
            results = []
            for constant, alternative in expression.alternatives:
                if test.low <= constant <= test.high and constant not in covered:
                    covered.add(constant)
                    results.append(scalar(alternative))
            if len(covered) < test.high - test.low + 1:
                if expression.default is None:
                    raise UnsupportedError("unreachable_case_reached", f"{where}: {test}")
                results.append(scalar(expression.default))
            return IntRange(min(v.low for v in results), max(v.high for v in results))
        raise AssertionError(type(expression))

    def call(self, name: str, arguments: Sequence[ProofValue]) -> ProofValue:
        if name not in self.functions:
            raise UnsupportedError("unsupported_call", name)
        function = self.functions[name]
        if len(arguments) != len(function.arguments):
            raise ArtifactError("call_arity", f"{name}: {len(arguments)} vs {len(function.arguments)}")
        if name in self.active:
            raise UnsupportedError("recursive_call", " -> ".join((*self.active, name)))
        self.active.append(name)
        try:
            environment = dict(zip(function.arguments, arguments))
            return self.expression(function.expression if function.expression is not None
                                   else parse_expression(function.body_text), environment, name)
        finally:
            self.active.pop()

    def check(self, entry: str) -> None:
        function = self.functions[entry]
        self.call(entry, [IntRange(0, 0)] * len(function.arguments))


class Assembler:
    def __init__(self) -> None:
        self.code = bytearray()
        self.labels: dict[str, int] = {}
        self.fixups: list[tuple[int, str]] = []
        self.records: list[tuple[int, int, str]] = []

    def emit(self, raw: bytes, text: str) -> None:
        start = len(self.code)
        self.code.extend(raw)
        self.records.append((start, len(self.code), text))

    def label(self, name: str) -> None:
        if name in self.labels:
            raise AssertionError(f"duplicate label {name}")
        self.labels[name] = len(self.code)

    def rel32(self, prefix: bytes, label: str, text: str) -> None:
        start = len(self.code)
        self.code.extend(prefix)
        at = len(self.code)
        self.code.extend(b"\x00\x00\x00\x00")
        self.fixups.append((at, label))
        self.records.append((start, len(self.code), text))

    def finish(self) -> tuple[bytes, str]:
        for at, label in self.fixups:
            if label not in self.labels:
                raise UnsupportedError("undefined_machine_label", label)
            displacement = self.labels[label] - (at + 4)
            if not -(1 << 31) <= displacement < (1 << 31):
                raise UnsupportedError("branch_out_of_range", label)
            struct.pack_into("<i", self.code, at, displacement)
        listing = "\n".join(
            f"{start:04x}  {bytes(self.code[start:end]).hex(' '):<38} {text}"
            for start, end, text in self.records
        ) + "\n"
        return bytes(self.code), listing


RAX, RCX, RDX, RBX, RSP, RBP, RSI, RDI = range(8)
R8, R9, R10, R11 = range(8, 12)
ARGUMENT_REGISTERS = (RDI, RSI, RDX, RCX, R8, R9)
REGISTER_NAMES = ("rax", "rcx", "rdx", "rbx", "rsp", "rbp", "rsi", "rdi",
                  "r8", "r9", "r10", "r11")


def _register_name(register: int) -> str:
    return REGISTER_NAMES[register]


def _rex(*, register: int = 0, index: int = 0, base: int = 0, width: int = 1) -> bytes:
    return bytes([0x40 | (width << 3) | (((register >> 3) & 1) << 2)
                  | (((index >> 3) & 1) << 1) | ((base >> 3) & 1)])


def _modrm(mode: int, register: int, base: int) -> bytes:
    return bytes([(mode << 6) | ((register & 7) << 3) | (base & 7)])


def _sib(scale: int, index: int, base: int) -> bytes:
    return bytes([(scale << 6) | ((index & 7) << 3) | (base & 7)])


def _mov_immediate(register: int, value: int) -> bytes:
    if not I64_MIN <= value <= I64_MAX:
        raise UnsupportedError("integer_out_of_range", str(value))
    if -(1 << 31) <= value < (1 << 31):
        return (_rex(base=register) + b"\xc7" + _modrm(3, 0, register)
                + struct.pack("<i", value))
    return (_rex(base=register) + bytes([0xB8 + (register & 7)])
            + struct.pack("<Q", value & ((1 << 64) - 1)))


def _mov_register(destination: int, source: int) -> bytes:
    return _rex(register=source, base=destination) + b"\x89" + _modrm(3, source, destination)


def _stack_load(destination: int, offset: int) -> bytes:
    return (_rex(register=destination, base=RSP) + b"\x8b" + _modrm(2, destination, 4)
            + _sib(0, 4, RSP) + struct.pack("<i", offset))


def _stack_store(offset: int, source: int) -> bytes:
    return (_rex(register=source, base=RSP) + b"\x89" + _modrm(2, source, 4)
            + _sib(0, 4, RSP) + struct.pack("<i", offset))


def _binary(opcode: bytes, destination: int, source: int) -> bytes:
    return _rex(register=source, base=destination) + opcode + _modrm(3, source, destination)


def _imul(destination: int, source: int) -> bytes:
    return _rex(register=destination, base=source) + b"\x0f\xaf" + _modrm(3, destination, source)


def _compare(left: int, right: int) -> bytes:
    return _rex(register=right, base=left) + b"\x39" + _modrm(3, right, left)


def _stack_adjust(subtract: bool, amount: int) -> bytes:
    return b"\x48\x81" + (b"\xec" if subtract else b"\xc4") + struct.pack("<I", amount)


def _lea_stack(destination: int, offset: int) -> bytes:
    return (_rex(register=destination, base=RSP) + b"\x8d" + _modrm(2, destination, 4)
            + _sib(0, 4, RSP) + struct.pack("<i", offset))


def _xor_register(register: int) -> bytes:
    return _rex(register=register, base=register) + b"\x31" + _modrm(3, register, register)


@dataclass(frozen=True)
class Frame:
    function: FunctionDef
    expression: Expr
    offsets: Mapping[int, int]
    output_offset: int
    size: int
    entry: bool


class Lowerer:
    def __init__(self, artifact: CheckedArtifact, functions: Mapping[str, FunctionDef],
                 *, target: str = "linux-x86_64"):
        if target not in ("linux-x86_64", "netbsd-x86_64"):
            raise UnsupportedError("unsupported_os_target", target)
        self.target = target
        self.artifact = artifact
        self.functions = functions
        self.assembler = Assembler()
        self.pending: list[str] = []
        self.compiled: set[str] = set()
        self.rows: list[PlanRow] = []
        self.case_number = 0
        self.write_count = 0
        self.has_explicit_exit = False
        self.needs_write_failure = False
        self.needs_argument_failure = False
        self.argument_literals: dict[bytes, str] = {}

    @staticmethod
    def require_atoms(arguments: Sequence[Expr], where: str) -> None:
        if any(not isinstance(argument, (Var, Literal)) for argument in arguments):
            raise UnsupportedError("non_atomic_operand", where)

    def frame(self, function: FunctionDef, *, entry: bool) -> Frame:
        expression = (function.expression if function.expression is not None
                      else parse_expression(function.body_text))
        variables = sorted(set(function.arguments) | _let_variables(expression))
        offsets = {variable: index * 8 for index, variable in enumerate(variables)}
        output_offset = len(variables) * 8
        needed = output_offset + 8
        if entry:
            size = (needed + 15) & ~15
        else:
            size = (((max(needed, 8) - 8) + 15) & ~15) + 8
        return Frame(function, expression, offsets, output_offset, size, entry)

    def load(self, frame: Frame, expression: Expr, register: int = RAX) -> None:
        if isinstance(expression, Var):
            try:
                offset = frame.offsets[expression.number]
            except KeyError as error:
                raise ArtifactError("unknown_temporary", f"{frame.function.name}.v{expression.number}") from error
            self.assembler.emit(_stack_load(register, offset),
                                f"mov {_register_name(register)}, [rsp + {offset}] ; v{expression.number}")
            return
        if isinstance(expression, Literal):
            self.assembler.emit(_mov_immediate(register, expression.value),
                                f"mov {_register_name(register)}, {expression.value}")
            return
        self.emit_expression(frame, expression)
        if register != RAX:
            self.assembler.emit(_mov_register(register, RAX),
                                f"mov {_register_name(register)}, rax")

    def emit_expression(self, frame: Frame, expression: Expr) -> None:
        function = frame.function.name
        if isinstance(expression, ArgumentCount):
            self.assembler.emit(b"\x49\x8b\x04\x24", "mov rax, [r12] ; argc")
            return
        if isinstance(expression, ArgumentAt):
            self.load(frame, expression.index)
            self.assembler.emit(b"\x49\x3b\x04\x24", "cmp rax, [r12] ; unsigned index against argc")
            self.assembler.rel32(b"\x0f\x83", "process:invalid_argument", "jae process:invalid_argument")
            self.needs_argument_failure = True
            self.assembler.emit(b"\x49\x8b\x44\xc4\x08", "mov rax, [r12 + rax*8 + 8] ; argv[index]")
            return
        if isinstance(expression, ArgumentEquals):
            self.load(frame, expression.address)
            number = self.case_number
            self.case_number += 1
            unequal, done = f"string:{number}:different", f"string:{number}:done"
            literal_label = self.argument_literals.setdefault(
                expression.literal, f"argument:literal:{len(self.argument_literals)}")
            loop, equal = f"string:{number}:compare", f"string:{number}:equal"
            self.assembler.rel32(b"\x4c\x8d\x1d", literal_label, f"lea r11, [rip + {literal_label}]")
            self.assembler.label(loop)
            self.assembler.emit(b"\x8a\x10", "mov dl, [rax]")
            self.assembler.emit(b"\x41\x3a\x13", "cmp dl, [r11]")
            self.assembler.rel32(b"\x0f\x85", unequal, f"jne {unequal}")
            self.assembler.emit(b"\x84\xd2", "test dl, dl ; both strings terminated")
            self.assembler.rel32(b"\x0f\x84", equal, f"je {equal}")
            self.assembler.emit(b"\x48\xff\xc0", "inc rax")
            self.assembler.emit(b"\x49\xff\xc3", "inc r11")
            self.assembler.rel32(b"\xe9", loop, f"jmp {loop}")
            self.assembler.label(equal)
            self.assembler.emit(_mov_immediate(RAX, 1), "mov rax, 1 ; equal")
            self.assembler.rel32(b"\xe9", done, f"jmp {done}")
            self.assembler.label(unequal)
            self.assembler.emit(_xor_register(RAX), "xor rax, rax ; different")
            self.assembler.label(done)
            return
        if isinstance(expression, (Var, Literal)):
            self.load(frame, expression)
            return
        if isinstance(expression, Let):
            self.emit_expression(frame, expression.value)
            offset = frame.offsets[expression.variable]
            self.assembler.emit(_stack_store(offset, RAX),
                                f"mov [rsp + {offset}], rax ; actual spill for v{expression.variable}")
            realization = "eliminate" if isinstance(expression.value, Operation) and expression.value.name.startswith("cast-") else "spill"
            detail = ("representation-preserving cast; same rax value" if realization == "eliminate"
                      else f"actual deterministic stack slot {offset}")
            self.rows.append(PlanRow(function, f"v{expression.variable}", realization, detail))
            self.emit_expression(frame, expression.body)
            return
        if isinstance(expression, Operation):
            self.emit_operation(frame, expression)
            return
        if isinstance(expression, Call):
            self.emit_call(frame, expression)
            return
        if isinstance(expression, ConstCase):
            self.emit_case(frame, expression)
            return
        raise AssertionError(type(expression))

    def emit_operation(self, frame: Frame, operation: Operation) -> None:
        name = operation.name
        self.require_atoms(operation.arguments, name)
        if name in {"cast-Integer-Int", "cast-Int-Char", "cast-Integer-Char"}:
            if len(operation.arguments) != 1:
                raise ArtifactError("operation_arity", name)
            self.load(frame, operation.arguments[0])
            self.rows.append(PlanRow(frame.function.name, name, "eliminate",
                                     "no representation change in the supported i64/byte range"))
            return
        arithmetic = {"+Int": b"\x01", "+Integer": b"\x01",
                      "-Int": b"\x29", "-Integer": b"\x29"}
        if name in arithmetic:
            if len(operation.arguments) != 2:
                raise ArtifactError("operation_arity", name)
            self.load(frame, operation.arguments[0], RAX)
            self.load(frame, operation.arguments[1], R11)
            self.assembler.emit(_binary(arithmetic[name], RAX, R11), f"{name} rax, r11")
            self.rows.append(PlanRow(frame.function.name, name, "reuse",
                                     "rax holds the left operand and result"))
            return
        if name in {"*Int", "*Integer"}:
            if len(operation.arguments) != 2:
                raise ArtifactError("operation_arity", name)
            self.load(frame, operation.arguments[0], RAX)
            self.load(frame, operation.arguments[1], R11)
            self.assembler.emit(_imul(RAX, R11), "imul rax, r11")
            self.rows.append(PlanRow(frame.function.name, name, "reuse",
                                     "rax holds the left operand and product"))
            return
        conditions = {"<Int": b"\x0f\x9c\xc0", "<Integer": b"\x0f\x9c\xc0",
                      "<=Int": b"\x0f\x9e\xc0", "<=Integer": b"\x0f\x9e\xc0",
                      "==Int": b"\x0f\x94\xc0", "==Integer": b"\x0f\x94\xc0"}
        if name in conditions:
            if len(operation.arguments) != 2:
                raise ArtifactError("operation_arity", name)
            self.load(frame, operation.arguments[0], RAX)
            self.load(frame, operation.arguments[1], R11)
            self.assembler.emit(_compare(RAX, R11), "cmp rax, r11")
            self.assembler.emit(conditions[name], f"setcc al ; {name}")
            self.assembler.emit(b"\x48\x0f\xb6\xc0", "movzx rax, al")
            self.rows.append(PlanRow(frame.function.name, name, "register", "FLAGS to rax boolean"))
            return
        raise UnsupportedError("unsupported_operation", name)

    def emit_call(self, frame: Frame, call: Call) -> None:
        self.require_atoms(call.arguments, call.name)
        if call.name == "System.prim__exit":
            if len(call.arguments) != 2:
                raise ArtifactError("exit_arity", str(len(call.arguments)))
            self.load(frame, call.arguments[0], RDI)
            exit_number = 1 if self.target == "netbsd-x86_64" else 60
            self.assembler.emit(_mov_immediate(RAX, exit_number), f"mov rax, {exit_number} ; SYS_exit")
            self.assembler.emit(b"\x0f\x05", "syscall ; explicit process exit")
            self.assembler.emit(b"\x0f\x0b", "ud2 ; exit must not return")
            self.rows.append(PlanRow(frame.function.name, "exit", self.target + "_syscall",
                                     "checked one-byte process status"))
            self.has_explicit_exit = True
            return
        if call.name == "Prelude.IO.prim__putChar":
            if len(call.arguments) != 2:
                raise ArtifactError("putchar_arity", str(len(call.arguments)))
            self.load(frame, call.arguments[0], RAX)
            self.assembler.emit(_stack_store(frame.output_offset, RAX),
                                f"mov [rsp + {frame.output_offset}], rax ; actual output byte")
            write_number = 4 if self.target == "netbsd-x86_64" else 1
            self.assembler.emit(_mov_immediate(RAX, write_number),
                                f"mov rax, {write_number} ; SYS_write")
            self.assembler.emit(_mov_immediate(RDI, 1), "mov rdi, 1 ; stdout")
            self.assembler.emit(_lea_stack(RSI, frame.output_offset),
                                f"lea rsi, [rsp + {frame.output_offset}]")
            self.assembler.emit(_mov_immediate(RDX, 1), "mov rdx, 1")
            self.assembler.emit(b"\x0f\x05", "syscall ; write")
            if self.target == "netbsd-x86_64":
                self.assembler.rel32(b"\x0f\x82", "process:write_failure",
                                     "jc process:write_failure ; NetBSD syscall error")
            self.assembler.emit(_mov_immediate(R11, 1), "mov r11, 1 ; required write count")
            self.assembler.emit(_compare(RAX, R11), "cmp rax, r11 ; write returned one byte")
            self.assembler.rel32(b"\x0f\x85", "process:write_failure",
                                 "jne process:write_failure")
            self.assembler.emit(_xor_register(RAX), "xor rax, rax ; IO unit result")
            self.rows.append(PlanRow(frame.function.name, "putChar", self.target + "_syscall",
                                     "direct write(1, byte, 1); world token eliminated"))
            self.write_count += 1
            self.needs_write_failure = True
            return
        if call.name not in self.functions:
            raise UnsupportedError("unsupported_call", call.name)
        if len(call.arguments) > len(ARGUMENT_REGISTERS):
            raise UnsupportedError("too_many_call_arguments", f"{call.name}: {len(call.arguments)}")
        for argument, register in zip(call.arguments, ARGUMENT_REGISTERS):
            self.load(frame, argument, register)
        label = f"function:{call.name}"
        self.assembler.rel32(b"\xe8", label, f"call {call.name}")
        self.rows.append(PlanRow(frame.function.name, call.name, "direct_call",
                                 "internal convention; result in rax"))
        if call.name not in self.compiled and call.name not in self.pending:
            self.pending.append(call.name)

    def emit_case(self, frame: Frame, case: ConstCase) -> None:
        number = self.case_number
        self.case_number += 1
        join = f"case:{number}:join"
        default_label = f"case:{number}:default"
        self.require_atoms((case.scrutinee,), "case scrutinee")
        self.load(frame, case.scrutinee, RAX)
        for index, (constant, _) in enumerate(case.alternatives):
            self.assembler.emit(_mov_immediate(R11, constant), f"mov r11, {constant}")
            self.assembler.emit(_compare(RAX, R11), "cmp rax, r11")
            self.assembler.rel32(b"\x0f\x84", f"case:{number}:alt:{index}",
                                 f"je case:{number}:alt:{index}")
        self.assembler.rel32(b"\xe9", default_label, f"jmp {default_label}")
        for index, (_, alternative) in enumerate(case.alternatives):
            self.assembler.label(f"case:{number}:alt:{index}")
            self.emit_expression(frame, alternative)
            self.assembler.rel32(b"\xe9", join, f"jmp {join}")
        self.assembler.label(default_label)
        if case.default is None:
            self.assembler.emit(b"\x0f\x0b", "ud2 ; compiler-marked unreachable case default")
        else:
            self.emit_expression(frame, case.default)
        self.assembler.label(join)
        self.rows.append(PlanRow(frame.function.name, f"case:{number}", "conditional_branch",
                                 "runtime constant alternatives with rel32 fixups"))

    def emit_function(self, name: str, *, entry: bool) -> None:
        if name in self.compiled:
            return
        function = self.functions[name]
        frame = self.frame(function, entry=entry)
        self.compiled.add(name)
        self.assembler.label("_start" if entry else f"function:{name}")
        if entry and any(row.realization == "process_argument" for row in function.specialization_rows):
            # The kernel's original stack owns argc and argv for the lifetime of the process.
            # r12 is reserved here and is preserved across our helpers and syscalls.
            self.assembler.emit(_mov_register(12, RSP), "mov r12, rsp ; save initial process stack")
        self.assembler.emit(_stack_adjust(True, frame.size),
                            f"sub rsp, {frame.size} ; aligned frame for {name}")
        if len(function.arguments) > len(ARGUMENT_REGISTERS) and not entry:
            raise UnsupportedError("too_many_function_arguments", f"{name}: {len(function.arguments)}")
        for index, argument in enumerate(function.arguments):
            offset = frame.offsets[argument]
            if entry:
                self.assembler.emit(_mov_immediate(RAX, 0), "mov rax, 0 ; erased world token")
                source = RAX
            else:
                source = ARGUMENT_REGISTERS[index]
            self.assembler.emit(_stack_store(offset, source),
                                f"mov [rsp + {offset}], {_register_name(source)} ; actual argument home v{argument}")
        self.emit_expression(frame, frame.expression)
        if entry:
            self.assembler.emit(_stack_adjust(False, frame.size), f"add rsp, {frame.size}")
            self.assembler.emit(_mov_immediate(RDI, 0), "mov rdi, 0 ; status")
            exit_number = 1 if self.target == "netbsd-x86_64" else 60
            self.assembler.emit(_mov_immediate(RAX, exit_number),
                                f"mov rax, {exit_number} ; SYS_exit")
            self.assembler.emit(b"\x0f\x05", "syscall ; exit")
        else:
            self.assembler.emit(_stack_adjust(False, frame.size), f"add rsp, {frame.size}")
            self.assembler.emit(b"\xc3", "ret")

    def compile(self, entry: str) -> CompiledImage:
        self.rows.extend(self.functions[entry].specialization_rows)
        self.emit_function(entry, entry=True)
        while self.pending:
            self.emit_function(self.pending.pop(0), entry=False)
        if self.write_count == 0 and not self.has_explicit_exit:
            raise UnsupportedError("no_observable_output", "expected checked putChar or exit")
        if self.needs_argument_failure:
            self.assembler.label("process:invalid_argument")
            self.assembler.emit(_mov_immediate(RDI, 2), "mov rdi, 2 ; argument index out of bounds")
            exit_number = 1 if self.target == "netbsd-x86_64" else 60
            self.assembler.emit(_mov_immediate(RAX, exit_number), f"mov rax, {exit_number} ; SYS_exit")
            self.assembler.emit(b"\x0f\x05", "syscall ; exit after invalid argument index")
        if self.needs_write_failure:
            self.assembler.label("process:write_failure")
            self.assembler.emit(_mov_immediate(RDI, 1), "mov rdi, 1 ; write failure status")
            exit_number = 1 if self.target == "netbsd-x86_64" else 60
            self.assembler.emit(_mov_immediate(RAX, exit_number),
                                f"mov rax, {exit_number} ; SYS_exit")
            self.assembler.emit(b"\x0f\x05", "syscall ; exit after write failure")
        for literal, label in self.argument_literals.items():
            self.assembler.label(label)
            self.assembler.emit(literal + b"\0", f"UTF-8 string literal, {len(literal)} bytes and NUL")
        machine, instruction_listing = self.assembler.finish()
        selected = tuple(self.functions[name] for name in sorted(self.compiled))
        plan = ScalarPlan(self.artifact, entry, selected, tuple(self.rows))
        listing = instruction_listing + render_backend_plan(plan)
        return CompiledImage(write_elf(machine, target=self.target), listing, plan)


def make_scalar_plan(artifact: CheckedArtifact) -> tuple[dict[str, FunctionDef], str]:
    functions = parse_functions(artifact)
    entry = _main_name(functions)
    if not functions[entry].arguments:
        # A zero-argument main returns an IO action. The generated process
        # entry supplies the world and applies that action through ordinary ANF.
        wrapper = "{__mainExpression:0}"
        if wrapper not in functions or functions[wrapper].arguments:
            raise UnsupportedError("entry_arity", f"{entry}: missing zero-argument process entry")
        entry = wrapper
    elif len(functions[entry].arguments) != 1:
        raise UnsupportedError("entry_arity", f"{entry}: expected erased world argument")
    constructors: dict[str, int] = {}
    for name, definition in artifact.definitions:
        match = re.fullmatch(r"Constructor tag (?:Just [0-9]+|Nothing) arity ([0-9]+) newtype by Nothing", definition)
        if match:
            constructors[name] = int(match[1])
    primitives = {name: definition for name, definition in artifact.definitions
                  if definition in (ARGUMENT_COUNT_FFI, ARGUMENT_AT_FFI)}
    declarations = dict(artifact.definitions)
    output = declarations.get("Prelude.IO.prim__putChar")
    process_exit = declarations.get("System.prim__exit")
    first = KnownClosureSpecializer(
        functions, entry, constructors, primitives, put_char_declaration=output, exit_declaration=process_exit,
    )
    try:
        specialized = first.run()
    except UnsupportedError as exc:
        if exc.code != "recursive_call" or set(primitives.values()) != {ARGUMENT_COUNT_FFI, ARGUMENT_AT_FFI}:
            raise
        retry = ArgumentListSpecializer(
            functions, entry, constructors, primitives, put_char_declaration=output, exit_declaration=process_exit,
        )
        retry.budget = first.budget
        retry.parsed = first.parsed
        specialized = retry.run()
    if specialized is not None:
        expression, rows = specialized
        original = functions[entry]
        functions[entry] = FunctionDef(original.name, original.arguments, original.body_text,
                                       expression, rows)
    ExactRangeProof(functions).check(entry)
    return functions, entry


def compile_checked_artifact(artifact: CheckedArtifact, *,
                             target: str = "linux-x86_64") -> CompiledImage:
    functions, entry = make_scalar_plan(artifact)
    return Lowerer(artifact, functions, target=target).compile(entry)


def render_backend_plan(plan: ScalarPlan) -> str:
    lines = ["", "# backend plan", f"entry {plan.entry}",
             "plan scalar_i64 ; compiler one-step names do not imply memory stores"]
    lines.extend(f"plan {row.function} {row.item} {row.realization} ; {row.detail}" for row in plan.rows)
    lines.extend(("fallback RefC ABSENT", "fallback Chez_target ABSENT",
                  "fallback c_compiler ABSENT", "fallback assembler ABSENT",
                  "fallback linker ABSENT", "fallback libc ABSENT"))
    return "\n".join(lines) + "\n"


def compile_artifact(artifact_path: Path, output_path: Path,
                     listing_path: Path | None = None,
                     source_path: Path | None = None,
                     *, target: str = "linux-x86_64") -> CompiledImage:
    artifact = parse_checked_artifact(artifact_path)
    if source_path is not None:
        actual = hashlib.sha256(source_path.read_bytes()).hexdigest()
        if actual != artifact.source_sha256:
            raise ArtifactError("source_digest_mismatch", f"{artifact.source_sha256} vs {actual}")
    compiled = compile_checked_artifact(artifact, target=target)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(compiled.elf)
    output_path.chmod(0o755)
    if listing_path is not None:
        listing_path.parent.mkdir(parents=True, exist_ok=True)
        listing_path.write_text(compiled.listing)
    return compiled


class NativeRun(subprocess.CompletedProcess[bytes]):
    def __init__(self, result: subprocess.CompletedProcess[bytes], elf_sha256: str):
        super().__init__(result.args, result.returncode, result.stdout, result.stderr)
        self.elf_sha256 = elf_sha256


def run_native(output_path: Path, *, expected_elf: bytes | None = None) -> NativeRun:
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise UnsupportedError("native_host_required", f"{platform.system()} {platform.machine()}")
    # A bare output name must never trigger a PATH search. Keep argv[0]
    # distinct from the absolute path used to select the emitted image.
    executable = output_path.absolute()
    image = executable.read_bytes()
    if expected_elf is not None and image != expected_elf:
        raise ArtifactError("execution_image_mismatch", str(executable))
    result = subprocess.run([output_path], executable=executable,
                            check=False, capture_output=True)
    return NativeRun(result, hashlib.sha256(image).hexdigest())


def backend_head(repository_root: Path | None = None) -> str:
    root = repository_root or Path(__file__).resolve().parents[1]
    run = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], check=True,
                         capture_output=True, text=True)
    value = run.stdout.strip()
    if not GIT_HEAD.fullmatch(value):
        raise ArtifactError("malformed_backend_head", value)
    return value


def render_execution_receipt(compiled: CompiledImage, run: NativeRun,
                             backend_revision: str,
                             expected_stdout: bytes | None = None) -> str:
    if not isinstance(run, NativeRun) or run.elf_sha256 != hashlib.sha256(compiled.elf).hexdigest():
        raise ArtifactError("execution_image_mismatch", "run does not identify the compiled ELF")
    artifact = compiled.plan.artifact
    if expected_stdout is None:
        semantic_status = "NOT_VERIFIED"
        semantic_detail = "expected stdout not supplied"
    elif run.returncode != 0:
        semantic_status = "NOT_VERIFIED"
        semantic_detail = f"native exit={run.returncode}"
    elif run.stdout == expected_stdout and run.stderr == b"":
        semantic_status = "PASS"
        semantic_detail = run.stdout.hex()
    else:
        semantic_status = "FAIL"
        semantic_detail = f"expected={expected_stdout.hex()},actual={run.stdout.hex()},stderr={run.stderr.hex()}"
    stages = (
        ("source_checked", "PASS", "compiler artifact records ordinary parse/elaboration/core check"),
        ("one_step_form", "PASS", artifact.representation),
        ("backend_lowering", "PASS", "supported scalar subset"),
        ("x86_encoding", "PASS", "direct in-process encoding"),
        ("elf_generated", "PASS", "direct in-process ELF64"),
        ("native_execution", "PASS" if run.returncode == 0 else "FAIL", f"exit={run.returncode}"),
        ("semantic_result", semantic_status, semantic_detail),
    )
    lines = [RECEIPT_HEADER,
             f"source_sha256\t{artifact.source_sha256}",
             f"compiler_head\tisomorphisms/Idric\t{artifact.compiler_head}",
             f"backend_head\t{BACKEND_REPOSITORY}\t{backend_revision}",
             f"artifact_sha256\t{artifact.sha256}",
             f"elf_sha256\t{run.elf_sha256}",
             "target\tx86_64-linux-user",
             f"stdout_hex\t{run.stdout.hex()}",
             f"expected_stdout_hex\t{expected_stdout.hex() if expected_stdout is not None else 'NOT_VERIFIED'}",
             f"stderr_hex\t{run.stderr.hex()}",
             f"exit_status\t{run.returncode}"]
    lines.extend(f"stage\t{name}\t{status}\t{detail}" for name, status, detail in stages)
    lines.extend(f"plan\t{row.function}\t{row.item}\t{row.realization}\t{row.detail}"
                 for row in compiled.plan.rows)
    lines.extend(("fallback\tRefC\tABSENT", "fallback\tChez_target\tABSENT",
                  "fallback\tc_compiler\tABSENT", "fallback\tassembler\tABSENT",
                  "fallback\tlinker\tABSENT", "fallback\tlibc\tABSENT"))
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("artifact", type=Path)
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--target", choices=("linux-x86_64", "netbsd-x86_64"),
                        default="linux-x86_64")
    parser.add_argument("--listing", type=Path)
    parser.add_argument("--run-receipt", type=Path)
    parser.add_argument("--expect-stdout-hex")
    arguments = parser.parse_args()
    if arguments.run_receipt is not None and arguments.target != "linux-x86_64":
        parser.error("native execution receipts are Linux-only; NetBSD needs a NetBSD runner")
    compiled = compile_artifact(arguments.artifact, arguments.output, arguments.listing,
                                arguments.source, target=arguments.target)
    if arguments.run_receipt is not None:
        try:
            expected_stdout = (None if arguments.expect_stdout_hex is None
                               else bytes.fromhex(arguments.expect_stdout_hex))
        except ValueError as error:
            parser.error(f"invalid --expect-stdout-hex: {error}")
        run = run_native(arguments.output, expected_elf=compiled.elf)
        receipt = render_execution_receipt(compiled, run, backend_head(), expected_stdout)
        arguments.run_receipt.parent.mkdir(parents=True, exist_ok=True)
        arguments.run_receipt.write_text(receipt)
        if run.returncode != 0:
            raise SystemExit(run.returncode)
        if expected_stdout is not None and (run.stdout != expected_stdout or run.stderr != b""):
            raise SystemExit(1)


if __name__ == "__main__":
    main()
