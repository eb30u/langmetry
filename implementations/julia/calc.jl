#=
Polycalc — engineering calculator (spec v1), Julia implementation.

A self-contained, stdlib-only expression evaluator with a hand-written
tokenizer, recursive-descent parser, and Float64 evaluator.

Usage:
    julia calc.jl [--deg|--rad] [--ans <number>] "<expr>"
    julia calc.jl [--deg|--rad] [--ans <number>]      # stdin mode
=#

# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

struct CalcError <: Exception
    kind::String
end

@inline function fail(kind::AbstractString)
    throw(CalcError(String(kind)))
end

@inline function check_finite(v::Float64)
    isfinite(v) || fail("overflow")
    return v
end

# ---------------------------------------------------------------------------
# Tokenizer
# ---------------------------------------------------------------------------

struct Token
    kind::Symbol
    text::String
end

@inline is_digit_char(c::Char) = '0' <= c <= '9'

function tokenize(src::AbstractString)::Vector{Token}
    chars = collect(src)
    n = length(chars)
    tokens = Token[]
    i = 1

    while i <= n
        ch = chars[i]

        if isspace(ch)
            i += 1
            continue
        end

        # Number: digits [ '.' digits ] [ exponent ]
        if is_digit_char(ch) || (ch == '.' && i < n && is_digit_char(chars[i + 1]))
            start = i
            while i <= n && is_digit_char(chars[i])
                i += 1
            end
            if i <= n && chars[i] == '.'
                i += 1
                while i <= n && is_digit_char(chars[i])
                    i += 1
                end
            end
            # 'e'/'E' starts an exponent only when followed by an optional
            # sign and at least one digit; otherwise it is the constant e.
            if i <= n && (chars[i] == 'e' || chars[i] == 'E')
                j = i + 1
                if j <= n && (chars[j] == '+' || chars[j] == '-')
                    j += 1
                end
                if j <= n && is_digit_char(chars[j])
                    i = j + 1
                    while i <= n && is_digit_char(chars[i])
                        i += 1
                    end
                end
            end
            push!(tokens, Token(:number, String(chars[start:i-1])))
            continue
        end

        # Identifier
        if isletter(ch) || ch == '_'
            start = i
            while i <= n && (isletter(chars[i]) || is_digit_char(chars[i]) || chars[i] == '_')
                i += 1
            end
            push!(tokens, Token(:ident, String(chars[start:i-1])))
            continue
        end

        if ch == '+' || ch == '-' || ch == '*' || ch == '/' || ch == '^'
            push!(tokens, Token(:op, string(ch)))
            i += 1
            continue
        elseif ch == '('
            push!(tokens, Token(:lparen, "("))
            i += 1
            continue
        elseif ch == ')'
            push!(tokens, Token(:rparen, ")"))
            i += 1
            continue
        elseif ch == '!'
            push!(tokens, Token(:bang, "!"))
            i += 1
            continue
        elseif ch == '%'
            push!(tokens, Token(:percent, "%"))
            i += 1
            continue
        end

        fail("syntax")
    end

    push!(tokens, Token(:eof, ""))
    return tokens
end

function parse_number(text::AbstractString)::Float64
    s = String(text)
    if startswith(s, ".")
        s = "0" * s
    end
    if endswith(s, ".")
        s = s * "0"
    end
    s = replace(s, ".e" => ".0e", ".E" => ".0E")
    v = tryparse(Float64, s)
    v === nothing && fail("overflow")
    return check_finite(v)
end

# ---------------------------------------------------------------------------
# Math helpers
# ---------------------------------------------------------------------------

const PI_VAL = Float64(pi)
const E_VAL = exp(1.0)
const TAU_VAL = 2.0 * PI_VAL
const PHI_VAL = (1.0 + sqrt(5.0)) / 2.0

const CONSTANTS = Dict{String,Float64}(
    "pi" => PI_VAL,
    "e" => E_VAL,
    "tau" => TAU_VAL,
    "phi" => PHI_VAL,
)

const FUNCTIONS = Set{String}([
    "sqrt", "cbrt", "abs", "ln", "log", "log2", "exp",
    "sin", "cos", "tan", "asin", "acos", "atan",
    "sinh", "cosh", "tanh", "asinh", "acosh", "atanh",
    "floor", "ceil", "round",
])

# Factorial: domain for negative/non-integer arguments, overflow above 170.
function calc_factorial(x::Float64)::Float64
    if x < 0.0 || x != trunc(x)
        fail("domain")
    end
    if x > 170.0
        fail("overflow")
    end
    result = 1.0
    n = Int(x)
    for k in 2:n
        result *= k
    end
    return check_finite(result)
end

# Round halves away from zero (not banker's rounding).
function round_half_away(x::Float64)::Float64
    if x >= 0.0
        f = floor(x)
        return (x - f >= 0.5) ? f + 1.0 : f
    else
        y = -x
        f = floor(y)
        return -((y - f >= 0.5) ? f + 1.0 : f)
    end
end

function calc_power(base::Float64, exponent::Float64)::Float64
    if exponent == 0.0
        # Includes 0^0 = 1 per spec.
        return 1.0
    end
    if base == 0.0
        exponent < 0.0 && fail("domain")
        return 0.0
    end
    if base < 0.0
        exponent != trunc(exponent) && fail("domain")
        mag = check_finite(abs(base)^exponent)
        # Odd integer exponent flips the sign; even keeps it positive.
        return iszero(rem(exponent, 2.0)) ? mag : -mag
    end
    return check_finite(base^exponent)
end

function call_function(name::String, x::Float64, deg::Bool)::Float64
    if name == "sqrt"
        x < 0.0 && fail("domain")
        return check_finite(sqrt(x))
    elseif name == "cbrt"
        return check_finite(cbrt(x))
    elseif name == "abs"
        return abs(x)
    elseif name == "ln"
        x <= 0.0 && fail("domain")
        return check_finite(log(x))
    elseif name == "log"
        x <= 0.0 && fail("domain")
        return check_finite(log10(x))
    elseif name == "log2"
        x <= 0.0 && fail("domain")
        return check_finite(log2(x))
    elseif name == "exp"
        return check_finite(exp(x))
    elseif name == "sin" || name == "cos" || name == "tan"
        rad = deg ? x * (PI_VAL / 180.0) : x
        s = sin(rad)
        c = cos(rad)
        if name == "sin"
            return s
        elseif name == "cos"
            return c
        else
            c == 0.0 && fail("domain")
            return check_finite(s / c)
        end
    elseif name == "asin"
        (x < -1.0 || x > 1.0) && fail("domain")
        r = asin(x)
        return deg ? rad2deg(r) : r
    elseif name == "acos"
        (x < -1.0 || x > 1.0) && fail("domain")
        r = acos(x)
        return deg ? rad2deg(r) : r
    elseif name == "atan"
        r = atan(x)
        return deg ? rad2deg(r) : r
    elseif name == "sinh"
        return check_finite(sinh(x))
    elseif name == "cosh"
        return check_finite(cosh(x))
    elseif name == "tanh"
        return check_finite(tanh(x))
    elseif name == "asinh"
        return check_finite(asinh(x))
    elseif name == "acosh"
        x < 1.0 && fail("domain")
        return check_finite(acosh(x))
    elseif name == "atanh"
        (x <= -1.0 || x >= 1.0) && fail("domain")
        return check_finite(atanh(x))
    elseif name == "floor"
        return floor(x)
    elseif name == "ceil"
        return ceil(x)
    elseif name == "round"
        return round_half_away(x)
    end
    fail("syntax")
end

# ---------------------------------------------------------------------------
# Recursive-descent parser / evaluator
# ---------------------------------------------------------------------------

mutable struct Parser
    tokens::Vector{Token}
    pos::Int
    ans::Float64
    deg::Bool
end

@inline peek(p::Parser)::Token = p.tokens[p.pos]

@inline function advance!(p::Parser)::Token
    tok = p.tokens[p.pos]
    p.pos += 1
    return tok
end

function parse_expression(p::Parser)::Float64
    if peek(p).kind == :eof
        fail("syntax")
    end
    value = parse_add(p)
    if peek(p).kind != :eof
        fail("syntax")
    end
    return value
end

# +, - (left-associative)
function parse_add(p::Parser)::Float64
    value = parse_mul(p)
    while true
        tok = peek(p)
        if tok.kind == :op && (tok.text == "+" || tok.text == "-")
            advance!(p)
            rhs = parse_mul(p)
            value = tok.text == "+" ? check_finite(value + rhs) : check_finite(value - rhs)
        else
            break
        end
    end
    return value
end

# *, /, mod, and implicit multiplication (left-associative)
function parse_mul(p::Parser)::Float64
    value = parse_unary(p)
    while true
        tok = peek(p)
        if tok.kind == :op && (tok.text == "*" || tok.text == "/")
            advance!(p)
            rhs = parse_unary(p)
            if tok.text == "*"
                value = check_finite(value * rhs)
            else
                rhs == 0.0 && fail("division by zero")
                value = check_finite(value / rhs)
            end
        elseif tok.kind == :ident && tok.text == "mod"
            advance!(p)
            rhs = parse_unary(p)
            rhs == 0.0 && fail("division by zero")
            # rem() has fmod semantics: the remainder takes the sign of the dividend.
            value = check_finite(rem(value, rhs))
        elseif tok.kind == :lparen || (tok.kind == :ident && tok.text != "mod")
            # Implicit multiplication: 2pi, 2(3+4), 2sin(pi/2), ...
            rhs = parse_unary(p)
            value = check_finite(value * rhs)
        else
            break
        end
    end
    return value
end

# Unary +, - (binds looser than ^: -2^2 = -(2^2))
function parse_unary(p::Parser)::Float64
    tok = peek(p)
    if tok.kind == :op && (tok.text == "+" || tok.text == "-")
        advance!(p)
        value = parse_unary(p)
        return tok.text == "-" ? -value : value
    end
    return parse_power(p)
end

# ^ (right-associative; right operand may start with unary signs)
function parse_power(p::Parser)::Float64
    base = parse_postfix(p)
    tok = peek(p)
    if tok.kind == :op && tok.text == "^"
        advance!(p)
        exponent = parse_unary(p)
        return calc_power(base, exponent)
    end
    return base
end

# Postfix ! and % applied to a primary
function parse_postfix(p::Parser)::Float64
    value = parse_primary(p)
    while true
        tok = peek(p)
        if tok.kind == :bang
            advance!(p)
            value = calc_factorial(value)
        elseif tok.kind == :percent
            advance!(p)
            value = check_finite(value / 100.0)
        else
            break
        end
    end
    return value
end

function parse_primary(p::Parser)::Float64
    tok = peek(p)

    if tok.kind == :number
        advance!(p)
        return parse_number(tok.text)
    elseif tok.kind == :lparen
        advance!(p)
        value = parse_add(p)
        peek(p).kind != :rparen && fail("syntax")
        advance!(p)
        return value
    elseif tok.kind == :ident
        name = tok.text
        if name == "ans"
            advance!(p)
            return p.ans
        elseif haskey(CONSTANTS, name)
            advance!(p)
            return CONSTANTS[name]
        elseif name in FUNCTIONS
            advance!(p)
            peek(p).kind != :lparen && fail("syntax")
            advance!(p)
            arg = parse_add(p)
            peek(p).kind != :rparen && fail("syntax")
            advance!(p)
            return call_function(name, arg, p.deg)
        else
            fail("syntax")
        end
    end

    fail("syntax")
end

function evaluate(expr::AbstractString, deg::Bool, ans::Float64)::Float64
    tokens = tokenize(expr)
    parser = Parser(tokens, 1, ans, deg)
    result = parse_expression(parser)
    return check_finite(result)
end

# ---------------------------------------------------------------------------
# Formatting and CLI
# ---------------------------------------------------------------------------

function format_result(v::Float64)::String
    v == 0.0 && return "0"  # normalizes -0.0 to 0
    return string(v)
end

function parse_ans_value(s::AbstractString)::Float64
    v = tryparse(Float64, String(s))
    v === nothing && fail("syntax")
    return check_finite(v)
end

function run_stdin(deg::Bool, ans::Float64)::Int
    for raw in eachline(stdin)
        line = strip(raw)
        isempty(line) && break

        if startswith(line, "#")
            directive = lowercase(line)
            if directive == "#deg"
                deg = true
            elseif directive == "#rad"
                deg = false
            elseif startswith(directive, "#ans")
                parts = split(line)
                if length(parts) >= 2
                    v = tryparse(Float64, String(parts[2]))
                    if v !== nothing && isfinite(v)
                        ans = v
                    end
                end
            end
            continue
        end

        try
            value = evaluate(line, deg, ans)
            println(format_result(value))
            ans = value
        catch err
            if err isa CalcError
                println("Error: ", err.kind)
            else
                rethrow()
            end
        end
    end
    return 0
end

function main(args::Vector{String})::Int
    deg = false
    ans = 0.0
    expr::Union{Nothing,String} = nothing

    i = 1
    while i <= length(args)
        arg = args[i]
        if arg == "--deg"
            deg = true
        elseif arg == "--rad"
            deg = false
        elseif arg == "--ans"
            i += 1
            i > length(args) && fail("syntax")
            ans = parse_ans_value(args[i])
        elseif startswith(arg, "--ans=")
            ans = parse_ans_value(arg[7:end])
        elseif arg == "--help" || arg == "-h"
            println("Usage: julia calc.jl [--deg|--rad] [--ans <number>] [<expr>]")
            return 0
        else
            expr = arg
        end
        i += 1
    end

    if expr === nothing
        return run_stdin(deg, ans)
    end

    value = evaluate(expr, deg, ans)
    println(format_result(value))
    return 0
end

function entrypoint(args::Vector{String})
    try
        code = main(args)
        exit(code)
    catch err
        if err isa CalcError
            println(stderr, "Error: ", err.kind)
            flush(stderr)
            exit(1)
        else
            rethrow()
        end
    end
end

if abspath(PROGRAM_FILE) == @__FILE__
    entrypoint(ARGS)
end
