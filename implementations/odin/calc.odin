// Polycalc engineering calculator — Odin implementation.
//
// A hand-written tokenizer and recursive-descent parser using only the Odin
// standard library. See spec/SPEC.md for the language and CLI contract.

package main

import "core:fmt"
import "core:math"
import "core:os"
import "core:strconv"
import "core:strings"

PHI :: 1.61803398874989484820458683436563811772030917980576

Error_Kind :: enum {
	None,
	Syntax,
	Division_By_Zero,
	Domain,
	Overflow,
}

error_message :: proc(kind: Error_Kind) -> string {
	switch kind {
	case .None:
		return ""
	case .Syntax:
		return "syntax"
	case .Division_By_Zero:
		return "division by zero"
	case .Domain:
		return "domain"
	case .Overflow:
		return "overflow"
	}
	return "syntax"
}

Token_Kind :: enum {
	Number,
	Ident,
	Plus,
	Minus,
	Star,
	Slash,
	Caret,
	Bang,
	Percent,
	LParen,
	RParen,
	Mod,
	End,
}

Token :: struct {
	kind:  Token_Kind,
	value: f64,
	text:  string,
}

Parser :: struct {
	tokens: []Token,
	pos:    int,
	ans:    f64,
	deg:    bool,
	err:    Error_Kind,
}

is_digit :: proc(c: u8) -> bool {
	return c >= '0' && c <= '9'
}

is_alpha :: proc(c: u8) -> bool {
	return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_'
}

normalize_zero :: proc(v: f64) -> f64 {
	if v == 0 {
		return 0
	}
	return v
}

tokenize :: proc(src: string) -> (tokens: [dynamic]Token, err: Error_Kind) {
	i := 0
	for i < len(src) {
		c := src[i]
		if c == ' ' || c == '\t' || c == '\n' || c == '\r' || c == '\v' || c == '\f' {
			i += 1
			continue
		}

		switch c {
		case '0'..='9', '.':
			start := i
			if c == '.' {
				if i + 1 >= len(src) || !is_digit(src[i + 1]) {
					delete(tokens)
					return nil, .Syntax
				}
				i += 1
				for i < len(src) && is_digit(src[i]) {
					i += 1
				}
			} else {
				for i < len(src) && is_digit(src[i]) {
					i += 1
				}
				if i < len(src) && src[i] == '.' {
					i += 1
					for i < len(src) && is_digit(src[i]) {
						i += 1
					}
				}
			}

			// e/E begins an exponent only when followed by an optional sign
			// and at least one digit; otherwise it is left as the constant e.
			if i < len(src) && (src[i] == 'e' || src[i] == 'E') {
				j := i + 1
				if j < len(src) && (src[j] == '+' || src[j] == '-') {
					j += 1
				}
				if j < len(src) && is_digit(src[j]) {
					i = j
					for i < len(src) && is_digit(src[i]) {
						i += 1
					}
				}
			}

			text := src[start:i]
			value, ok := strconv.parse_f64(text)
			if !ok {
				// The tokenizer already validated the numeric syntax, so a
				// parse failure here means the literal overflowed f64.
				delete(tokens)
				return nil, .Overflow
			}
			if math.is_inf(value) || math.is_nan(value) {
				delete(tokens)
				return nil, .Overflow
			}
			append(&tokens, Token{kind = .Number, value = value, text = text})

		case 'a'..='z', 'A'..='Z', '_':
			start := i
			i += 1
			for i < len(src) && (is_alpha(src[i]) || is_digit(src[i])) {
				i += 1
			}
			text := src[start:i]
			if text == "mod" {
				append(&tokens, Token{kind = .Mod, text = text})
			} else {
				append(&tokens, Token{kind = .Ident, text = text})
			}

		case '+':
			append(&tokens, Token{kind = .Plus, text = src[i:i + 1]})
			i += 1
		case '-':
			append(&tokens, Token{kind = .Minus, text = src[i:i + 1]})
			i += 1
		case '*':
			append(&tokens, Token{kind = .Star, text = src[i:i + 1]})
			i += 1
		case '/':
			append(&tokens, Token{kind = .Slash, text = src[i:i + 1]})
			i += 1
		case '^':
			append(&tokens, Token{kind = .Caret, text = src[i:i + 1]})
			i += 1
		case '!':
			append(&tokens, Token{kind = .Bang, text = src[i:i + 1]})
			i += 1
		case '%':
			append(&tokens, Token{kind = .Percent, text = src[i:i + 1]})
			i += 1
		case '(':
			append(&tokens, Token{kind = .LParen, text = src[i:i + 1]})
			i += 1
		case ')':
			append(&tokens, Token{kind = .RParen, text = src[i:i + 1]})
			i += 1
		case:
			delete(tokens)
			return nil, .Syntax
		}
	}

	append(&tokens, Token{kind = .End})
	return tokens, .None
}

peek :: proc(p: ^Parser) -> Token {
	return p.tokens[p.pos]
}

advance :: proc(p: ^Parser) -> Token {
	t := p.tokens[p.pos]
	if p.pos < len(p.tokens) - 1 {
		p.pos += 1
	}
	return t
}

finish_value :: proc(p: ^Parser, v: f64) -> f64 {
	if p.err != .None {
		return 0
	}
	if math.is_nan(v) || math.is_inf(v) {
		p.err = .Overflow
		return 0
	}
	return v
}

is_function :: proc(name: string) -> bool {
	switch name {
	case "sqrt", "cbrt", "abs", "ln", "log", "log2", "exp",
	     "sin", "cos", "tan", "asin", "acos", "atan",
	     "sinh", "cosh", "tanh", "asinh", "acosh", "atanh",
	     "floor", "ceil", "round":
		return true
	}
	return false
}

to_radians :: proc(deg: bool, x: f64) -> f64 {
	if deg {
		return x * math.PI / 180.0
	}
	return x
}

from_radians :: proc(deg: bool, x: f64) -> f64 {
	if deg {
		return x * 180.0 / math.PI
	}
	return x
}

apply_pow :: proc(p: ^Parser, base, exponent: f64) -> f64 {
	// 0^0 = 1, and 0 to a negative power is a domain error.
	if exponent == 0 {
		return 1
	}
	if base == 0 {
		if exponent < 0 {
			p.err = .Domain
			return 0
		}
		return 0
	}

	if base < 0 {
		// Negative base only supports integer exponents.
		if exponent != math.trunc(exponent) {
			p.err = .Domain
			return 0
		}
		mag := math.pow(-base, exponent)
		if p.err != .None {
			return 0
		}
		if math.is_nan(mag) || math.is_inf(mag) {
			p.err = .Overflow
			return 0
		}
		odd := math.abs(exponent) < 9007199254740992.0 && math.mod(math.abs(exponent), 2.0) == 1.0
		if odd {
			mag = -mag
		}
		return mag
	}

	v := math.pow(base, exponent)
	return finish_value(p, v)
}

factorial :: proc(p: ^Parser, x: f64) -> f64 {
	if x < 0 || x != math.floor(x) {
		p.err = .Domain
		return 0
	}
	if x > 170 {
		p.err = .Overflow
		return 0
	}
	n := int(x)
	result := 1.0
	for i := 2; i <= n; i += 1 {
		result *= f64(i)
	}
	return finish_value(p, result)
}

call_function :: proc(p: ^Parser, name: string, x: f64) -> f64 {
	v: f64

	switch name {
	case "sqrt":
		if x < 0 {
			p.err = .Domain
			return 0
		}
		v = math.sqrt(x)
	case "cbrt":
		v = math.cbrt(x)
	case "abs":
		v = math.abs(x)
	case "ln":
		if x <= 0 {
			p.err = .Domain
			return 0
		}
		v = math.ln(x)
	case "log":
		if x <= 0 {
			p.err = .Domain
			return 0
		}
		v = math.log10(x)
	case "log2":
		if x <= 0 {
			p.err = .Domain
			return 0
		}
		v = math.log2(x)
	case "exp":
		v = math.exp(x)
	case "sin":
		v = math.sin(to_radians(p.deg, x))
	case "cos":
		v = math.cos(to_radians(p.deg, x))
	case "tan":
		v = math.tan(to_radians(p.deg, x))
	case "asin":
		if x < -1.0 || x > 1.0 {
			p.err = .Domain
			return 0
		}
		v = from_radians(p.deg, math.asin(x))
	case "acos":
		if x < -1.0 || x > 1.0 {
			p.err = .Domain
			return 0
		}
		v = from_radians(p.deg, math.acos(x))
	case "atan":
		v = from_radians(p.deg, math.atan(x))
	case "sinh":
		v = math.sinh(x)
	case "cosh":
		v = math.cosh(x)
	case "tanh":
		v = math.tanh(x)
	case "asinh":
		v = math.asinh(x)
	case "acosh":
		if x < 1.0 {
			p.err = .Domain
			return 0
		}
		v = math.acosh(x)
	case "atanh":
		if x <= -1.0 || x >= 1.0 {
			p.err = .Domain
			return 0
		}
		v = math.atanh(x)
	case "floor":
		v = math.floor(x)
	case "ceil":
		v = math.ceil(x)
	case "round":
		v = math.round(x)
	case:
		p.err = .Syntax
		return 0
	}

	return finish_value(p, v)
}

parse_primary :: proc(p: ^Parser) -> f64 {
	t := peek(p)

	#partial switch t.kind {
	case .Number:
		advance(p)
		return t.value

	case .LParen:
		advance(p)
		v := parse_expression(p)
		if p.err != .None {
			return 0
		}
		if peek(p).kind != .RParen {
			p.err = .Syntax
			return 0
		}
		advance(p)
		return v

	case .Ident:
		advance(p)
		name := t.text
		switch name {
		case "pi":
			return math.PI
		case "e":
			return math.E
		case "tau":
			return math.TAU
		case "phi":
			return PHI
		case "ans":
			return p.ans
		}
		if is_function(name) {
			if peek(p).kind != .LParen {
				p.err = .Syntax
				return 0
			}
			advance(p)
			arg := parse_expression(p)
			if p.err != .None {
				return 0
			}
			if peek(p).kind != .RParen {
				p.err = .Syntax
				return 0
			}
			advance(p)
			return call_function(p, name, arg)
		}
		p.err = .Syntax
		return 0

	case:
		p.err = .Syntax
		return 0
	}
}

parse_postfix :: proc(p: ^Parser) -> f64 {
	v := parse_primary(p)
	if p.err != .None {
		return 0
	}
	for {
		t := peek(p)
		if t.kind == .Bang {
			advance(p)
			v = factorial(p, v)
			if p.err != .None {
				return 0
			}
		} else if t.kind == .Percent {
			advance(p)
			v = finish_value(p, v / 100.0)
			if p.err != .None {
				return 0
			}
		} else {
			break
		}
	}
	return v
}

parse_power :: proc(p: ^Parser) -> f64 {
	base := parse_postfix(p)
	if p.err != .None {
		return 0
	}
	if peek(p).kind == .Caret {
		advance(p)
		exponent := parse_unary(p)
		if p.err != .None {
			return 0
		}
		return apply_pow(p, base, exponent)
	}
	return base
}

parse_unary :: proc(p: ^Parser) -> f64 {
	t := peek(p)
	if t.kind == .Plus {
		advance(p)
		return parse_unary(p)
	}
	if t.kind == .Minus {
		advance(p)
		v := parse_unary(p)
		if p.err != .None {
			return 0
		}
		return -v
	}
	return parse_power(p)
}

parse_term :: proc(p: ^Parser) -> f64 {
	left := parse_unary(p)
	if p.err != .None {
		return 0
	}

	for {
		t := peek(p)
		if t.kind == .Star {
			advance(p)
			right := parse_unary(p)
			if p.err != .None {
				return 0
			}
			left = finish_value(p, left * right)
			if p.err != .None {
				return 0
			}
		} else if t.kind == .Slash {
			advance(p)
			right := parse_unary(p)
			if p.err != .None {
				return 0
			}
			if right == 0 {
				p.err = .Division_By_Zero
				return 0
			}
			left = finish_value(p, left / right)
			if p.err != .None {
				return 0
			}
		} else if t.kind == .Mod {
			advance(p)
			right := parse_unary(p)
			if p.err != .None {
				return 0
			}
			if right == 0 {
				p.err = .Division_By_Zero
				return 0
			}
			left = finish_value(p, math.mod(left, right))
			if p.err != .None {
				return 0
			}
		} else if t.kind == .LParen || t.kind == .Ident {
			// Implicit multiplication: number/constant/closing paren next to
			// a constant, function call, or opening parenthesis.
			right := parse_unary(p)
			if p.err != .None {
				return 0
			}
			left = finish_value(p, left * right)
			if p.err != .None {
				return 0
			}
		} else {
			break
		}
	}
	return left
}

parse_expression :: proc(p: ^Parser) -> f64 {
	left := parse_term(p)
	if p.err != .None {
		return 0
	}

	for {
		t := peek(p)
		if t.kind == .Plus {
			advance(p)
			right := parse_term(p)
			if p.err != .None {
				return 0
			}
			left = finish_value(p, left + right)
			if p.err != .None {
				return 0
			}
		} else if t.kind == .Minus {
			advance(p)
			right := parse_term(p)
			if p.err != .None {
				return 0
			}
			left = finish_value(p, left - right)
			if p.err != .None {
				return 0
			}
		} else {
			break
		}
	}
	return left
}

evaluate :: proc(expr: string, ans: f64, deg: bool) -> (f64, Error_Kind) {
	tokens, tok_err := tokenize(expr)
	if tok_err != .None {
		return 0, tok_err
	}
	defer delete(tokens)

	p := Parser{
		tokens = tokens[:],
		pos    = 0,
		ans    = ans,
		deg    = deg,
		err    = .None,
	}

	value := parse_expression(&p)
	if p.err != .None {
		return 0, p.err
	}
	if peek(&p).kind != .End {
		return 0, .Syntax
	}
	return normalize_zero(value), .None
}

format_number :: proc(v: f64) -> string {
	if v == 0 {
		return "0"
	}
	return fmt.aprintf("%.17g", v)
}

handle_directive :: proc(body: string, deg: ^bool, ans: ^f64) {
	text := strings.trim_space(body)
	if text == "deg" {
		deg^ = true
		return
	}
	if text == "rad" {
		deg^ = false
		return
	}
	if strings.has_prefix(text, "ans") {
		rest := strings.trim_space(text[3:])
		if len(rest) > 0 {
			v, ok := strconv.parse_f64(rest)
			if ok && !math.is_inf(v) && !math.is_nan(v) {
				ans^ = normalize_zero(v)
			}
		}
	}
}

process_stdin :: proc(deg: bool, ans: f64) {
	cur_deg := deg
	cur_ans := ans
	data, err := os.read_entire_file(os.stdin, context.allocator)
	if err != nil {
		return
	}
	defer delete(data)

	text := string(data)
	start := 0
	for i := 0; i <= len(text); i += 1 {
		if i == len(text) || text[i] == '\n' {
			line := text[start:i]
			start = i + 1
			line = strings.trim_right(line, "\r")
			trimmed := strings.trim_space(line)

			if len(trimmed) == 0 {
				break
			}

			if trimmed[0] == '#' {
				handle_directive(trimmed[1:], &cur_deg, &cur_ans)
			} else {
				value, kind := evaluate(trimmed, cur_ans, cur_deg)
				if kind == .None {
					fmt.println(format_number(value))
					cur_ans = value
				} else {
					fmt.printfln("Error: %s", error_message(kind))
				}
			}

			if i == len(text) {
				break
			}
		}
	}
}

print_usage :: proc() {
	fmt.println("Usage: calc [--deg|--rad] [--ans <number>] <expression>")
	fmt.println("       calc [--deg|--rad] [--ans <number>]   (read expressions from stdin)")
}

main :: proc() {
	deg := false
	ans := 0.0
	expr_parts := make([dynamic]string)
	defer delete(expr_parts)

	args := os.args
	for i := 1; i < len(args); i += 1 {
		arg := args[i]
		switch arg {
		case "--deg":
			deg = true
		case "--rad":
			deg = false
		case "--ans":
			i += 1
			if i >= len(args) {
				fmt.eprintfln("Error: syntax")
				os.exit(1)
			}
			v, ok := strconv.parse_f64(args[i])
			if !ok {
				fmt.eprintfln("Error: syntax")
				os.exit(1)
			}
			if math.is_inf(v) || math.is_nan(v) {
				fmt.eprintfln("Error: overflow")
				os.exit(1)
			}
			ans = normalize_zero(v)
		case "--help", "-h":
			print_usage()
			return
		case:
			append(&expr_parts, arg)
		}
	}

	if len(expr_parts) == 0 {
		process_stdin(deg, ans)
		return
	}

	expr := expr_parts[0]
	if len(expr_parts) > 1 {
		expr = strings.join(expr_parts[:], " ")
	}

	value, kind := evaluate(expr, ans, deg)
	if kind != .None {
		fmt.eprintfln("Error: %s", error_message(kind))
		os.exit(1)
	}
	fmt.println(format_number(value))
}
