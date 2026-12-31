# Polycalc engineering calculator - Imba implementation.
# Hand-written tokenizer and recursive-descent parser; compiles to plain Node.js JS.

const FUNCTIONS = [
	'sqrt', 'cbrt', 'abs', 'ln', 'log', 'log2', 'exp',
	'sin', 'cos', 'tan', 'asin', 'acos', 'atan',
	'sinh', 'cosh', 'tanh', 'asinh', 'acosh', 'atanh',
	'floor', 'ceil', 'round'
]

def fail(kind)
	throw {kind: kind}

def checkFinite(v)
	if not Number.isFinite(v)
		fail('overflow')
	return v

def isDigit(ch)
	return ch >= '0' and ch <= '9'

def isIdentStart(ch)
	return (ch >= 'a' and ch <= 'z') or (ch >= 'A' and ch <= 'Z') or ch == '_'

def isIdentPart(ch)
	return isIdentStart(ch) or isDigit(ch)

def isSpace(ch)
	return ch == ' ' or ch == '\t' or ch == '\r' or ch == '\n' or ch == '\f' or ch == '\v'

def isFunctionName(name)
	return FUNCTIONS.indexOf(name) != -1

def isConstantName(name)
	return name == 'pi' or name == 'e' or name == 'tau' or name == 'phi' or name == 'ans'

def constantValue(name, ans)
	if name == 'pi'
		return Math.PI
	if name == 'e'
		return Math.E
	if name == 'tau'
		return 2 * Math.PI
	if name == 'phi'
		return (1 + Math.sqrt(5)) / 2
	return ans

# ---------------------------------------------------------------------------
# Tokenizer
# ---------------------------------------------------------------------------

def tokenize(src)
	let tokens = []
	let n = src.length
	let i = 0
	while i < n
		let ch = src[i]
		if isSpace(ch)
			i++
			continue

		if isDigit(ch) or (ch == '.' and i + 1 < n and isDigit(src[i + 1]))
			let start = i
			while i < n and isDigit(src[i])
				i++
			if i < n and src[i] == '.'
				i++
				while i < n and isDigit(src[i])
					i++
			if i < n and (src[i] == 'e' or src[i] == 'E')
				let j = i + 1
				if j < n and (src[j] == '+' or src[j] == '-')
					j++
				if j < n and isDigit(src[j])
					i = j + 1
					while i < n and isDigit(src[i])
						i++
			let text = src.slice(start, i)
			let num = Number(text)
			checkFinite(num)
			tokens.push({type: 'num', value: num})
			continue

		if isIdentStart(ch)
			let start = i
			i++
			while i < n and isIdentPart(src[i])
				i++
			tokens.push({type: 'ident', value: src.slice(start, i)})
			continue

		if ch == '+' or ch == '-' or ch == '*' or ch == '/' or ch == '^' or ch == '!' or ch == '%' or ch == '(' or ch == ')'
			tokens.push({type: ch, value: ch})
			i++
			continue

		fail('syntax')
	tokens.push({type: 'eof', value: ''})
	return tokens

# ---------------------------------------------------------------------------
# Math helpers
# ---------------------------------------------------------------------------

def factorial(x)
	if not Number.isFinite(x)
		fail('overflow')
	if x < 0 or not Number.isInteger(x)
		fail('domain')
	if x > 170
		fail('overflow')
	let result = 1
	let k = 2
	while k <= x
		result = result * k
		k++
	return checkFinite(result)

def power(base, exponent)
	if base == 0 and exponent < 0
		fail('domain')
	if base < 0 and not Number.isInteger(exponent)
		fail('domain')
	return checkFinite(Math.pow(base, exponent))

def callFunction(name, x, deg)
	let r = 0
	if name == 'sqrt'
		if x < 0
			fail('domain')
		r = Math.sqrt(x)
	else if name == 'cbrt'
		r = Math.cbrt(x)
	else if name == 'abs'
		r = Math.abs(x)
	else if name == 'ln'
		if x <= 0
			fail('domain')
		r = Math.log(x)
	else if name == 'log'
		if x <= 0
			fail('domain')
		r = Math.log10(x)
	else if name == 'log2'
		if x <= 0
			fail('domain')
		r = Math.log2(x)
	else if name == 'exp'
		r = Math.exp(x)
	else if name == 'sin'
		let rad = deg ? x * (Math.PI / 180) : x
		r = Math.sin(rad)
	else if name == 'cos'
		let rad = deg ? x * (Math.PI / 180) : x
		r = Math.cos(rad)
	else if name == 'tan'
		let rad = deg ? x * (Math.PI / 180) : x
		r = Math.tan(rad)
	else if name == 'asin'
		if x < -1 or x > 1
			fail('domain')
		r = Math.asin(x)
		if deg
			r = r * (180 / Math.PI)
	else if name == 'acos'
		if x < -1 or x > 1
			fail('domain')
		r = Math.acos(x)
		if deg
			r = r * (180 / Math.PI)
	else if name == 'atan'
		r = Math.atan(x)
		if deg
			r = r * (180 / Math.PI)
	else if name == 'sinh'
		r = Math.sinh(x)
	else if name == 'cosh'
		r = Math.cosh(x)
	else if name == 'tanh'
		r = Math.tanh(x)
	else if name == 'asinh'
		r = Math.asinh(x)
	else if name == 'acosh'
		if x < 1
			fail('domain')
		r = Math.acosh(x)
	else if name == 'atanh'
		if x <= -1 or x >= 1
			fail('domain')
		r = Math.atanh(x)
	else if name == 'floor'
		r = Math.floor(x)
	else if name == 'ceil'
		r = Math.ceil(x)
	else if name == 'round'
		r = x >= 0 ? Math.floor(x + 0.5) : Math.ceil(x - 0.5)
	else
		fail('syntax')
	return checkFinite(r)

# ---------------------------------------------------------------------------
# Recursive-descent parser (state object p)
# ---------------------------------------------------------------------------

def peek(p)
	return p.tokens[p.pos]

def advance(p)
	let tok = p.tokens[p.pos]
	if p.pos < p.tokens.length - 1
		p.pos++
	return tok

def parseAdd(p)
	let value = parseMul(p)
	while true
		let tok = peek(p)
		if tok.type == '+' or tok.type == '-'
			advance(p)
			let rhs = parseMul(p)
			if tok.type == '+'
				value = checkFinite(value + rhs)
			else
				value = checkFinite(value - rhs)
		else
			break
	return value

def parseMul(p)
	let value = parseUnary(p)
	while true
		let tok = peek(p)
		if tok.type == '*'
			advance(p)
			let rhs = parseUnary(p)
			value = checkFinite(value * rhs)
		else if tok.type == '/'
			advance(p)
			let rhs = parseUnary(p)
			if rhs == 0
				fail('division by zero')
			value = checkFinite(value / rhs)
		else if tok.type == 'ident' and tok.value == 'mod'
			advance(p)
			let rhs = parseUnary(p)
			if rhs == 0
				fail('division by zero')
			value = checkFinite(value % rhs)
		else if tok.type == '(' or (tok.type == 'ident' and tok.value != 'mod')
			let rhs = parseUnary(p)
			value = checkFinite(value * rhs)
		else
			break
	return value

def parseUnary(p)
	let tok = peek(p)
	if tok.type == '+' or tok.type == '-'
		advance(p)
		let value = parseUnary(p)
		if tok.type == '-'
			return checkFinite(-value)
		return value
	return parsePower(p)

def parsePower(p)
	let base = parsePostfix(p)
	let tok = peek(p)
	if tok.type == '^'
		advance(p)
		let exponent = parseUnary(p)
		return power(base, exponent)
	return base

def parsePostfix(p)
	let value = parsePrimary(p)
	while true
		let tok = peek(p)
		if tok.type == '!'
			advance(p)
			value = factorial(value)
		else if tok.type == '%'
			advance(p)
			value = checkFinite(value / 100)
		else
			break
	return value

def parsePrimary(p)
	let tok = peek(p)
	if tok.type == 'num'
		advance(p)
		return tok.value
	if tok.type == '('
		advance(p)
		let value = parseAdd(p)
		if peek(p).type != ')'
			fail('syntax')
		advance(p)
		return value
	if tok.type == 'ident'
		let name = tok.value
		if name == 'ans'
			advance(p)
			return checkFinite(p.ans)
		if isConstantName(name)
			advance(p)
			return constantValue(name, p.ans)
		if isFunctionName(name)
			advance(p)
			if peek(p).type != '('
				fail('syntax')
			advance(p)
			let arg = parseAdd(p)
			if peek(p).type != ')'
				fail('syntax')
			advance(p)
			return callFunction(name, arg, p.deg)
		fail('syntax')
	fail('syntax')

def evaluate(expr, ans, deg)
	let tokens = tokenize(expr)
	let p = {tokens: tokens, pos: 0, ans: ans, deg: deg}
	if peek(p).type == 'eof'
		fail('syntax')
	let value = parseAdd(p)
	if peek(p).type != 'eof'
		fail('syntax')
	return checkFinite(value)

def formatNumber(value)
	if value == 0
		return '0'
	return String(value)

def parseAnsValue(text)
	let v = Number(text)
	if Number.isNaN(v)
		fail('syntax')
	if not Number.isFinite(v)
		fail('overflow')
	return v

def runStdin(deg, ans)
	let input = ''
	try
		input = require('fs').readFileSync(0, 'utf8')
	catch e
		input = ''
	let lines = input.split('\n')
	let out = []
	let i = 0
	while i < lines.length
		let line = lines[i].trim()
		if line == ''
			break
		if line[0] == '#'
			let spaceIdx = line.indexOf(' ')
			let cmd = line
			let rest = ''
			if spaceIdx >= 0
				cmd = line.slice(0, spaceIdx)
				rest = line.slice(spaceIdx).trim()
			cmd = cmd.toLowerCase()
			if cmd == '#deg'
				deg = true
			else if cmd == '#rad'
				deg = false
			else if cmd == '#ans' and rest != ''
				try
					ans = parseAnsValue(rest)
				catch e
					let ignored = 0
		else
			try
				let value = evaluate(line, ans, deg)
				out.push(formatNumber(value))
				ans = value
			catch err
				let kind = (err and err.kind) ? err.kind : 'syntax'
				out.push('Error: ' + kind)
		i++
	if out.length > 0
		process.stdout.write(out.join('\n') + '\n')

def main()
	let args = process.argv.slice(2)
	let deg = false
	let ans = 0
	let positional = []
	let i = 0
	while i < args.length
		let arg = args[i]
		if arg == '--deg'
			deg = true
		else if arg == '--rad'
			deg = false
		else if arg == '--ans'
			if i + 1 >= args.length
				fail('syntax')
			i++
			ans = parseAnsValue(args[i])
		else if arg == '--help' or arg == '-h'
			process.stdout.write('Usage: node calc.js [--deg|--rad] [--ans N] <expr>\n')
			process.exitCode = 0
			return
		else
			positional.push(arg)
		i++

	if positional.length == 0
		runStdin(deg, ans)
		process.exitCode = 0
		return

	let expr = positional.join(' ')
	let result = evaluate(expr, ans, deg)
	process.stdout.write(formatNumber(result) + '\n')
	process.exitCode = 0

try
	main()
catch err
	let kind = (err and err.kind) ? err.kind : 'syntax'
	process.stderr.write('Error: ' + kind + '\n')
	process.exitCode = 1
