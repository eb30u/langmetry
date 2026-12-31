"""Independent high-precision reference evaluator for Polycalc.

Uses Python's stdlib ``decimal`` module at 90 significant digits.  No existing
calculator implementation is imported or executed; floats are only used for
the final conversion in :func:`evaluate` (and for the ``ans`` input).
"""
from __future__ import annotations

from decimal import (
    Decimal,
    DecimalException,
    DivisionByZero,
    InvalidOperation,
    Overflow,
    ROUND_CEILING,
    ROUND_DOWN,
    ROUND_FLOOR,
    ROUND_HALF_EVEN,
    ROUND_HALF_UP,
    localcontext,
)
import math

PREC = 90
_EPS = Decimal("1e-96")

_PI_STR = (
    "3.14159265358979323846264338327950288419716939937510"
    "58209749445923078164062862089986280348253421170679"
    "82148086513282306647093844609550582231725359408128"
    "48111745028410270193852110555964462294895493038196"
)
_E_STR = (
    "2.71828182845904523536028747135266249775724709369995"
    "95749669676277240766303535475945713821785251664274"
    "27466391932003059921817413596629043572900334295260"
    "59563073813232862794349076323382988075319525101901"
)

with localcontext() as _ctx:
    _ctx.prec = PREC + 10
    _PI = Decimal(_PI_STR)
    _E = Decimal(_E_STR)
    _TAU = _PI * 2
    _HALF_PI = _PI / 2
    _PHI = (Decimal(1) + Decimal(5).sqrt()) / 2
    _LN2 = Decimal(2).ln()
    _DEG2RAD = _PI / Decimal(180)
    _RAD2DEG = Decimal(180) / _PI


class RefError(Exception):
    """Raised when an expression is invalid or cannot be evaluated."""

    def __init__(self, kind: str):
        super().__init__(kind)
        self.kind = kind


def _fail(kind: str):
    raise RefError(kind)


# ---------------------------------------------------------------------------
# Tokenizer
# ---------------------------------------------------------------------------

def _is_digit(ch: str) -> bool:
    return "0" <= ch <= "9"


def _tokenize(src: str):
    tokens = []
    i = 0
    n = len(src)
    while i < n:
        ch = src[i]
        if ch in " \t\r\n\f\v":
            i += 1
            continue
        if _is_digit(ch) or (ch == "." and i + 1 < n and _is_digit(src[i + 1])):
            start = i
            while i < n and _is_digit(src[i]):
                i += 1
            if i < n and src[i] == ".":
                i += 1
                while i < n and _is_digit(src[i]):
                    i += 1
            # e/E starts an exponent only when followed by optional sign + digit
            if i < n and src[i] in "eE":
                j = i + 1
                if j < n and src[j] in "+-":
                    j += 1
                if j < n and _is_digit(src[j]):
                    i = j + 1
                    while i < n and _is_digit(src[i]):
                        i += 1
            tokens.append(("NUMBER", src[start:i]))
            continue
        if ch.isalpha() or ch == "_":
            start = i
            while i < n and (src[i].isalnum() or src[i] == "_"):
                i += 1
            tokens.append(("IDENT", src[start:i]))
            continue
        if ch in "+-*/^":
            tokens.append(("OP", ch))
            i += 1
            continue
        if ch == "(":
            tokens.append(("LPAREN", ch))
            i += 1
            continue
        if ch == ")":
            tokens.append(("RPAREN", ch))
            i += 1
            continue
        if ch == "!":
            tokens.append(("BANG", ch))
            i += 1
            continue
        if ch == "%":
            tokens.append(("PERCENT", ch))
            i += 1
            continue
        _fail("syntax")
    tokens.append(("EOF", ""))
    return tokens


# ---------------------------------------------------------------------------
# High-precision math helpers (all operate in the active Decimal context)
# ---------------------------------------------------------------------------

def _taylor_sin(x: Decimal) -> Decimal:
    if x == 0:
        return Decimal(0)
    x2 = x * x
    term = x
    total = x
    n = 1
    while n < 5000:
        term = -(term * x2) / Decimal((2 * n) * (2 * n + 1))
        total += term
        if abs(term) < _EPS:
            break
        n += 1
    return total


def _taylor_cos(x: Decimal) -> Decimal:
    x2 = x * x
    term = Decimal(1)
    total = Decimal(1)
    n = 1
    while n < 5000:
        term = -(term * x2) / Decimal((2 * n - 1) * (2 * n))
        total += term
        if abs(term) < _EPS:
            break
        n += 1
    return total


def _sin_cos(x: Decimal):
    """Return (sin(x), cos(x)) with x in radians."""
    if x == 0:
        return Decimal(0), Decimal(1)
    # Avoid cancellation on tiny negative arguments. Leave enough digits
    # after reduction for the advertised precision, or decline the oracle.
    if x.copy_abs() <= _HALF_PI:
        r = x
    else:
        with localcontext() as ctx:
            ctx.prec = PREC + max(0, x.adjusted()) + 8
            if ctx.prec > len(_PI.as_tuple().digits):
                raise ArithmeticError("insufficient reference precision for range reduction")
            r = x.remainder_near(_PI * 2)
    # Reduce further to [-pi/2, pi/2]
    cos_neg = False
    if r > _HALF_PI:
        r = _PI - r
        cos_neg = True
    elif r < -_HALF_PI:
        r = -_PI - r
        cos_neg = True
    s = _taylor_sin(r)
    c = _taylor_cos(r)
    if cos_neg:
        c = -c
    return s, c


def _atan(x: Decimal) -> Decimal:
    if x == 0:
        return Decimal(0)
    if x < 0:
        return -_atan(-x)
    if x > 1:
        return _HALF_PI - _atan(Decimal(1) / x)
    halvings = 0
    while x > Decimal("0.05"):
        x = x / (Decimal(1) + (Decimal(1) + x * x).sqrt())
        halvings += 1
    x2 = x * x
    term = x
    total = x
    n = 1
    while n < 100000:
        term = -(term * x2)
        add = term / Decimal(2 * n + 1)
        total += add
        if abs(add) < _EPS:
            break
        n += 1
    if halvings:
        total *= Decimal(2) ** halvings
    return total


def _asin(x: Decimal) -> Decimal:
    if x < -1 or x > 1:
        _fail("domain")
    if x == 1:
        return _HALF_PI
    if x == -1:
        return -_HALF_PI
    return _atan(x / (Decimal(1) - x * x).sqrt())


def _acos(x: Decimal) -> Decimal:
    if x < -1 or x > 1:
        _fail("domain")
    return _HALF_PI - _asin(x)


def _sinh_pos(x: Decimal) -> Decimal:
    """sinh for x >= 0."""
    if x < Decimal("0.5"):
        x2 = x * x
        term = x
        total = x
        n = 1
        while n < 5000:
            term = term * x2 / Decimal((2 * n) * (2 * n + 1))
            total += term
            if abs(term) < _EPS:
                break
            n += 1
        return total
    ex = x.exp()
    return (ex - Decimal(1) / ex) / 2


def _sinh(x: Decimal) -> Decimal:
    if x < 0:
        return -_sinh_pos(-x)
    return _sinh_pos(x)


def _cosh(x: Decimal) -> Decimal:
    if x < 0:
        x = -x
    if x < Decimal("0.5"):
        x2 = x * x
        term = Decimal(1)
        total = Decimal(1)
        n = 1
        while n < 5000:
            term = term * x2 / Decimal((2 * n - 1) * (2 * n))
            total += term
            if abs(term) < _EPS:
                break
            n += 1
        return total
    ex = x.exp()
    return (ex + Decimal(1) / ex) / 2


def _tanh(x: Decimal) -> Decimal:
    if x == 0:
        return Decimal(0)
    neg = x < 0
    a = -x if neg else x
    if a < Decimal("0.5"):
        t = _sinh_pos(a) / _cosh(a)
    else:
        e = (-2 * a).exp()
        t = (Decimal(1) - e) / (Decimal(1) + e)
    return -t if neg else t


def _asinh(x: Decimal) -> Decimal:
    if x == 0:
        return Decimal(0)
    if x < 0:
        return -_asinh(-x)
    if x < Decimal("0.01"):
        x2 = x * x
        term = x
        total = x
        n = 1
        while n < 5000:
            term = (
                -term
                * x2
                * Decimal((2 * n - 1) * (2 * n - 1))
                / Decimal((2 * n) * (2 * n + 1))
            )
            total += term
            if abs(term) < _EPS:
                break
            n += 1
        return total
    return (x + (x * x + Decimal(1)).sqrt()).ln()


def _acosh(x: Decimal) -> Decimal:
    if x < 1:
        _fail("domain")
    if x == 1:
        return Decimal(0)
    # 2 * ln(sqrt((x+1)/2) + sqrt((x-1)/2)) is numerically stable near 1
    a = ((x + 1) / 2).sqrt()
    b = ((x - 1) / 2).sqrt()
    return Decimal(2) * (a + b).ln()


def _atanh(x: Decimal) -> Decimal:
    if x <= -1 or x >= 1:
        _fail("domain")
    if x == 0:
        return Decimal(0)
    if abs(x) < Decimal("0.01"):
        x2 = x * x
        term = x
        total = x
        n = 1
        while n < 5000:
            term = term * x2
            add = term / Decimal(2 * n + 1)
            total += add
            if abs(add) < _EPS:
                break
            n += 1
        return total
    return ((Decimal(1) + x) / (Decimal(1) - x)).ln() / 2


def _cbrt(x: Decimal) -> Decimal:
    if x == 0:
        return Decimal(0)
    if x < 0:
        return -_cbrt(-x)
    with localcontext() as ctx:
        ctx.prec = PREC + 6
        y = (x.ln() / 3).exp()
        for _ in range(3):
            y = (2 * y + x / (y * y)) / 3
    return +y


def _factorial(x: Decimal) -> Decimal:
    if x < 0 or x != x.to_integral_value():
        _fail("domain")
    if x > 170:
        _fail("overflow")
    n = int(x)
    result = 1
    for k in range(2, n + 1):
        result *= k
    return Decimal(result)


# ---------------------------------------------------------------------------
# Parser / evaluator
# ---------------------------------------------------------------------------

_FUNCTIONS = {
    "sqrt", "cbrt", "abs", "ln", "log", "log2", "exp",
    "sin", "cos", "tan", "asin", "acos", "atan",
    "sinh", "cosh", "tanh", "asinh", "acosh", "atanh",
    "floor", "ceil", "round",
}

_CONSTANTS = {
    "pi": _PI,
    "e": _E,
    "tau": _TAU,
    "phi": _PHI,
}


class _Parser:
    def __init__(self, tokens, ans: Decimal, deg: bool):
        self.tokens = tokens
        self.pos = 0
        self.ans = ans
        self.deg = deg

    def peek(self):
        return self.tokens[self.pos]

    def advance(self):
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def parse(self) -> Decimal:
        if self.peek()[0] == "EOF":
            _fail("syntax")
        value = self.parse_add()
        if self.peek()[0] != "EOF":
            _fail("syntax")
        return value

    def parse_add(self) -> Decimal:
        value = self.parse_mul()
        while self.peek()[0] == "OP" and self.peek()[1] in "+-":
            op = self.advance()[1]
            rhs = self.parse_mul()
            if op == "+":
                value = value + rhs
            else:
                value = value - rhs
        return value

    def parse_mul(self) -> Decimal:
        value = self.parse_unary()
        while True:
            kind, text = self.peek()
            if kind == "OP" and text in "*/":
                self.advance()
                rhs = self.parse_unary()
                if text == "*":
                    value = value * rhs
                else:
                    if rhs == 0:
                        _fail("division by zero")
                    value = value / rhs
            elif kind == "IDENT" and text == "mod":
                self.advance()
                rhs = self.parse_unary()
                if rhs == 0:
                    _fail("division by zero")
                value = self._mod(value, rhs)
            elif kind == "LPAREN" or (kind == "IDENT" and text != "mod"):
                # Implicit multiplication
                rhs = self.parse_unary()
                value = value * rhs
            else:
                break
        return value

    @staticmethod
    def _mod(a: Decimal, b: Decimal) -> Decimal:
        try:
            return a % b
        except InvalidOperation:
            # Quotient needs more digits than the working precision; fall back
            # to explicit truncating division (fmod semantics: sign of a).
            q = (a / b).to_integral_value(rounding=ROUND_DOWN)
            return a - q * b

    def parse_unary(self) -> Decimal:
        kind, text = self.peek()
        if kind == "OP" and text in "+-":
            self.advance()
            value = self.parse_unary()
            return -value if text == "-" else value
        return self.parse_power()

    def parse_power(self) -> Decimal:
        base = self.parse_postfix()
        kind, text = self.peek()
        if kind == "OP" and text == "^":
            self.advance()
            exponent = self.parse_unary()
            return self._power(base, exponent)
        return base

    @staticmethod
    def _power(base: Decimal, exponent: Decimal) -> Decimal:
        if exponent == 0:
            # Includes 0^0 = 1 per spec
            return Decimal(1)
        if base == 0:
            if exponent < 0:
                _fail("domain")
            return Decimal(0)
        if base < 0:
            if exponent != exponent.to_integral_value():
                _fail("domain")
            # Integer exponent: result is real; sign depends on parity
            odd = (exponent % 2) != 0
            mag = (-base) ** exponent
            return -mag if odd else mag
        return base ** exponent

    def parse_postfix(self) -> Decimal:
        value = self.parse_primary()
        while True:
            kind, _ = self.peek()
            if kind == "BANG":
                self.advance()
                value = _factorial(value)
            elif kind == "PERCENT":
                self.advance()
                value = value / Decimal(100)
            else:
                break
        return value

    def parse_primary(self) -> Decimal:
        kind, text = self.peek()
        if kind == "NUMBER":
            self.advance()
            try:
                return Decimal(text)
            except (InvalidOperation, ValueError):
                _fail("overflow")
        if kind == "LPAREN":
            self.advance()
            value = self.parse_add()
            if self.peek()[0] != "RPAREN":
                _fail("syntax")
            self.advance()
            return value
        if kind == "IDENT":
            name = text
            if name == "ans":
                self.advance()
                return self.ans
            if name in _CONSTANTS:
                self.advance()
                return _CONSTANTS[name]
            if name in _FUNCTIONS:
                self.advance()
                if self.peek()[0] != "LPAREN":
                    _fail("syntax")
                self.advance()
                arg = self.parse_add()
                if self.peek()[0] != "RPAREN":
                    _fail("syntax")
                self.advance()
                return self.call(name, arg)
            _fail("syntax")
        _fail("syntax")

    def call(self, name: str, x: Decimal) -> Decimal:
        deg = self.deg
        if name == "sqrt":
            if x < 0:
                _fail("domain")
            return x.sqrt()
        if name == "cbrt":
            return _cbrt(x)
        if name == "abs":
            return abs(x)
        if name == "ln":
            if x <= 0:
                _fail("domain")
            return x.ln()
        if name == "log":
            if x <= 0:
                _fail("domain")
            return x.log10()
        if name == "log2":
            if x <= 0:
                _fail("domain")
            return x.ln() / _LN2
        if name == "exp":
            return x.exp()
        if name == "sin":
            rad = x * _DEG2RAD if deg else x
            return _sin_cos(rad)[0]
        if name == "cos":
            rad = x * _DEG2RAD if deg else x
            return _sin_cos(rad)[1]
        if name == "tan":
            rad = x * _DEG2RAD if deg else x
            s, c = _sin_cos(rad)
            if c == 0:
                _fail("domain")
            return s / c
        if name == "asin":
            if x < -1 or x > 1:
                _fail("domain")
            result = _asin(x)
            return result * _RAD2DEG if deg else result
        if name == "acos":
            if x < -1 or x > 1:
                _fail("domain")
            result = _acos(x)
            return result * _RAD2DEG if deg else result
        if name == "atan":
            result = _atan(x)
            return result * _RAD2DEG if deg else result
        if name == "sinh":
            return _sinh(x)
        if name == "cosh":
            return _cosh(x)
        if name == "tanh":
            return _tanh(x)
        if name == "asinh":
            return _asinh(x)
        if name == "acosh":
            if x < 1:
                _fail("domain")
            return _acosh(x)
        if name == "atanh":
            if x <= -1 or x >= 1:
                _fail("domain")
            return _atanh(x)
        if name == "floor":
            return x.to_integral_value(rounding=ROUND_FLOOR)
        if name == "ceil":
            return x.to_integral_value(rounding=ROUND_CEILING)
        if name == "round":
            return x.to_integral_value(rounding=ROUND_HALF_UP)
        _fail("syntax")


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------

def evaluate_decimal(expr: str, mode: str = "rad", ans: float = 0.0) -> Decimal:
    """Evaluate *expr* at high precision and return a ``Decimal``."""
    if not isinstance(expr, str):
        _fail("syntax")
    mode_norm = "rad" if mode is None else str(mode).lower()
    if mode_norm not in ("rad", "deg"):
        _fail("syntax")
    deg = mode_norm == "deg"

    if isinstance(ans, Decimal):
        ans_dec = ans
    else:
        try:
            ans_dec = Decimal(str(ans))
        except (InvalidOperation, ValueError, TypeError):
            _fail("syntax")
    if not ans_dec.is_finite():
        _fail("overflow")

    try:
        with localcontext() as ctx:
            ctx.prec = PREC
            ctx.rounding = ROUND_HALF_EVEN
            tokens = _tokenize(expr)
            parser = _Parser(tokens, ans_dec, deg)
            result = parser.parse()
    except RefError:
        raise
    except DivisionByZero:
        raise RefError("division by zero")
    except Overflow:
        raise RefError("overflow")
    except InvalidOperation:
        raise RefError("domain")
    except DecimalException:
        raise RefError("overflow")

    if result.is_nan() or result.is_infinite():
        _fail("overflow")
    return result


def evaluate(expr: str, mode: str = "rad", ans: float = 0.0) -> float:
    """Evaluate *expr* and return a ``float``, raising :class:`RefError`."""
    result = evaluate_decimal(expr, mode=mode, ans=ans)
    try:
        value = float(result)
    except (OverflowError, ValueError):
        _fail("overflow")
    if not math.isfinite(value):
        _fail("overflow")
    if value == 0.0:
        return 0.0
    return value


__all__ = ["RefError", "evaluate", "evaluate_decimal"]
