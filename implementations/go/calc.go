// Command calc is the Polycalc engineering calculator, implemented in Go
// using only the standard library. It supports single-expression evaluation
// via command-line arguments and a line-oriented stdin session mode.
package main

import (
	"bufio"
	"errors"
	"fmt"
	"math"
	"os"
	"strconv"
	"strings"
)

var (
	errSyntax   = errors.New("syntax")
	errDivZero  = errors.New("division by zero")
	errDomain   = errors.New("domain")
	errOverflow = errors.New("overflow")
)

const (
	degToRad = math.Pi / 180
	radToDeg = 180 / math.Pi
)

var constants = map[string]float64{
	"pi":  math.Pi,
	"e":   math.E,
	"tau": 2 * math.Pi,
	"phi": (1 + math.Sqrt(5)) / 2,
}

var functions = map[string]bool{
	"sqrt": true, "cbrt": true, "abs": true,
	"ln": true, "log": true, "log2": true, "exp": true,
	"sin": true, "cos": true, "tan": true,
	"asin": true, "acos": true, "atan": true,
	"sinh": true, "cosh": true, "tanh": true,
	"asinh": true, "acosh": true, "atanh": true,
	"floor": true, "ceil": true, "round": true,
}

// ---------------------------------------------------------------------------
// Tokenizer
// ---------------------------------------------------------------------------

type tokenKind int

const (
	tokNumber tokenKind = iota
	tokIdent
	tokOp
	tokLParen
	tokRParen
	tokBang
	tokPercent
	tokEOF
)

type token struct {
	kind tokenKind
	text string
}

func isDigit(b byte) bool {
	return b >= '0' && b <= '9'
}

func isIdentStart(b byte) bool {
	return b == '_' || (b >= 'a' && b <= 'z') || (b >= 'A' && b <= 'Z')
}

func isIdentPart(b byte) bool {
	return isIdentStart(b) || isDigit(b)
}

func isSpace(b byte) bool {
	return b == ' ' || b == '\t' || b == '\r' || b == '\n' || b == '\f' || b == '\v'
}

func tokenize(src string) ([]token, error) {
	tokens := make([]token, 0, 16)
	i, n := 0, len(src)
	for i < n {
		ch := src[i]
		switch {
		case isSpace(ch):
			i++
		case isDigit(ch) || (ch == '.' && i+1 < n && isDigit(src[i+1])):
			start := i
			for i < n && isDigit(src[i]) {
				i++
			}
			if i < n && src[i] == '.' {
				i++
				for i < n && isDigit(src[i]) {
					i++
				}
			}
			// e/E starts an exponent only when followed by an optional sign
			// and at least one digit. Otherwise the number ends before the
			// e, which is then the constant e via implicit multiplication.
			if i < n && (src[i] == 'e' || src[i] == 'E') {
				j := i + 1
				if j < n && (src[j] == '+' || src[j] == '-') {
					j++
				}
				if j < n && isDigit(src[j]) {
					i = j + 1
					for i < n && isDigit(src[i]) {
						i++
					}
				}
			}
			tokens = append(tokens, token{tokNumber, src[start:i]})
		case isIdentStart(ch):
			start := i
			for i < n && isIdentPart(src[i]) {
				i++
			}
			tokens = append(tokens, token{tokIdent, src[start:i]})
		case ch == '+' || ch == '-' || ch == '*' || ch == '/' || ch == '^':
			tokens = append(tokens, token{tokOp, string(ch)})
			i++
		case ch == '(':
			tokens = append(tokens, token{tokLParen, "("})
			i++
		case ch == ')':
			tokens = append(tokens, token{tokRParen, ")"})
			i++
		case ch == '!':
			tokens = append(tokens, token{tokBang, "!"})
			i++
		case ch == '%':
			tokens = append(tokens, token{tokPercent, "%"})
			i++
		default:
			return nil, errSyntax
		}
	}
	tokens = append(tokens, token{tokEOF, ""})
	return tokens, nil
}

// ---------------------------------------------------------------------------
// Parser / evaluator
// ---------------------------------------------------------------------------

type parser struct {
	tokens []token
	pos    int
	ans    float64
	deg    bool
}

func (p *parser) peek() token {
	return p.tokens[p.pos]
}

func (p *parser) advance() token {
	tok := p.tokens[p.pos]
	p.pos++
	return tok
}

// finite rejects NaN and infinities as overflow and normalizes negative zero.
func finite(v float64) (float64, error) {
	if math.IsNaN(v) || math.IsInf(v, 0) {
		return 0, errOverflow
	}
	if v == 0 {
		return 0, nil
	}
	return v, nil
}

func (p *parser) parse() (float64, error) {
	if p.peek().kind == tokEOF {
		return 0, errSyntax
	}
	value, err := p.parseAdd()
	if err != nil {
		return 0, err
	}
	if p.peek().kind != tokEOF {
		return 0, errSyntax
	}
	return finite(value)
}

func (p *parser) parseAdd() (float64, error) {
	value, err := p.parseMul()
	if err != nil {
		return 0, err
	}
	for {
		tok := p.peek()
		if tok.kind != tokOp || (tok.text != "+" && tok.text != "-") {
			break
		}
		p.advance()
		rhs, err := p.parseMul()
		if err != nil {
			return 0, err
		}
		if tok.text == "+" {
			value, err = finite(value + rhs)
		} else {
			value, err = finite(value - rhs)
		}
		if err != nil {
			return 0, err
		}
	}
	return value, nil
}

func (p *parser) parseMul() (float64, error) {
	value, err := p.parseUnary()
	if err != nil {
		return 0, err
	}
	for {
		tok := p.peek()
		switch {
		case tok.kind == tokOp && (tok.text == "*" || tok.text == "/"):
			p.advance()
			rhs, err := p.parseUnary()
			if err != nil {
				return 0, err
			}
			if tok.text == "*" {
				value, err = finite(value * rhs)
			} else {
				if rhs == 0 {
					return 0, errDivZero
				}
				value, err = finite(value / rhs)
			}
			if err != nil {
				return 0, err
			}
		case tok.kind == tokIdent && tok.text == "mod":
			p.advance()
			rhs, err := p.parseUnary()
			if err != nil {
				return 0, err
			}
			if rhs == 0 {
				return 0, errDivZero
			}
			value, err = finite(math.Mod(value, rhs))
			if err != nil {
				return 0, err
			}
		case tok.kind == tokLParen || (tok.kind == tokIdent && tok.text != "mod"):
			// Implicit multiplication: number/constant/closing paren
			// followed by a constant, function, or opening paren.
			rhs, err := p.parseUnary()
			if err != nil {
				return 0, err
			}
			value, err = finite(value * rhs)
			if err != nil {
				return 0, err
			}
		default:
			return value, nil
		}
	}
}

func (p *parser) parseUnary() (float64, error) {
	tok := p.peek()
	if tok.kind == tokOp && (tok.text == "+" || tok.text == "-") {
		p.advance()
		value, err := p.parseUnary()
		if err != nil {
			return 0, err
		}
		if tok.text == "-" {
			return finite(-value)
		}
		return value, nil
	}
	return p.parsePower()
}

func (p *parser) parsePower() (float64, error) {
	base, err := p.parsePostfix()
	if err != nil {
		return 0, err
	}
	tok := p.peek()
	if tok.kind == tokOp && tok.text == "^" {
		p.advance()
		exponent, err := p.parseUnary()
		if err != nil {
			return 0, err
		}
		return power(base, exponent)
	}
	return base, nil
}

func (p *parser) parsePostfix() (float64, error) {
	value, err := p.parsePrimary()
	if err != nil {
		return 0, err
	}
	for {
		tok := p.peek()
		switch tok.kind {
		case tokBang:
			p.advance()
			value, err = factorial(value)
			if err != nil {
				return 0, err
			}
		case tokPercent:
			p.advance()
			value, err = finite(value / 100)
			if err != nil {
				return 0, err
			}
		default:
			return value, nil
		}
	}
}

func (p *parser) parsePrimary() (float64, error) {
	tok := p.peek()
	switch tok.kind {
	case tokNumber:
		p.advance()
		v, err := strconv.ParseFloat(tok.text, 64)
		if err != nil {
			if math.IsInf(v, 0) {
				return 0, errOverflow
			}
			return 0, errSyntax
		}
		return finite(v)
	case tokLParen:
		p.advance()
		value, err := p.parseAdd()
		if err != nil {
			return 0, err
		}
		if p.peek().kind != tokRParen {
			return 0, errSyntax
		}
		p.advance()
		return value, nil
	case tokIdent:
		name := tok.text
		if v, ok := constants[name]; ok {
			p.advance()
			return v, nil
		}
		switch {
		case name == "ans":
			p.advance()
			return finite(p.ans)
		case functions[name]:
			p.advance()
			if p.peek().kind != tokLParen {
				return 0, errSyntax
			}
			p.advance()
			arg, err := p.parseAdd()
			if err != nil {
				return 0, err
			}
			if p.peek().kind != tokRParen {
				return 0, errSyntax
			}
			p.advance()
			return p.call(name, arg)
		default:
			return 0, errSyntax
		}
	}
	return 0, errSyntax
}

func (p *parser) toRadians(x float64) float64 {
	if p.deg {
		return x * degToRad
	}
	return x
}

func (p *parser) fromRadians(x float64) float64 {
	if p.deg {
		return x * radToDeg
	}
	return x
}

func (p *parser) call(name string, x float64) (float64, error) {
	switch name {
	case "sqrt":
		if x < 0 {
			return 0, errDomain
		}
		return finite(math.Sqrt(x))
	case "cbrt":
		return finite(math.Cbrt(x))
	case "abs":
		return finite(math.Abs(x))
	case "ln":
		if x <= 0 {
			return 0, errDomain
		}
		return finite(math.Log(x))
	case "log":
		if x <= 0 {
			return 0, errDomain
		}
		return finite(math.Log10(x))
	case "log2":
		if x <= 0 {
			return 0, errDomain
		}
		return finite(math.Log2(x))
	case "exp":
		return finite(math.Exp(x))
	case "sin":
		return finite(math.Sin(p.toRadians(x)))
	case "cos":
		return finite(math.Cos(p.toRadians(x)))
	case "tan":
		return finite(math.Tan(p.toRadians(x)))
	case "asin":
		if x < -1 || x > 1 {
			return 0, errDomain
		}
		return finite(p.fromRadians(math.Asin(x)))
	case "acos":
		if x < -1 || x > 1 {
			return 0, errDomain
		}
		return finite(p.fromRadians(math.Acos(x)))
	case "atan":
		return finite(p.fromRadians(math.Atan(x)))
	case "sinh":
		return finite(math.Sinh(x))
	case "cosh":
		return finite(math.Cosh(x))
	case "tanh":
		return finite(math.Tanh(x))
	case "asinh":
		return finite(math.Asinh(x))
	case "acosh":
		if x < 1 {
			return 0, errDomain
		}
		return finite(math.Acosh(x))
	case "atanh":
		if x <= -1 || x >= 1 {
			return 0, errDomain
		}
		return finite(math.Atanh(x))
	case "floor":
		return finite(math.Floor(x))
	case "ceil":
		return finite(math.Ceil(x))
	case "round":
		return finite(math.Round(x))
	}
	return 0, errSyntax
}

func power(base, exponent float64) (float64, error) {
	if exponent == 0 {
		// Includes 0^0 = 1 per spec.
		return 1, nil
	}
	if base == 0 {
		if exponent < 0 {
			return 0, errDomain
		}
		return 0, nil
	}
	if base < 0 {
		if math.Trunc(exponent) != exponent {
			return 0, errDomain
		}
		if math.Mod(exponent, 2) != 0 {
			return finite(-math.Pow(-base, exponent))
		}
		return finite(math.Pow(-base, exponent))
	}
	return finite(math.Pow(base, exponent))
}

func factorial(x float64) (float64, error) {
	if math.IsNaN(x) || math.IsInf(x, 0) {
		return 0, errOverflow
	}
	if x < 0 || math.Floor(x) != x {
		return 0, errDomain
	}
	if x > 170 {
		return 0, errOverflow
	}
	result := 1.0
	for i := 2; i <= int(x); i++ {
		result *= float64(i)
	}
	return finite(result)
}

func evaluate(expr string, ans float64, deg bool) (float64, error) {
	tokens, err := tokenize(expr)
	if err != nil {
		return 0, err
	}
	p := &parser{tokens: tokens, ans: ans, deg: deg}
	return p.parse()
}

// ---------------------------------------------------------------------------
// Formatting and CLI
// ---------------------------------------------------------------------------

func formatNumber(v float64) string {
	if v == 0 {
		return "0"
	}
	return strconv.FormatFloat(v, 'g', -1, 64)
}

func runStdin(deg bool, ans float64) int {
	scanner := bufio.NewScanner(os.Stdin)
	scanner.Buffer(make([]byte, 0, 64*1024), 1024*1024)
	out := bufio.NewWriter(os.Stdout)
	defer out.Flush()

	for scanner.Scan() {
		line := strings.TrimSpace(scanner.Text())
		if line == "" {
			break
		}
		if strings.HasPrefix(line, "#") {
			fields := strings.Fields(line)
			switch strings.ToLower(fields[0]) {
			case "#deg":
				deg = true
			case "#rad":
				deg = false
			case "#ans":
				if len(fields) >= 2 {
					if v, err := strconv.ParseFloat(fields[1], 64); err == nil {
						ans = v
					}
				}
			}
			continue
		}
		result, err := evaluate(line, ans, deg)
		if err != nil {
			fmt.Fprintf(out, "Error: %s\n", err)
		} else {
			fmt.Fprintln(out, formatNumber(result))
			ans = result
		}
		out.Flush()
	}
	return 0
}

func run(args []string) int {
	deg := false
	ans := 0.0
	var positional []string

	for i := 0; i < len(args); i++ {
		arg := args[i]
		switch arg {
		case "--deg":
			deg = true
		case "--rad":
			deg = false
		case "--ans":
			if i+1 >= len(args) {
				fmt.Fprintln(os.Stderr, "Error: syntax")
				return 1
			}
			i++
			v, err := strconv.ParseFloat(args[i], 64)
			if err != nil {
				if math.IsInf(v, 0) {
					fmt.Fprintln(os.Stderr, "Error: overflow")
				} else {
					fmt.Fprintln(os.Stderr, "Error: syntax")
				}
				return 1
			}
			ans = v
		case "--help", "-h":
			fmt.Println("Usage: calc [--deg|--rad] [--ans N] <expr>")
			return 0
		default:
			positional = append(positional, arg)
		}
	}

	if len(positional) == 0 {
		return runStdin(deg, ans)
	}

	result, err := evaluate(strings.Join(positional, " "), ans, deg)
	if err != nil {
		fmt.Fprintf(os.Stderr, "Error: %s\n", err)
		return 1
	}
	fmt.Println(formatNumber(result))
	return 0
}

func main() {
	os.Exit(run(os.Args[1:]))
}
