<?php

declare(strict_types=1);

/**
 * Polycalc engineering calculator — stdlib-only PHP 8 implementation.
 *
 * Tokenizer, recursive-descent parser, and evaluator with single-shot and
 * stdin (line-oriented) CLI modes.
 */

const CONSTANTS = [
    'pi' => M_PI,
    'e' => M_E,
    'tau' => M_PI * 2.0,
    'phi' => 1.6180339887498949,
];

const FUNCTIONS = [
    'sqrt' => true,
    'cbrt' => true,
    'abs' => true,
    'ln' => true,
    'log' => true,
    'log2' => true,
    'exp' => true,
    'sin' => true,
    'cos' => true,
    'tan' => true,
    'asin' => true,
    'acos' => true,
    'atan' => true,
    'sinh' => true,
    'cosh' => true,
    'tanh' => true,
    'asinh' => true,
    'acosh' => true,
    'atanh' => true,
    'floor' => true,
    'ceil' => true,
    'round' => true,
];

final class CalcError extends \Exception
{
    public function __construct(public readonly string $kind)
    {
        parent::__construct($kind);
    }
}

function fail(string $kind): never
{
    throw new CalcError($kind);
}

function finite(float $value): float
{
    if (!is_finite($value)) {
        fail('overflow');
    }

    return $value;
}

function isInteger(float $value): bool
{
    return is_finite($value) && floor($value) == $value;
}

// ---------------------------------------------------------------------------
// Tokenizer
// ---------------------------------------------------------------------------

final class Token
{
    public function __construct(
        public readonly string $kind,
        public readonly string $value,
    ) {
    }
}

function isDigit(string $ch): bool
{
    return $ch >= '0' && $ch <= '9';
}

function isIdentStart(string $ch): bool
{
    return ($ch >= 'a' && $ch <= 'z')
        || ($ch >= 'A' && $ch <= 'Z')
        || $ch === '_';
}

function isIdentPart(string $ch): bool
{
    return isIdentStart($ch) || isDigit($ch);
}

/**
 * @return list<Token>
 */
function tokenize(string $src): array
{
    $tokens = [];
    $i = 0;
    $n = strlen($src);

    while ($i < $n) {
        $ch = $src[$i];

        if ($ch === ' ' || $ch === "\t" || $ch === "\r" || $ch === "\n"
            || $ch === "\f" || $ch === "\v") {
            $i++;
            continue;
        }

        if (isDigit($ch) || ($ch === '.' && $i + 1 < $n && isDigit($src[$i + 1]))) {
            $start = $i;
            while ($i < $n && isDigit($src[$i])) {
                $i++;
            }
            if ($i < $n && $src[$i] === '.') {
                $i++;
                while ($i < $n && isDigit($src[$i])) {
                    $i++;
                }
            }
            // e/E starts an exponent only when followed by an optional sign
            // and at least one digit; otherwise it remains the constant e.
            if ($i < $n && ($src[$i] === 'e' || $src[$i] === 'E')) {
                $j = $i + 1;
                if ($j < $n && ($src[$j] === '+' || $src[$j] === '-')) {
                    $j++;
                }
                if ($j < $n && isDigit($src[$j])) {
                    $i = $j + 1;
                    while ($i < $n && isDigit($src[$i])) {
                        $i++;
                    }
                }
            }
            $tokens[] = new Token('NUMBER', substr($src, $start, $i - $start));
            continue;
        }

        if (isIdentStart($ch)) {
            $start = $i;
            while ($i < $n && isIdentPart($src[$i])) {
                $i++;
            }
            $tokens[] = new Token('IDENT', substr($src, $start, $i - $start));
            continue;
        }

        if ($ch === '+' || $ch === '-' || $ch === '*' || $ch === '/' || $ch === '^') {
            $tokens[] = new Token('OP', $ch);
            $i++;
            continue;
        }

        if ($ch === '(') {
            $tokens[] = new Token('LPAREN', $ch);
            $i++;
            continue;
        }

        if ($ch === ')') {
            $tokens[] = new Token('RPAREN', $ch);
            $i++;
            continue;
        }

        if ($ch === '!') {
            $tokens[] = new Token('BANG', $ch);
            $i++;
            continue;
        }

        if ($ch === '%') {
            $tokens[] = new Token('PERCENT', $ch);
            $i++;
            continue;
        }

        fail('syntax');
    }

    $tokens[] = new Token('EOF', '');

    return $tokens;
}

// ---------------------------------------------------------------------------
// Math helpers
// ---------------------------------------------------------------------------

function factorial(float $x): float
{
    if (!is_finite($x)) {
        fail('overflow');
    }
    if ($x < 0.0 || $x != floor($x)) {
        fail('domain');
    }
    if ($x > 170.0) {
        fail('overflow');
    }

    $result = 1.0;
    $limit = (int) $x;
    for ($k = 2; $k <= $limit; $k++) {
        $result *= $k;
    }

    return finite($result);
}

function power(float $base, float $exponent): float
{
    if (!is_finite($base) || !is_finite($exponent)) {
        fail('overflow');
    }
    if ($exponent == 0.0) {
        // Includes 0^0 = 1 per spec.
        return 1.0;
    }
    if ($base == 0.0 && $exponent < 0.0) {
        fail('domain');
    }
    if ($base < 0.0 && !isInteger($exponent)) {
        fail('domain');
    }

    try {
        $result = $base ** $exponent;
    } catch (\Throwable) {
        fail('domain');
    }

    if (is_nan($result)) {
        fail('domain');
    }

    return finite((float) $result);
}

function cbrt(float $x): float
{
    if ($x == 0.0) {
        return 0.0;
    }
    $negative = $x < 0.0;
    $magnitude = $negative ? -$x : $x;
    $y = $magnitude ** (1.0 / 3.0);
    // One Newton refinement step for full double precision.
    $y = (2.0 * $y + $magnitude / ($y * $y)) / 3.0;

    return finite($negative ? -$y : $y);
}

// ---------------------------------------------------------------------------
// Parser / evaluator
// ---------------------------------------------------------------------------

final class Parser
{
    private int $pos = 0;

    /**
     * @param list<Token> $tokens
     */
    public function __construct(
        private readonly array $tokens,
        private readonly float $ans,
        private readonly bool $deg,
    ) {
    }

    private function peek(): Token
    {
        return $this->tokens[$this->pos];
    }

    private function advance(): Token
    {
        return $this->tokens[$this->pos++];
    }

    public function parse(): float
    {
        if ($this->peek()->kind === 'EOF') {
            fail('syntax');
        }

        $value = $this->parseAdd();

        if ($this->peek()->kind !== 'EOF') {
            fail('syntax');
        }

        return finite($value);
    }

    private function parseAdd(): float
    {
        $value = $this->parseMul();

        while (true) {
            $tok = $this->peek();
            if ($tok->kind !== 'OP' || ($tok->value !== '+' && $tok->value !== '-')) {
                break;
            }
            $op = $this->advance()->value;
            $rhs = $this->parseMul();
            $value = $op === '+'
                ? finite($value + $rhs)
                : finite($value - $rhs);
        }

        return $value;
    }

    private function parseMul(): float
    {
        $value = $this->parseUnary();

        while (true) {
            $tok = $this->peek();

            if ($tok->kind === 'OP' && ($tok->value === '*' || $tok->value === '/')) {
                $op = $this->advance()->value;
                $rhs = $this->parseUnary();
                if ($op === '*') {
                    $value = finite($value * $rhs);
                } else {
                    if ($rhs == 0.0) {
                        fail('division by zero');
                    }
                    $value = finite($value / $rhs);
                }
                continue;
            }

            if ($tok->kind === 'IDENT' && $tok->value === 'mod') {
                $this->advance();
                $rhs = $this->parseUnary();
                if ($rhs == 0.0) {
                    fail('division by zero');
                }
                $value = finite(fmod($value, $rhs));
                continue;
            }

            if ($tok->kind === 'LPAREN' || ($tok->kind === 'IDENT' && $tok->value !== 'mod')) {
                // Implicit multiplication.
                $rhs = $this->parseUnary();
                $value = finite($value * $rhs);
                continue;
            }

            break;
        }

        return $value;
    }

    private function parseUnary(): float
    {
        $tok = $this->peek();
        if ($tok->kind === 'OP' && ($tok->value === '+' || $tok->value === '-')) {
            $this->advance();
            $value = $this->parseUnary();

            return $tok->value === '-' ? finite(-$value) : $value;
        }

        return $this->parsePower();
    }

    private function parsePower(): float
    {
        $base = $this->parsePostfix();
        $tok = $this->peek();
        if ($tok->kind === 'OP' && $tok->value === '^') {
            $this->advance();
            $exponent = $this->parseUnary();

            return power($base, $exponent);
        }

        return $base;
    }

    private function parsePostfix(): float
    {
        $value = $this->parsePrimary();

        while (true) {
            $tok = $this->peek();
            if ($tok->kind === 'BANG') {
                $this->advance();
                $value = factorial($value);
            } elseif ($tok->kind === 'PERCENT') {
                $this->advance();
                $value = finite($value / 100.0);
            } else {
                break;
            }
        }

        return $value;
    }

    private function parsePrimary(): float
    {
        $tok = $this->peek();

        if ($tok->kind === 'NUMBER') {
            $this->advance();
            $value = (float) $tok->value;
            if (!is_finite($value)) {
                fail('overflow');
            }

            return $value;
        }

        if ($tok->kind === 'LPAREN') {
            $this->advance();
            $value = $this->parseAdd();
            if ($this->peek()->kind !== 'RPAREN') {
                fail('syntax');
            }
            $this->advance();

            return $value;
        }

        if ($tok->kind === 'IDENT') {
            $name = $tok->value;

            if ($name === 'ans') {
                $this->advance();

                return finite($this->ans);
            }

            if (array_key_exists($name, CONSTANTS)) {
                $this->advance();

                return CONSTANTS[$name];
            }

            if (isset(FUNCTIONS[$name])) {
                $this->advance();
                if ($this->peek()->kind !== 'LPAREN') {
                    fail('syntax');
                }
                $this->advance();
                $arg = $this->parseAdd();
                if ($this->peek()->kind !== 'RPAREN') {
                    fail('syntax');
                }
                $this->advance();

                return $this->call($name, $arg);
            }

            fail('syntax');
        }

        fail('syntax');
    }

    private function call(string $name, float $x): float
    {
        switch ($name) {
            case 'sqrt':
                if ($x < 0.0) {
                    fail('domain');
                }

                return finite(sqrt($x));

            case 'cbrt':
                return cbrt($x);

            case 'abs':
                return finite(abs($x));

            case 'ln':
                if ($x <= 0.0) {
                    fail('domain');
                }

                return finite(log($x));

            case 'log':
                if ($x <= 0.0) {
                    fail('domain');
                }

                return finite(log10($x));

            case 'log2':
                if ($x <= 0.0) {
                    fail('domain');
                }

                return finite(log($x) / M_LN2);

            case 'exp':
                return finite(exp($x));

            case 'sin':
            case 'cos':
            case 'tan':
                $rad = $this->deg ? deg2rad($x) : $x;

                return finite(match ($name) {
                    'sin' => sin($rad),
                    'cos' => cos($rad),
                    default => tan($rad),
                });

            case 'asin':
            case 'acos':
                if ($x < -1.0 || $x > 1.0) {
                    fail('domain');
                }
                $result = $name === 'asin' ? asin($x) : acos($x);

                return finite($this->deg ? rad2deg($result) : $result);

            case 'atan':
                $result = atan($x);

                return finite($this->deg ? rad2deg($result) : $result);

            case 'sinh':
                return finite(sinh($x));

            case 'cosh':
                return finite(cosh($x));

            case 'tanh':
                return finite(tanh($x));

            case 'asinh':
                return finite(asinh($x));

            case 'acosh':
                if ($x < 1.0) {
                    fail('domain');
                }

                return finite(acosh($x));

            case 'atanh':
                if ($x <= -1.0 || $x >= 1.0) {
                    fail('domain');
                }

                return finite(atanh($x));

            case 'floor':
                return finite(floor($x));

            case 'ceil':
                return finite(ceil($x));

            case 'round':
                return finite(round($x, 0, PHP_ROUND_HALF_UP));
        }

        fail('syntax');
    }
}

function evaluate(string $expr, float $ans = 0.0, bool $deg = false): float
{
    $tokens = tokenize($expr);
    $parser = new Parser($tokens, $ans, $deg);

    return $parser->parse();
}

function formatNumber(float $value): string
{
    if ($value == 0.0) {
        return '0';
    }

    return sprintf('%.17g', $value);
}

// ---------------------------------------------------------------------------
// CLI
// ---------------------------------------------------------------------------

function parseFloatStrict(string $text): ?float
{
    $trimmed = trim($text);
    if ($trimmed === '' || !is_numeric($trimmed)) {
        return null;
    }

    return (float) $trimmed;
}

function runStdin(bool $deg, float $ans): int
{
    while (($raw = fgets(STDIN)) !== false) {
        $line = trim($raw);
        if ($line === '') {
            break;
        }

        if ($line[0] === '#') {
            $parts = preg_split('/\s+/', $line);
            $directive = strtolower($parts[0] ?? '');
            if ($directive === '#deg') {
                $deg = true;
            } elseif ($directive === '#rad') {
                $deg = false;
            } elseif ($directive === '#ans' && isset($parts[1])) {
                $parsed = parseFloatStrict($parts[1]);
                if ($parsed !== null) {
                    $ans = $parsed;
                }
            }
            continue;
        }

        try {
            $result = evaluate($line, $ans, $deg);
            fwrite(STDOUT, formatNumber($result) . "\n");
            $ans = $result;
        } catch (CalcError $exc) {
            fwrite(STDOUT, 'Error: ' . $exc->kind . "\n");
        }
        fflush(STDOUT);
    }

    return 0;
}

/**
 * @param list<string> $argv
 */
function main(array $argv): int
{
    $deg = false;
    $ans = 0.0;
    $positional = [];
    $count = count($argv);

    for ($i = 0; $i < $count; $i++) {
        $arg = $argv[$i];

        if ($arg === '--deg') {
            $deg = true;
        } elseif ($arg === '--rad') {
            $deg = false;
        } elseif ($arg === '--ans') {
            if ($i + 1 >= $count) {
                fwrite(STDERR, "Error: syntax\n");

                return 1;
            }
            $i++;
            $parsed = parseFloatStrict($argv[$i]);
            if ($parsed === null) {
                fwrite(STDERR, "Error: syntax\n");

                return 1;
            }
            $ans = $parsed;
        } elseif ($arg === '--help' || $arg === '-h') {
            fwrite(STDOUT, "Usage: calc.php [--deg] [--rad] [--ans N] <expr>\n");

            return 0;
        } else {
            $positional[] = $arg;
        }
    }

    if ($positional === []) {
        return runStdin($deg, $ans);
    }

    $expr = implode(' ', $positional);

    try {
        $result = evaluate($expr, $ans, $deg);
    } catch (CalcError $exc) {
        fwrite(STDERR, 'Error: ' . $exc->kind . "\n");

        return 1;
    }

    fwrite(STDOUT, formatNumber($result) . "\n");

    return 0;
}

exit(main(array_slice($argv, 1)));
