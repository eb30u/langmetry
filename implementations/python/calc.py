#!/usr/bin/env python3
"""Polycalc engineering calculator — stdlib-only Python 3 implementation."""
from __future__ import annotations

import math
import sys

CONSTANTS = {
    "pi": math.pi,
    "e": math.e,
    "tau": math.tau,
    "phi": (1.0 + math.sqrt(5.0)) / 2.0,
}

FUNCTIONS = {
    "sqrt", "cbrt", "abs", "ln", "log", "log2", "exp",
    "sin", "cos", "tan", "asin", "acos", "atan",
    "sinh", "cosh", "tanh", "asinh", "acosh", "atanh",
    "floor", "ceil", "round",
}


class CalcError(Exception):
    def __init__(self, kind: str):
        super().__init__(kind)
        self.kind = kind


def fail(kind: str):
    raise CalcError(kind)


def finite(x: float) -> float:
    if not math.isfinite(x):
        fail("overflow")
    return x


# ---------------------------------------------------------------------------
# Tokenizer
# ---------------------------------------------------------------------------

class Token:
    __slots__ = ("kind", "value")

    def __init__(self, kind: str, value: str):
        self.kind = kind
        self.value = value

    def __repr__(self):  # pragma: no cover - debug helper
        return f"Token({self.kind!r}, {self.value!r})"


def is_digit(ch: str) -> bool:
    return "0" <= ch <= "9"


def tokenize(src: str) -> list[Token]:
    tokens: list[Token] = []
    i = 0
    n = len(src)
    while i < n:
        ch = src[i]
        if ch in " \t\r\n\f\v":
            i += 1
            continue
        if is_digit(ch) or (ch == "." and i + 1 < n and is_digit(src[i + 1])):
            start = i
            while i < n and is_digit(src[i]):
                i += 1
            if i < n and src[i] == ".":
                i += 1
                while i < n and is_digit(src[i]):
                    i += 1
            # Exponent only if e/E followed by optional sign and at least one digit
            if i < n and src[i] in "eE":
                j = i + 1
                if j < n and src[j] in "+-":
                    j += 1
                if j < n and is_digit(src[j]):
                    i = j + 1
                    while i < n and is_digit(src[i]):
                        i += 1
            tokens.append(Token("NUMBER", src[start:i]))
            continue
        if ch.isalpha() or ch == "_":
            start = i
            while i < n and (src[i].isalnum() or src[i] == "_"):
                i += 1
            tokens.append(Token("IDENT", src[start:i]))
            continue
        if ch in "+-*/^":
            tokens.append(Token("OP", ch))
            i += 1
            continue
        if ch == "(":
            tokens.append(Token("LPAREN", ch))
            i += 1
            continue
        if ch == ")":
            tokens.append(Token("RPAREN", ch))
            i += 1
            continue
        if ch == "!":
            tokens.append(Token("BANG", ch))
            i += 1
            continue
        if ch == "%":
            tokens.append(Token("PERCENT", ch))
            i += 1
            continue
        fail("syntax")
    tokens.append(Token("EOF", ""))
    return tokens


# ---------------------------------------------------------------------------
# Parser / evaluator
# ---------------------------------------------------------------------------

def factorial(x: float) -> float:
    if not math.isfinite(x):
        fail("overflow")
    if x < 0 or x != math.floor(x):
        fail("domain")
    if x > 170:
        fail("overflow")
    return finite(float(math.factorial(int(x))))


def power(base: float, exponent: float) -> float:
    if base == 0.0 and exponent < 0:
        fail("domain")
    if base < 0 and not float(exponent).is_integer():
        fail("domain")
    try:
        result = math.pow(base, exponent)
    except ValueError:
        fail("domain")
    except ZeroDivisionError:
        fail("division by zero")
    except OverflowError:
        fail("overflow")
    if isinstance(result, complex):
        fail("domain")
    return finite(result)


def cbrt(x: float) -> float:
    if hasattr(math, "cbrt"):
        return math.cbrt(x)
    if x < 0:
        return -((-x) ** (1.0 / 3.0))
    return x ** (1.0 / 3.0)


class Parser:
    def __init__(self, tokens: list[Token], ans: float, deg: bool):
        self.tokens = tokens
        self.pos = 0
        self.ans = ans
        self.deg = deg

    def peek(self) -> Token:
        return self.tokens[self.pos]

    def advance(self) -> Token:
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def parse(self) -> float:
        if self.peek().kind == "EOF":
            fail("syntax")
        value = self.parse_add()
        if self.peek().kind != "EOF":
            fail("syntax")
        return finite(value)

    def parse_add(self) -> float:
        value = self.parse_mul()
        while self.peek().kind == "OP" and self.peek().value in "+-":
            op = self.advance().value
            rhs = self.parse_mul()
            if op == "+":
                value = finite(value + rhs)
            else:
                value = finite(value - rhs)
        return value

    def parse_mul(self) -> float:
        value = self.parse_unary()
        while True:
            tok = self.peek()
            if tok.kind == "OP" and tok.value in "*/":
                op = self.advance().value
                rhs = self.parse_unary()
                if op == "*":
                    value = finite(value * rhs)
                else:
                    if rhs == 0.0:
                        fail("division by zero")
                    value = finite(value / rhs)
            elif tok.kind == "IDENT" and tok.value == "mod":
                self.advance()
                rhs = self.parse_unary()
                if rhs == 0.0:
                    fail("division by zero")
                try:
                    value = finite(math.fmod(value, rhs))
                except ValueError:
                    fail("domain")
            elif tok.kind == "LPAREN" or (tok.kind == "IDENT" and tok.value != "mod"):
                # Implicit multiplication
                rhs = self.parse_unary()
                value = finite(value * rhs)
            else:
                break
        return value

    def parse_unary(self) -> float:
        tok = self.peek()
        if tok.kind == "OP" and tok.value in "+-":
            self.advance()
            value = self.parse_unary()
            return finite(-value) if tok.value == "-" else value
        return self.parse_power()

    def parse_power(self) -> float:
        base = self.parse_postfix()
        tok = self.peek()
        if tok.kind == "OP" and tok.value == "^":
            self.advance()
            exponent = self.parse_unary()
            return power(base, exponent)
        return base

    def parse_postfix(self) -> float:
        value = self.parse_primary()
        while True:
            tok = self.peek()
            if tok.kind == "BANG":
                self.advance()
                value = factorial(value)
            elif tok.kind == "PERCENT":
                self.advance()
                value = finite(value / 100.0)
            else:
                break
        return value

    def parse_primary(self) -> float:
        tok = self.peek()
        if tok.kind == "NUMBER":
            self.advance()
            try:
                return finite(float(tok.value))
            except ValueError:
                fail("syntax")
        if tok.kind == "LPAREN":
            self.advance()
            value = self.parse_add()
            if self.peek().kind != "RPAREN":
                fail("syntax")
            self.advance()
            return value
        if tok.kind == "IDENT":
            name = tok.value
            if name == "ans":
                self.advance()
                return finite(self.ans)
            if name in CONSTANTS:
                self.advance()
                return CONSTANTS[name]
            if name in FUNCTIONS:
                self.advance()
                if self.peek().kind != "LPAREN":
                    fail("syntax")
                self.advance()
                arg = self.parse_add()
                if self.peek().kind != "RPAREN":
                    fail("syntax")
                self.advance()
                return self.call(name, arg)
            fail("syntax")
        fail("syntax")

    def call(self, name: str, x: float) -> float:
        deg = self.deg
        try:
            if name == "sqrt":
                if x < 0:
                    fail("domain")
                return finite(math.sqrt(x))
            if name == "cbrt":
                return finite(cbrt(x))
            if name == "abs":
                return finite(abs(x))
            if name == "ln":
                if x <= 0:
                    fail("domain")
                return finite(math.log(x))
            if name == "log":
                if x <= 0:
                    fail("domain")
                return finite(math.log10(x))
            if name == "log2":
                if x <= 0:
                    fail("domain")
                return finite(math.log2(x))
            if name == "exp":
                return finite(math.exp(x))
            if name in ("sin", "cos", "tan"):
                rad = math.radians(x) if deg else x
                fn = getattr(math, name)
                return finite(fn(rad))
            if name in ("asin", "acos", "atan"):
                if name in ("asin", "acos") and (x < -1 or x > 1):
                    fail("domain")
                fn = getattr(math, name)
                result = fn(x)
                if deg:
                    result = math.degrees(result)
                return finite(result)
            if name == "sinh":
                return finite(math.sinh(x))
            if name == "cosh":
                return finite(math.cosh(x))
            if name == "tanh":
                return finite(math.tanh(x))
            if name == "asinh":
                return finite(math.asinh(x))
            if name == "acosh":
                if x < 1:
                    fail("domain")
                return finite(math.acosh(x))
            if name == "atanh":
                if x <= -1 or x >= 1:
                    fail("domain")
                return finite(math.atanh(x))
            if name == "floor":
                return finite(float(math.floor(x)))
            if name == "ceil":
                return finite(float(math.ceil(x)))
            if name == "round":
                if x >= 0:
                    return finite(float(math.floor(x + 0.5)))
                return finite(float(math.ceil(x - 0.5)))
        except OverflowError:
            fail("overflow")
        except ValueError:
            fail("domain")
        except ZeroDivisionError:
            fail("division by zero")
        fail("syntax")


def evaluate(expr: str, ans: float = 0.0, deg: bool = False) -> float:
    tokens = tokenize(expr)
    parser = Parser(tokens, ans, deg)
    return parser.parse()


def format_number(value: float) -> str:
    if value == 0:
        return "0"
    if value.is_integer() and abs(value) < 1e16:
        return str(int(value))
    return repr(value)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def run_stdin(deg: bool, ans: float) -> int:
    for raw in sys.stdin:
        line = raw.strip()
        if line == "":
            break
        if line.startswith("#"):
            parts = line.split()
            directive = parts[0].lower()
            if directive == "#deg":
                deg = True
            elif directive == "#rad":
                deg = False
            elif directive == "#ans" and len(parts) >= 2:
                try:
                    ans = float(parts[1])
                except ValueError:
                    pass
            continue
        try:
            result = evaluate(line, ans, deg)
            sys.stdout.write(format_number(result) + "\n")
            ans = result
        except CalcError as exc:
            sys.stdout.write(f"Error: {exc.kind}\n")
        sys.stdout.flush()
    return 0


def main(argv: list[str]) -> int:
    deg = False
    ans = 0.0
    positional: list[str] = []
    i = 0
    try:
        while i < len(argv):
            arg = argv[i]
            if arg == "--deg":
                deg = True
            elif arg == "--rad":
                deg = False
            elif arg == "--ans":
                if i + 1 >= len(argv):
                    fail("syntax")
                i += 1
                try:
                    ans = float(argv[i])
                except ValueError:
                    fail("syntax")
            elif arg in ("--help", "-h"):
                print("Usage: calc.py [--deg] [--ans N] <expr>")
                return 0
            else:
                positional.append(arg)
            i += 1
    except CalcError as exc:
        sys.stderr.write(f"Error: {exc.kind}\n")
        return 1

    if not positional:
        return run_stdin(deg, ans)

    expr = " ".join(positional)
    try:
        result = evaluate(expr, ans, deg)
    except CalcError as exc:
        sys.stderr.write(f"Error: {exc.kind}\n")
        return 1
    sys.stdout.write(format_number(result) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
