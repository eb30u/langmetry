module main

import math
import os
import strconv

enum TokenKind {
	number
	ident
	op
	lparen
	rparen
	bang
	percent
	eof
}

struct Token {
	kind TokenKind
	text string
}

fn is_digit(c u8) bool {
	return c >= 48 && c <= 57
}

fn is_alpha(c u8) bool {
	return (c >= 65 && c <= 90) || (c >= 97 && c <= 122) || c == 95
}

fn is_alnum(c u8) bool {
	return is_alpha(c) || is_digit(c)
}

fn tokenize(src string) ![]Token {
	mut tokens := []Token{}
	mut i := 0
	n := src.len
	for i < n {
		c := src[i]
		if c == 32 || c == 9 || c == 10 || c == 13 || c == 12 || c == 11 {
			i++
			continue
		}
		if is_digit(c) || (c == 46 && i + 1 < n && is_digit(src[i + 1])) {
			start := i
			for i < n && is_digit(src[i]) {
				i++
			}
			if i < n && src[i] == 46 {
				i++
				for i < n && is_digit(src[i]) {
					i++
				}
			}
			// e/E starts an exponent only when followed by an optional sign and a digit.
			if i < n && (src[i] == 101 || src[i] == 69) {
				mut j := i + 1
				if j < n && (src[j] == 43 || src[j] == 45) {
					j++
				}
				if j < n && is_digit(src[j]) {
					i = j + 1
					for i < n && is_digit(src[i]) {
						i++
					}
				}
			}
			tokens << Token{
				kind: .number
				text: src[start..i]
			}
			continue
		}
		if is_alpha(c) {
			start := i
			for i < n && is_alnum(src[i]) {
				i++
			}
			tokens << Token{
				kind: .ident
				text: src[start..i]
			}
			continue
		}
		match c {
			43, 45, 42, 47, 94 {
				tokens << Token{
					kind: .op
					text: src[i..i + 1]
				}
				i++
			}
			40 {
				tokens << Token{
					kind: .lparen
					text: '('
				}
				i++
			}
			41 {
				tokens << Token{
					kind: .rparen
					text: ')'
				}
				i++
			}
			33 {
				tokens << Token{
					kind: .bang
					text: '!'
				}
				i++
			}
			37 {
				tokens << Token{
					kind: .percent
					text: '%'
				}
				i++
			}
			else {
				return error('syntax')
			}
		}
	}
	tokens << Token{
		kind: .eof
		text: ''
	}
	return tokens
}

fn is_function_name(name string) bool {
	match name {
		'sqrt', 'cbrt', 'abs', 'ln', 'log', 'log2', 'exp', 'sin', 'cos', 'tan', 'asin', 'acos',
		'atan', 'sinh', 'cosh', 'tanh', 'asinh', 'acosh', 'atanh', 'floor', 'ceil', 'round' {
			return true
		}
		else {
			return false
		}
	}
}

fn factorial(x f64) !f64 {
	if x < 0.0 || math.floor(x) != x {
		return error('domain')
	}
	if x > 170.0 {
		return error('overflow')
	}
	n := int(x)
	mut result := 1.0
	for k := 2; k <= n; k++ {
		result *= f64(k)
	}
	if !math.is_finite(result) {
		return error('overflow')
	}
	return result
}

fn power(base f64, exponent f64) !f64 {
	if exponent == 0.0 {
		return 1.0
	}
	if base == 0.0 {
		if exponent < 0.0 {
			return error('domain')
		}
		return 0.0
	}
	if base < 0.0 {
		if math.floor(exponent) != exponent {
			return error('domain')
		}
		odd := math.fmod(math.abs(exponent), 2.0) == 1.0
		magnitude := math.pow(-base, exponent)
		return if odd { -magnitude } else { magnitude }
	}
	return math.pow(base, exponent)
}

fn call_function(name string, x f64, deg bool) !f64 {
	match name {
		'sqrt' {
			if x < 0.0 {
				return error('domain')
			}
			return math.sqrt(x)
		}
		'cbrt' {
			return math.cbrt(x)
		}
		'abs' {
			return math.abs(x)
		}
		'ln' {
			if x <= 0.0 {
				return error('domain')
			}
			return math.log(x)
		}
		'log' {
			if x <= 0.0 {
				return error('domain')
			}
			return math.log10(x)
		}
		'log2' {
			if x <= 0.0 {
				return error('domain')
			}
			return math.log2(x)
		}
		'exp' {
			return math.exp(x)
		}
		'sin' {
			return math.sin(if deg { x * math.pi / 180.0 } else { x })
		}
		'cos' {
			return math.cos(if deg { x * math.pi / 180.0 } else { x })
		}
		'tan' {
			return math.tan(if deg { x * math.pi / 180.0 } else { x })
		}
		'asin' {
			if x < -1.0 || x > 1.0 {
				return error('domain')
			}
			result := math.asin(x)
			return if deg { result * 180.0 / math.pi } else { result }
		}
		'acos' {
			if x < -1.0 || x > 1.0 {
				return error('domain')
			}
			result := math.acos(x)
			return if deg { result * 180.0 / math.pi } else { result }
		}
		'atan' {
			result := math.atan(x)
			return if deg { result * 180.0 / math.pi } else { result }
		}
		'sinh' {
			return math.sinh(x)
		}
		'cosh' {
			return math.cosh(x)
		}
		'tanh' {
			return math.tanh(x)
		}
		'asinh' {
			return math.asinh(x)
		}
		'acosh' {
			if x < 1.0 {
				return error('domain')
			}
			return math.acosh(x)
		}
		'atanh' {
			if x <= -1.0 || x >= 1.0 {
				return error('domain')
			}
			return math.atanh(x)
		}
		'floor' {
			return math.floor(x)
		}
		'ceil' {
			return math.ceil(x)
		}
		'round' {
			return math.round(x)
		}
		else {
			return error('syntax')
		}
	}
}

struct Parser {
	tokens []Token
	ans    f64
	deg    bool
mut:
	pos int
}

fn (p &Parser) peek() Token {
	return p.tokens[p.pos]
}

fn (mut p Parser) advance() Token {
	tok := p.tokens[p.pos]
	p.pos++
	return tok
}

fn (mut p Parser) parse() !f64 {
	if p.peek().kind == .eof {
		return error('syntax')
	}
	value := p.parse_add()!
	if p.peek().kind != .eof {
		return error('syntax')
	}
	return value
}

fn (mut p Parser) parse_add() !f64 {
	mut value := p.parse_mul()!
	for {
		tok := p.peek()
		if tok.kind == .op && (tok.text == '+' || tok.text == '-') {
			p.advance()
			rhs := p.parse_mul()!
			if tok.text == '+' {
				value += rhs
			} else {
				value -= rhs
			}
		} else {
			break
		}
	}
	return value
}

fn (mut p Parser) parse_mul() !f64 {
	mut value := p.parse_unary()!
	for {
		tok := p.peek()
		if tok.kind == .op && (tok.text == '*' || tok.text == '/') {
			p.advance()
			rhs := p.parse_unary()!
			if tok.text == '*' {
				value *= rhs
			} else {
				if rhs == 0.0 {
					return error('division by zero')
				}
				value /= rhs
			}
		} else if tok.kind == .ident && tok.text == 'mod' {
			p.advance()
			rhs := p.parse_unary()!
			if rhs == 0.0 {
				return error('division by zero')
			}
			value = math.fmod(value, rhs)
		} else if tok.kind == .lparen || (tok.kind == .ident && tok.text != 'mod') {
			// Implicit multiplication: 2pi, 2(3 + 4), 2sin(pi/2).
			rhs := p.parse_unary()!
			value *= rhs
		} else {
			break
		}
	}
	return value
}

fn (mut p Parser) parse_unary() !f64 {
	tok := p.peek()
	if tok.kind == .op && (tok.text == '+' || tok.text == '-') {
		p.advance()
		value := p.parse_unary()!
		return if tok.text == '-' { -value } else { value }
	}
	return p.parse_power()
}

fn (mut p Parser) parse_power() !f64 {
	base := p.parse_postfix()!
	tok := p.peek()
	if tok.kind == .op && tok.text == '^' {
		p.advance()
		exponent := p.parse_unary()!
		return power(base, exponent)
	}
	return base
}

fn (mut p Parser) parse_postfix() !f64 {
	mut value := p.parse_primary()!
	for {
		tok := p.peek()
		if tok.kind == .bang {
			p.advance()
			value = factorial(value)!
		} else if tok.kind == .percent {
			p.advance()
			value /= 100.0
		} else {
			break
		}
	}
	return value
}

fn (mut p Parser) parse_primary() !f64 {
	tok := p.peek()
	match tok.kind {
		.number {
			p.advance()
			value := strconv.atof64(tok.text, allow_overflow: true) or {
				return error('overflow')
			}
			if !math.is_finite(value) {
				return error('overflow')
			}
			return value
		}
		.lparen {
			p.advance()
			value := p.parse_add()!
			if p.peek().kind != .rparen {
				return error('syntax')
			}
			p.advance()
			return value
		}
		.ident {
			name := tok.text
			if name == 'ans' {
				p.advance()
				return p.ans
			}
			if name == 'pi' {
				p.advance()
				return math.pi
			}
			if name == 'e' {
				p.advance()
				return math.e
			}
			if name == 'tau' {
				p.advance()
				return math.tau
			}
			if name == 'phi' {
				p.advance()
				return math.phi
			}
			if is_function_name(name) {
				p.advance()
				if p.peek().kind != .lparen {
					return error('syntax')
				}
				p.advance()
				arg := p.parse_add()!
				if p.peek().kind != .rparen {
					return error('syntax')
				}
				p.advance()
				return call_function(name, arg, p.deg)
			}
			return error('syntax')
		}
		else {
			return error('syntax')
		}
	}
}

fn evaluate(src string, ans f64, deg bool) !f64 {
	tokens := tokenize(src)!
	mut p := Parser{
		tokens: tokens
		ans:    ans
		deg:    deg
	}
	result := p.parse()!
	if !math.is_finite(result) {
		return error('overflow')
	}
	return result
}

fn format_result(value f64) string {
	if value == 0.0 {
		return '0'
	}
	return value.str()
}

fn parse_number(s string) !f64 {
	value := strconv.atof64(s.trim_space(), allow_overflow: true) or {
		return error('syntax')
	}
	if !math.is_finite(value) {
		return error('overflow')
	}
	return value
}

fn run_stdin(initial_ans f64, initial_deg bool) {
	mut ans := initial_ans
	mut deg := initial_deg
	stdin := os.stdin()
	mut buf := []u8{len: 65536}
	for {
		n := stdin.read_bytes_with_newline(mut buf) or { 0 }
		if n <= 0 {
			break
		}
		line := buf[..n].bytestr().trim_space()
		if line == '' {
			break
		}
		if line.starts_with('#') {
			if line == '#deg' {
				deg = true
			} else if line == '#rad' {
				deg = false
			} else if line.starts_with('#ans') {
				value := parse_number(line[4..]) or { continue }
				ans = value
			}
			continue
		}
		value := evaluate(line, ans, deg) or {
			println('Error: ${err.msg()}')
			continue
		}
		println(format_result(value))
		ans = value
	}
}

fn fail_syntax() {
	eprintln('Error: syntax')
	exit(1)
}

fn main() {
	mut deg := false
	mut ans := 0.0
	mut expr := ''
	mut have_expr := false
	mut bad_args := false
	args := os.args[1..]
	mut i := 0
	for i < args.len {
		arg := args[i]
		if arg == '--deg' {
			deg = true
		} else if arg == '--rad' {
			deg = false
		} else if arg == '--ans' {
			if i + 1 >= args.len {
				bad_args = true
				break
			}
			i++
			ans = parse_number(args[i]) or {
				bad_args = true
				break
			}
		} else if arg.starts_with('--ans=') {
			ans = parse_number(arg[6..]) or {
				bad_args = true
				break
			}
		} else if arg == '--help' || arg == '-h' {
			println('Usage: calc [--deg|--rad] [--ans <number>] [expression]')
			return
		} else {
			if have_expr {
				bad_args = true
				break
			}
			expr = arg
			have_expr = true
		}
		i++
	}
	if bad_args {
		fail_syntax()
	}
	if !have_expr {
		run_stdin(ans, deg)
		return
	}
	value := evaluate(expr, ans, deg) or {
		eprintln('Error: ${err.msg()}')
		exit(1)
	}
	println(format_result(value))
}
