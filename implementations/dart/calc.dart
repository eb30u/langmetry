// Polycalc engineering calculator — stdlib-only Dart implementation.
//
// Hand-written tokenizer and recursive-descent parser supporting the full
// Polycalc v1 expression language, RAD/DEG angle modes, `ans`, exact error
// kinds, single-shot CLI and stdin session mode.

import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;

// ---------------------------------------------------------------------------
// Errors
// ---------------------------------------------------------------------------

class CalcError implements Exception {
  final String kind;

  const CalcError(this.kind);

  @override
  String toString() => 'Error: $kind';
}

Never _fail(String kind) => throw CalcError(kind);

double _finite(double value) {
  if (!value.isFinite) {
    _fail('overflow');
  }
  // Normalize negative zero to positive zero.
  return value == 0 ? 0.0 : value;
}

// ---------------------------------------------------------------------------
// Constants
// ---------------------------------------------------------------------------

const double _pi = math.pi;
const double _e = math.e;
const double _tau = math.pi * 2.0;
const double _phi = 1.6180339887498949;
const double _ln2 = 0.6931471805599453;
const double _ln10 = 2.302585092994046;
const double _degToRad = math.pi / 180.0;
const double _radToDeg = 180.0 / math.pi;

const Map<String, double> _constants = <String, double>{
  'pi': _pi,
  'e': _e,
  'tau': _tau,
  'phi': _phi,
};

const Set<String> _functions = <String>{
  'sqrt', 'cbrt', 'abs', 'ln', 'log', 'log2', 'exp', //
  'sin', 'cos', 'tan', 'asin', 'acos', 'atan', //
  'sinh', 'cosh', 'tanh', 'asinh', 'acosh', 'atanh', //
  'floor', 'ceil', 'round',
};

// ---------------------------------------------------------------------------
// Tokenizer
// ---------------------------------------------------------------------------

enum TokenKind { number, ident, op, lparen, rparen, bang, percent, eof }

class Token {
  final TokenKind kind;
  final String text;

  const Token(this.kind, this.text);

  @override
  String toString() => 'Token($kind, $text)';
}

bool _isDigit(int c) => c >= 0x30 && c <= 0x39;

bool _isAlpha(int c) =>
    (c >= 0x41 && c <= 0x5A) || (c >= 0x61 && c <= 0x7A) || c == 0x5F;

bool _isAlnum(int c) => _isAlpha(c) || _isDigit(c);

bool _isSpace(int c) =>
    c == 0x20 || c == 0x09 || c == 0x0D || c == 0x0A || c == 0x0C || c == 0x0B;

List<Token> _tokenize(String src) {
  final tokens = <Token>[];
  var i = 0;
  final n = src.length;

  while (i < n) {
    final c = src.codeUnitAt(i);

    if (_isSpace(c)) {
      i++;
      continue;
    }

    // Number: digits with optional fraction and optional exponent.
    if (_isDigit(c) ||
        (c == 0x2E && i + 1 < n && _isDigit(src.codeUnitAt(i + 1)))) {
      final start = i;
      while (i < n && _isDigit(src.codeUnitAt(i))) {
        i++;
      }
      if (i < n && src.codeUnitAt(i) == 0x2E) {
        i++;
        while (i < n && _isDigit(src.codeUnitAt(i))) {
          i++;
        }
      }
      // e/E starts an exponent only when followed by an optional sign and
      // at least one digit. Otherwise the number ends before `e`, which is
      // then parsed as the constant e via implicit multiplication.
      if (i < n) {
        final e = src.codeUnitAt(i);
        if (e == 0x65 || e == 0x45) {
          var j = i + 1;
          if (j < n) {
            final sign = src.codeUnitAt(j);
            if (sign == 0x2B || sign == 0x2D) {
              j++;
            }
          }
          if (j < n && _isDigit(src.codeUnitAt(j))) {
            i = j + 1;
            while (i < n && _isDigit(src.codeUnitAt(i))) {
              i++;
            }
          }
        }
      }
      tokens.add(Token(TokenKind.number, src.substring(start, i)));
      continue;
    }

    // Identifier / keyword.
    if (_isAlpha(c)) {
      final start = i;
      while (i < n && _isAlnum(src.codeUnitAt(i))) {
        i++;
      }
      tokens.add(Token(TokenKind.ident, src.substring(start, i)));
      continue;
    }

    switch (c) {
      case 0x2B: // +
      case 0x2D: // -
      case 0x2A: // *
      case 0x2F: // /
      case 0x5E: // ^
        tokens.add(Token(TokenKind.op, src.substring(i, i + 1)));
        i++;
      case 0x28: // (
        tokens.add(const Token(TokenKind.lparen, '('));
        i++;
      case 0x29: // )
        tokens.add(const Token(TokenKind.rparen, ')'));
        i++;
      case 0x21: // !
        tokens.add(const Token(TokenKind.bang, '!'));
        i++;
      case 0x25: // %
        tokens.add(const Token(TokenKind.percent, '%'));
        i++;
      default:
        _fail('syntax');
    }
  }

  tokens.add(const Token(TokenKind.eof, ''));
  return tokens;
}

// ---------------------------------------------------------------------------
// Math helpers
// ---------------------------------------------------------------------------

double _factorial(double x) {
  if (!x.isFinite) {
    _fail('overflow');
  }
  if (x < 0 || x != x.truncateToDouble()) {
    _fail('domain');
  }
  if (x > 170) {
    _fail('overflow');
  }
  final n = x.toInt();
  var result = 1.0;
  for (var i = 2; i <= n; i++) {
    result *= i;
  }
  return _finite(result);
}

double _power(double base, double exponent) {
  if (base == 0) {
    if (exponent < 0) {
      _fail('domain');
    }
    return exponent == 0 ? 1.0 : 0.0;
  }
  if (base < 0 && exponent != exponent.truncateToDouble()) {
    _fail('domain');
  }
  final result = math.pow(base, exponent).toDouble();
  if (result.isNaN) {
    _fail('domain');
  }
  return _finite(result);
}

double _cbrt(double x) {
  if (x == 0) {
    return 0.0;
  }
  final sign = x < 0 ? -1.0 : 1.0;
  final ax = x.abs();
  var y = math.pow(ax, 1.0 / 3.0).toDouble();
  // Two Newton refinements give full double precision.
  y = (2.0 * y + ax / (y * y)) / 3.0;
  y = (2.0 * y + ax / (y * y)) / 3.0;
  return _finite(sign * y);
}

double _asinh(double x) {
  if (x == 0) {
    return 0.0;
  }
  final sign = x < 0 ? -1.0 : 1.0;
  final ax = x.abs();
  // Avoid overflow of ax * ax for very large arguments.
  if (ax > 1e150) {
    return _finite(sign * (math.log(ax) + _ln2));
  }
  return _finite(sign * math.log(ax + math.sqrt(ax * ax + 1.0)));
}

double _acosh(double x) {
  if (x < 1) {
    _fail('domain');
  }
  if (x == 1) {
    return 0.0;
  }
  // Numerically stable near x = 1:
  // acosh(x) = 2 * ln(sqrt((x + 1) / 2) + sqrt((x - 1) / 2)).
  final a = math.sqrt((x + 1.0) / 2.0);
  final b = math.sqrt((x - 1.0) / 2.0);
  return _finite(2.0 * math.log(a + b));
}

double _atanh(double x) {
  if (x <= -1 || x >= 1) {
    _fail('domain');
  }
  if (x == 0) {
    return 0.0;
  }
  return _finite(0.5 * math.log((1.0 + x) / (1.0 - x)));
}

double _sinh(double x) {
  if (x == 0) {
    return 0.0;
  }
  final ax = x.abs();
  if (ax < 1e-4) {
    final x2 = x * x;
    return _finite(x * (1.0 + x2 / 6.0 + x2 * x2 / 120.0));
  }
  // For large arguments exp(ax) overflows even when exp(ax) / 2 is finite.
  final magnitude = ax > 709.0
      ? math.exp(ax - _ln2)
      : (math.exp(ax) - math.exp(-ax)) / 2.0;
  return _finite(x < 0 ? -magnitude : magnitude);
}

double _cosh(double x) {
  final ax = x.abs();
  if (ax < 1e-4) {
    final x2 = ax * ax;
    return _finite(1.0 + x2 / 2.0 + x2 * x2 / 24.0);
  }
  final magnitude = ax > 709.0
      ? math.exp(ax - _ln2)
      : (math.exp(ax) + math.exp(-ax)) / 2.0;
  return _finite(magnitude);
}

double _tanh(double x) {
  if (x == 0) {
    return 0.0;
  }
  final ax = x.abs();
  if (ax > 20.0) {
    return x < 0 ? -1.0 : 1.0;
  }
  if (ax < 1e-4) {
    final x2 = x * x;
    return _finite(x * (1.0 - x2 / 3.0 + 2.0 * x2 * x2 / 15.0));
  }
  final e = math.exp(-2.0 * ax);
  final magnitude = (1.0 - e) / (1.0 + e);
  return _finite(x < 0 ? -magnitude : magnitude);
}

double _roundHalfAwayFromZero(double x) {
  if (x >= 0) {
    return _finite((x + 0.5).floorToDouble());
  }
  return _finite(-((-x) + 0.5).floorToDouble());
}

// ---------------------------------------------------------------------------
// Parser / evaluator
// ---------------------------------------------------------------------------

class _Parser {
  final List<Token> _tokens;
  final double _ans;
  final bool _deg;
  int _pos = 0;

  _Parser(this._tokens, this._ans, this._deg);

  Token _peek() => _tokens[_pos];

  Token _advance() => _tokens[_pos++];

  double parse() {
    if (_peek().kind == TokenKind.eof) {
      _fail('syntax');
    }
    final value = _parseAdd();
    if (_peek().kind != TokenKind.eof) {
      _fail('syntax');
    }
    return _finite(value);
  }

  double _parseAdd() {
    var value = _parseMul();
    while (true) {
      final tok = _peek();
      if (tok.kind == TokenKind.op && (tok.text == '+' || tok.text == '-')) {
        _advance();
        final rhs = _parseMul();
        value = tok.text == '+' ? _finite(value + rhs) : _finite(value - rhs);
      } else {
        break;
      }
    }
    return value;
  }

  double _parseMul() {
    var value = _parseUnary();
    while (true) {
      final tok = _peek();
      if (tok.kind == TokenKind.op && (tok.text == '*' || tok.text == '/')) {
        _advance();
        final rhs = _parseUnary();
        if (tok.text == '*') {
          value = _finite(value * rhs);
        } else {
          if (rhs == 0) {
            _fail('division by zero');
          }
          value = _finite(value / rhs);
        }
      } else if (tok.kind == TokenKind.ident && tok.text == 'mod') {
        _advance();
        final rhs = _parseUnary();
        if (rhs == 0) {
          _fail('division by zero');
        }
        // fmod semantics: sign of the dividend (Dart's % is Euclidean).
        value = _finite(value.remainder(rhs));
      } else if (tok.kind == TokenKind.lparen ||
          (tok.kind == TokenKind.ident && tok.text != 'mod')) {
        // Implicit multiplication.
        final rhs = _parseUnary();
        value = _finite(value * rhs);
      } else {
        break;
      }
    }
    return value;
  }

  double _parseUnary() {
    final tok = _peek();
    if (tok.kind == TokenKind.op && (tok.text == '+' || tok.text == '-')) {
      _advance();
      final value = _parseUnary();
      return tok.text == '-' ? _finite(-value) : value;
    }
    return _parsePower();
  }

  double _parsePower() {
    final base = _parsePostfix();
    final tok = _peek();
    if (tok.kind == TokenKind.op && tok.text == '^') {
      _advance();
      // Right-associative; the exponent may start with unary signs.
      final exponent = _parseUnary();
      return _power(base, exponent);
    }
    return base;
  }

  double _parsePostfix() {
    var value = _parsePrimary();
    while (true) {
      final tok = _peek();
      if (tok.kind == TokenKind.bang) {
        _advance();
        value = _factorial(value);
      } else if (tok.kind == TokenKind.percent) {
        _advance();
        value = _finite(value / 100.0);
      } else {
        break;
      }
    }
    return value;
  }

  double _parsePrimary() {
    final tok = _peek();
    switch (tok.kind) {
      case TokenKind.number:
        _advance();
        var text = tok.text;
        if (text.endsWith('.')) {
          text = text.substring(0, text.length - 1);
        }
        final value = double.tryParse(text);
        if (value == null) {
          _fail('syntax');
        }
        return _finite(value);
      case TokenKind.lparen:
        _advance();
        final value = _parseAdd();
        if (_peek().kind != TokenKind.rparen) {
          _fail('syntax');
        }
        _advance();
        return value;
      case TokenKind.ident:
        final name = tok.text;
        if (name == 'ans') {
          _advance();
          return _finite(_ans);
        }
        final constant = _constants[name];
        if (constant != null) {
          _advance();
          return constant;
        }
        if (_functions.contains(name)) {
          _advance();
          if (_peek().kind != TokenKind.lparen) {
            _fail('syntax');
          }
          _advance();
          final arg = _parseAdd();
          if (_peek().kind != TokenKind.rparen) {
            _fail('syntax');
          }
          _advance();
          return _call(name, arg);
        }
        _fail('syntax');
      default:
        _fail('syntax');
    }
  }

  double _call(String name, double x) {
    switch (name) {
      case 'sqrt':
        if (x < 0) {
          _fail('domain');
        }
        return _finite(math.sqrt(x));
      case 'cbrt':
        return _cbrt(x);
      case 'abs':
        return _finite(x.abs());
      case 'ln':
        if (x <= 0) {
          _fail('domain');
        }
        return _finite(math.log(x));
      case 'log':
        if (x <= 0) {
          _fail('domain');
        }
        return _finite(math.log(x) / _ln10);
      case 'log2':
        if (x <= 0) {
          _fail('domain');
        }
        return _finite(math.log(x) / _ln2);
      case 'exp':
        return _finite(math.exp(x));
      case 'sin':
        return _finite(math.sin(_deg ? x * _degToRad : x));
      case 'cos':
        return _finite(math.cos(_deg ? x * _degToRad : x));
      case 'tan':
        return _finite(math.tan(_deg ? x * _degToRad : x));
      case 'asin':
        if (x < -1 || x > 1) {
          _fail('domain');
        }
        final asin = math.asin(x);
        return _finite(_deg ? asin * _radToDeg : asin);
      case 'acos':
        if (x < -1 || x > 1) {
          _fail('domain');
        }
        final acos = math.acos(x);
        return _finite(_deg ? acos * _radToDeg : acos);
      case 'atan':
        final atan = math.atan(x);
        return _finite(_deg ? atan * _radToDeg : atan);
      case 'sinh':
        return _sinh(x);
      case 'cosh':
        return _cosh(x);
      case 'tanh':
        return _tanh(x);
      case 'asinh':
        return _asinh(x);
      case 'acosh':
        return _acosh(x);
      case 'atanh':
        return _atanh(x);
      case 'floor':
        return _finite(x.floorToDouble());
      case 'ceil':
        return _finite(x.ceilToDouble());
      case 'round':
        return _roundHalfAwayFromZero(x);
      default:
        _fail('syntax');
    }
  }
}

double _evaluate(String expr, {double ans = 0.0, bool deg = false}) {
  final parser = _Parser(_tokenize(expr), ans, deg);
  return parser.parse();
}

String _formatNumber(double value) {
  if (value == 0) {
    return '0';
  }
  return value.toString();
}

// ---------------------------------------------------------------------------
// CLI
// ---------------------------------------------------------------------------

Future<void> _runStdin(bool deg, double ans) async {
  final lines = stdin.transform(utf8.decoder).transform(const LineSplitter());
  await for (final raw in lines) {
    final line = raw.trim();
    if (line.isEmpty) {
      break;
    }
    if (line.startsWith('#')) {
      final parts = line.split(RegExp(r'\s+'));
      final directive = parts.first.toLowerCase();
      if (directive == '#deg') {
        deg = true;
      } else if (directive == '#rad') {
        deg = false;
      } else if (directive == '#ans' && parts.length >= 2) {
        final parsed = double.tryParse(parts[1]);
        if (parsed != null) {
          ans = parsed;
        }
      }
      continue;
    }
    try {
      final result = _evaluate(line, ans: ans, deg: deg);
      stdout.writeln(_formatNumber(result));
      ans = result;
    } on CalcError catch (e) {
      stdout.writeln('Error: ${e.kind}');
    }
    await stdout.flush();
  }
}

Future<void> main(List<String> args) async {
  var deg = false;
  var ans = 0.0;
  final positional = <String>[];

  for (var i = 0; i < args.length; i++) {
    final arg = args[i];
    if (arg == '--deg') {
      deg = true;
    } else if (arg == '--rad') {
      deg = false;
    } else if (arg == '--ans') {
      if (i + 1 >= args.length) {
        stderr.writeln('Error: syntax');
        exitCode = 1;
        return;
      }
      i++;
      final parsed = double.tryParse(args[i]);
      if (parsed == null) {
        stderr.writeln('Error: syntax');
        exitCode = 1;
        return;
      }
      ans = parsed;
    } else if (arg == '--help' || arg == '-h') {
      stdout.writeln('Usage: calc [--deg] [--rad] [--ans N] <expr>');
      return;
    } else {
      positional.add(arg);
    }
  }

  if (positional.isEmpty) {
    await _runStdin(deg, ans);
    return;
  }

  final expr = positional.join(' ');
  try {
    final result = _evaluate(expr, ans: ans, deg: deg);
    stdout.writeln(_formatNumber(result));
  } on CalcError catch (e) {
    stderr.writeln('Error: ${e.kind}');
    exitCode = 1;
  }
  await stdout.flush();
}
