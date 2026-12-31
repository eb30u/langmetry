import java.io.BufferedReader
import java.io.IOException
import java.io.InputStreamReader
import kotlin.math.abs
import kotlin.math.acos
import kotlin.math.asin
import kotlin.math.atan
import kotlin.math.cbrt
import kotlin.math.ceil
import kotlin.math.cos
import kotlin.math.cosh
import kotlin.math.exp
import kotlin.math.floor
import kotlin.math.ln
import kotlin.math.log10
import kotlin.math.log2
import kotlin.math.pow
import kotlin.math.sin
import kotlin.math.sinh
import kotlin.math.sqrt
import kotlin.math.tan
import kotlin.math.tanh
import kotlin.system.exitProcess

/** Polycalc engineering calculator - stdlib-only Kotlin implementation. */
private class CalcError(val kind: String) : RuntimeException(kind)

private fun fail(kind: String): Nothing = throw CalcError(kind)

/** Rejects non-finite values as overflow and normalizes negative zero. */
private fun finite(x: Double): Double {
    if (!x.isFinite()) fail("overflow")
    return if (x == 0.0) 0.0 else x
}

// ---------------------------------------------------------------------------
// Tokenizer
// ---------------------------------------------------------------------------

private enum class Kind { NUMBER, IDENT, OP, LPAREN, RPAREN, BANG, PERCENT, EOF }

private data class Token(val kind: Kind, val value: String)

private fun isDigit(ch: Char): Boolean = ch in '0'..'9'

private fun isIdentStart(ch: Char): Boolean = ch.isLetter() || ch == '_'

private fun isIdentPart(ch: Char): Boolean = ch.isLetterOrDigit() || ch == '_'

private fun tokenize(src: String): List<Token> {
    val tokens = ArrayList<Token>()
    var i = 0
    val n = src.length
    while (i < n) {
        val ch = src[i]
        when {
            ch.isWhitespace() -> i++
            isDigit(ch) || (ch == '.' && i + 1 < n && isDigit(src[i + 1])) -> {
                val start = i
                while (i < n && isDigit(src[i])) i++
                if (i < n && src[i] == '.') {
                    i++
                    while (i < n && isDigit(src[i])) i++
                }
                // An exponent begins only when e/E is followed by an optional
                // sign and at least one digit; otherwise the e stays the constant.
                if (i < n && (src[i] == 'e' || src[i] == 'E')) {
                    var j = i + 1
                    if (j < n && (src[j] == '+' || src[j] == '-')) j++
                    if (j < n && isDigit(src[j])) {
                        i = j + 1
                        while (i < n && isDigit(src[i])) i++
                    }
                }
                tokens.add(Token(Kind.NUMBER, src.substring(start, i)))
            }
            isIdentStart(ch) -> {
                val start = i
                while (i < n && isIdentPart(src[i])) i++
                tokens.add(Token(Kind.IDENT, src.substring(start, i)))
            }
            ch == '+' || ch == '-' || ch == '*' || ch == '/' || ch == '^' -> {
                tokens.add(Token(Kind.OP, ch.toString()))
                i++
            }
            ch == '(' -> {
                tokens.add(Token(Kind.LPAREN, "("))
                i++
            }
            ch == ')' -> {
                tokens.add(Token(Kind.RPAREN, ")"))
                i++
            }
            ch == '!' -> {
                tokens.add(Token(Kind.BANG, "!"))
                i++
            }
            ch == '%' -> {
                tokens.add(Token(Kind.PERCENT, "%"))
                i++
            }
            else -> fail("syntax")
        }
    }
    tokens.add(Token(Kind.EOF, ""))
    return tokens
}

// ---------------------------------------------------------------------------
// Math helpers
// ---------------------------------------------------------------------------

private val CONSTANTS: Map<String, Double> = mapOf(
    "pi" to Math.PI,
    "e" to Math.E,
    "tau" to 2.0 * Math.PI,
    "phi" to (1.0 + sqrt(5.0)) / 2.0,
)

private val FUNCTION_NAMES: Set<String> = setOf(
    "sqrt", "cbrt", "abs", "ln", "log", "log2", "exp",
    "sin", "cos", "tan", "asin", "acos", "atan",
    "sinh", "cosh", "tanh", "asinh", "acosh", "atanh",
    "floor", "ceil", "round",
)

private fun factorial(x: Double): Double {
    if (!x.isFinite()) fail("overflow")
    if (x < 0 || x != floor(x)) fail("domain")
    if (x > 170) fail("overflow")
    var result = 1.0
    val n = x.toInt()
    for (k in 2..n) result *= k
    return finite(result)
}

private fun power(base: Double, exponent: Double): Double {
    if (base == 0.0 && exponent < 0) fail("domain")
    if (base < 0 && exponent != floor(exponent)) fail("domain")
    val result = base.pow(exponent)
    if (result.isNaN()) fail("domain")
    return finite(result)
}

private fun asinhValue(x: Double): Double {
    val ax = abs(x)
    val magnitude = if (ax > 1e150) ln(2.0) + ln(ax) else ln(ax + sqrt(ax * ax + 1.0))
    return if (x < 0) -magnitude else magnitude
}

private fun acoshValue(x: Double): Double =
    if (x > 1e150) ln(2.0) + ln(x) else ln(x + sqrt(x * x - 1.0))

// ---------------------------------------------------------------------------
// Parser / evaluator
// ---------------------------------------------------------------------------

private class Parser(
    private val tokens: List<Token>,
    private val ans: Double,
    private val deg: Boolean,
) {
    private var pos = 0

    private fun peek(): Token = tokens[pos]

    private fun advance(): Token = tokens[pos++]

    private fun peekOp(op: String): Boolean {
        val tok = peek()
        return tok.kind == Kind.OP && tok.value == op
    }

    fun parse(): Double {
        if (peek().kind == Kind.EOF) fail("syntax")
        val value = parseAdd()
        if (peek().kind != Kind.EOF) fail("syntax")
        return finite(value)
    }

    private fun parseAdd(): Double {
        var value = parseMul()
        while (peekOp("+") || peekOp("-")) {
            val op = advance().value
            val rhs = parseMul()
            value = finite(if (op == "+") value + rhs else value - rhs)
        }
        return value
    }

    private fun parseMul(): Double {
        var value = parseUnary()
        while (true) {
            val tok = peek()
            when {
                tok.kind == Kind.OP && (tok.value == "*" || tok.value == "/") -> {
                    val op = advance().value
                    val rhs = parseUnary()
                    if (op == "*") {
                        value = finite(value * rhs)
                    } else {
                        if (rhs == 0.0) fail("division by zero")
                        value = finite(value / rhs)
                    }
                }
                tok.kind == Kind.IDENT && tok.value == "mod" -> {
                    advance()
                    val rhs = parseUnary()
                    if (rhs == 0.0) fail("division by zero")
                    // Kotlin's Double % is fmod: the result has the sign of the dividend.
                    value = finite(value % rhs)
                }
                tok.kind == Kind.LPAREN || (tok.kind == Kind.IDENT && tok.value != "mod") -> {
                    // Implicit multiplication: 2pi, 2(3+4), (1+2)(3+4), 2sin(x).
                    val rhs = parseUnary()
                    value = finite(value * rhs)
                }
                else -> return value
            }
        }
    }

    private fun parseUnary(): Double {
        val tok = peek()
        if (tok.kind == Kind.OP && (tok.value == "+" || tok.value == "-")) {
            advance()
            val value = parseUnary()
            return if (tok.value == "-") finite(-value) else value
        }
        return parsePower()
    }

    private fun parsePower(): Double {
        val base = parsePostfix()
        if (peekOp("^")) {
            advance()
            val exponent = parseUnary()
            return power(base, exponent)
        }
        return base
    }

    private fun parsePostfix(): Double {
        var value = parsePrimary()
        while (true) {
            val tok = peek()
            value = when (tok.kind) {
                Kind.BANG -> {
                    advance()
                    factorial(value)
                }
                Kind.PERCENT -> {
                    advance()
                    finite(value / 100.0)
                }
                else -> return value
            }
        }
    }

    private fun parsePrimary(): Double {
        val tok = peek()
        return when (tok.kind) {
            Kind.NUMBER -> {
                advance()
                val parsed = tok.value.toDoubleOrNull() ?: fail("syntax")
                finite(parsed)
            }
            Kind.LPAREN -> {
                advance()
                val value = parseAdd()
                if (peek().kind != Kind.RPAREN) fail("syntax")
                advance()
                value
            }
            Kind.IDENT -> parseIdentifier(tok.value)
            else -> fail("syntax")
        }
    }

    private fun parseIdentifier(name: String): Double {
        when {
            name == "ans" -> {
                advance()
                return finite(ans)
            }
            name in CONSTANTS -> {
                advance()
                return CONSTANTS.getValue(name)
            }
            name in FUNCTION_NAMES -> {
                advance()
                if (peek().kind != Kind.LPAREN) fail("syntax")
                advance()
                val arg = parseAdd()
                if (peek().kind != Kind.RPAREN) fail("syntax")
                advance()
                return call(name, arg)
            }
            else -> fail("syntax")
        }
    }

    private fun call(name: String, x: Double): Double = when (name) {
        "sqrt" -> {
            if (x < 0) fail("domain")
            finite(sqrt(x))
        }
        "cbrt" -> finite(cbrt(x))
        "abs" -> finite(abs(x))
        "ln" -> {
            if (x <= 0) fail("domain")
            finite(ln(x))
        }
        "log" -> {
            if (x <= 0) fail("domain")
            finite(log10(x))
        }
        "log2" -> {
            if (x <= 0) fail("domain")
            finite(log2(x))
        }
        "exp" -> finite(exp(x))
        "sin" -> finite(sin(if (deg) Math.toRadians(x) else x))
        "cos" -> finite(cos(if (deg) Math.toRadians(x) else x))
        "tan" -> finite(tan(if (deg) Math.toRadians(x) else x))
        "asin" -> {
            if (x < -1.0 || x > 1.0) fail("domain")
            val radians = asin(x)
            finite(if (deg) Math.toDegrees(radians) else radians)
        }
        "acos" -> {
            if (x < -1.0 || x > 1.0) fail("domain")
            val radians = acos(x)
            finite(if (deg) Math.toDegrees(radians) else radians)
        }
        "atan" -> {
            val radians = atan(x)
            finite(if (deg) Math.toDegrees(radians) else radians)
        }
        "sinh" -> finite(sinh(x))
        "cosh" -> finite(cosh(x))
        "tanh" -> finite(tanh(x))
        "asinh" -> finite(asinhValue(x))
        "acosh" -> {
            if (x < 1.0) fail("domain")
            finite(acoshValue(x))
        }
        "atanh" -> {
            if (x <= -1.0 || x >= 1.0) fail("domain")
            finite(0.5 * ln((1.0 + x) / (1.0 - x)))
        }
        "floor" -> finite(floor(x))
        "ceil" -> finite(ceil(x))
        "round" -> finite(if (x >= 0) floor(x + 0.5) else ceil(x - 0.5))
        else -> fail("syntax")
    }
}

private fun evaluate(expr: String, ans: Double, deg: Boolean): Double =
    Parser(tokenize(expr), ans, deg).parse()

private fun formatNumber(value: Double): String = if (value == 0.0) "0" else value.toString()

// ---------------------------------------------------------------------------
// CLI
// ---------------------------------------------------------------------------

private fun runStdin(initialDeg: Boolean, initialAns: Double): Int {
    var deg = initialDeg
    var ans = initialAns
    try {
        val reader = BufferedReader(InputStreamReader(System.`in`))
        while (true) {
            val raw = reader.readLine() ?: break
            val line = raw.trim()
            if (line.isEmpty()) break
            if (line.startsWith("#")) {
                val parts = line.split(Regex("\\s+"))
                when (parts[0].lowercase()) {
                    "#deg" -> deg = true
                    "#rad" -> deg = false
                    "#ans" -> if (parts.size >= 2) {
                        parts[1].toDoubleOrNull()?.let { ans = it }
                    }
                }
                continue
            }
            try {
                val result = evaluate(line, ans, deg)
                println(formatNumber(result))
                ans = result
            } catch (e: CalcError) {
                println("Error: ${e.kind}")
            }
            System.out.flush()
        }
    } catch (_: IOException) {
        // Treat a read failure as EOF.
    }
    return 0
}

private fun runMain(argv: Array<String>): Int {
    var deg = false
    var ans = 0.0
    val positional = ArrayList<String>()
    var i = 0
    try {
        while (i < argv.size) {
            when (val arg = argv[i]) {
                "--deg" -> deg = true
                "--rad" -> deg = false
                "--ans" -> {
                    if (i + 1 >= argv.size) fail("syntax")
                    i++
                    ans = argv[i].toDoubleOrNull() ?: fail("syntax")
                }
                "--help", "-h" -> {
                    println("Usage: java -jar calc.jar [--deg] [--rad] [--ans N] [expr]")
                    System.out.flush()
                    return 0
                }
                else -> positional.add(arg)
            }
            i++
        }
    } catch (e: CalcError) {
        System.err.println("Error: ${e.kind}")
        System.err.flush()
        return 1
    }

    if (positional.isEmpty()) return runStdin(deg, ans)

    val expr = positional.joinToString(" ")
    return try {
        val result = evaluate(expr, ans, deg)
        println(formatNumber(result))
        System.out.flush()
        0
    } catch (e: CalcError) {
        System.err.println("Error: ${e.kind}")
        System.err.flush()
        1
    }
}

fun main(args: Array<String>) {
    exitProcess(runMain(args))
}
