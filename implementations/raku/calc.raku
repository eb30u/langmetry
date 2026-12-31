#!/usr/bin/env raku
use v6.d;

# Polycalc engineering calculator — stdlib-only Raku implementation.
# Hand-written tokenizer and recursive-descent parser.

class CalcError is Exception {
    has Str $.kind;
}

class Token {
    has Str $.kind;
    has Str $.value;
}

my %CONSTANTS =
    pi  => pi.Num,
    e   => e.Num,
    tau => tau.Num,
    phi => (1e0 + sqrt(5e0)) / 2e0;

my %FUNCTIONS =
    <sqrt cbrt abs ln log log2 exp sin cos tan asin acos atan
     sinh cosh tanh asinh acosh atanh floor ceil round>
        .map({ $_ => True })
        .Hash;

my constant DEG2RAD = pi / 180e0;
my constant RAD2DEG = 180e0 / pi;

sub fail-with(Str $kind) {
    CalcError.new(kind => $kind).throw;
}

sub finite(Num $x --> Num) {
    fail-with('overflow') if $x != $x || $x == Inf || $x == -Inf;
    return $x;
}

sub is-digit(Str $c --> Bool) {
    return $c ge '0' && $c le '9';
}

sub is-alpha(Str $c --> Bool) {
    return ($c ge 'A' && $c le 'Z')
        || ($c ge 'a' && $c le 'z')
        || $c eq '_';
}

sub is-alnum(Str $c --> Bool) {
    return is-digit($c) || is-alpha($c);
}

# ---------------------------------------------------------------------------
# Tokenizer
# ---------------------------------------------------------------------------

sub tokenize(Str $src) {
    my @tokens;
    my Int $i = 0;
    my Int $n = $src.chars;

    while $i < $n {
        my Str $ch = $src.substr($i, 1);

        if $ch ~~ /\s/ {
            $i++;
            next;
        }

        if is-digit($ch)
                || ($ch eq '.' && $i + 1 < $n && is-digit($src.substr($i + 1, 1))) {
            my Int $start = $i;
            while $i < $n && is-digit($src.substr($i, 1)) {
                $i++;
            }
            if $i < $n && $src.substr($i, 1) eq '.' {
                $i++;
                while $i < $n && is-digit($src.substr($i, 1)) {
                    $i++;
                }
            }
            # e/E starts an exponent only when followed by optional sign + digit.
            if $i < $n && ($src.substr($i, 1) eq 'e' || $src.substr($i, 1) eq 'E') {
                my Int $j = $i + 1;
                if $j < $n && ($src.substr($j, 1) eq '+' || $src.substr($j, 1) eq '-') {
                    $j++;
                }
                if $j < $n && is-digit($src.substr($j, 1)) {
                    $i = $j + 1;
                    while $i < $n && is-digit($src.substr($i, 1)) {
                        $i++;
                    }
                }
            }
            @tokens.push(Token.new(kind => 'NUMBER', value => $src.substr($start, $i - $start)));
            next;
        }

        if is-alpha($ch) {
            my Int $start = $i;
            while $i < $n && is-alnum($src.substr($i, 1)) {
                $i++;
            }
            @tokens.push(Token.new(kind => 'IDENT', value => $src.substr($start, $i - $start)));
            next;
        }

        if $ch eq '+' || $ch eq '-' || $ch eq '*' || $ch eq '/' || $ch eq '^' {
            @tokens.push(Token.new(kind => 'OP', value => $ch));
            $i++;
            next;
        }
        if $ch eq '(' {
            @tokens.push(Token.new(kind => 'LPAREN', value => $ch));
            $i++;
            next;
        }
        if $ch eq ')' {
            @tokens.push(Token.new(kind => 'RPAREN', value => $ch));
            $i++;
            next;
        }
        if $ch eq '!' {
            @tokens.push(Token.new(kind => 'BANG', value => $ch));
            $i++;
            next;
        }
        if $ch eq '%' {
            @tokens.push(Token.new(kind => 'PERCENT', value => $ch));
            $i++;
            next;
        }

        fail-with('syntax');
    }

    @tokens.push(Token.new(kind => 'EOF', value => ''));
    return @tokens;
}

# ---------------------------------------------------------------------------
# Numeric helpers
# ---------------------------------------------------------------------------

sub parse-number-text(Str $text --> Num) {
    my Str $fixed = $text;
    if $fixed.ends-with('.') {
        $fixed = $fixed ~ '0';
    }
    elsif $fixed ~~ /'.' <[eE]>/ {
        $fixed = $fixed.subst('.', '.0');
    }
    return finite($fixed.Num);
}

sub is-integer(Num $x --> Bool) {
    return $x == floor($x);
}

# fmod semantics: remainder has the sign of the dividend.
sub fmod(Num $a, Num $b --> Num) {
    my Num $q = ($a / $b).truncate.Num;
    return $a - $b * $q;
}

sub power(Num $base, Num $exponent --> Num) {
    fail-with('domain') if $base == 0 && $exponent < 0;

    if $base == 0 {
        return $exponent == 0 ?? 1e0 !! 0e0;
    }

    my Num $result;
    if $base < 0 {
        fail-with('domain') unless is-integer($exponent);
        my Num $mag = (-$base) ** $exponent;
        $result = fmod($exponent, 2e0) == 0 ?? $mag !! -$mag;
    }
    else {
        $result = $base ** $exponent;
    }
    return finite($result);
}

sub factorial(Num $x --> Num) {
    fail-with('overflow') if $x != $x || $x == Inf || $x == -Inf;
    fail-with('domain') if $x < 0 || !is-integer($x);
    fail-with('overflow') if $x > 170;

    my Int $n = $x.Int;
    my Num $result = 1e0;
    for 2 .. $n -> Int $k {
        $result *= $k;
    }
    return finite($result);
}

sub round-half-away(Num $x --> Num) {
    return $x >= 0
        ?? floor($x + 0.5).Num
        !! -(floor(-$x + 0.5).Num);
}

# ---------------------------------------------------------------------------
# Parser / evaluator
# ---------------------------------------------------------------------------

class Parser {
    has Token @.tokens;
    has Int $.pos = 0;
    has Num $.ans;
    has Bool $.deg;

    method peek(--> Token) {
        return @!tokens[$!pos];
    }

    method advance(--> Token) {
        my Token $tok = @!tokens[$!pos];
        $!pos++;
        return $tok;
    }

    method parse(--> Num) {
        fail-with('syntax') if self.peek.kind eq 'EOF';
        my Num $value = self.parse-add;
        fail-with('syntax') unless self.peek.kind eq 'EOF';
        return finite($value);
    }

    method parse-add(--> Num) {
        my Num $value = self.parse-mul;
        while self.peek.kind eq 'OP'
                && (self.peek.value eq '+' || self.peek.value eq '-') {
            my Str $op = self.advance.value;
            my Num $rhs = self.parse-mul;
            $value = $op eq '+' ?? finite($value + $rhs) !! finite($value - $rhs);
        }
        return $value;
    }

    method parse-mul(--> Num) {
        my Num $value = self.parse-unary;
        loop {
            my Token $tok = self.peek;
            if $tok.kind eq 'OP' && ($tok.value eq '*' || $tok.value eq '/') {
                my Str $op = self.advance.value;
                my Num $rhs = self.parse-unary;
                if $op eq '*' {
                    $value = finite($value * $rhs);
                }
                else {
                    fail-with('division by zero') if $rhs == 0;
                    $value = finite($value / $rhs);
                }
            }
            elsif $tok.kind eq 'IDENT' && $tok.value eq 'mod' {
                self.advance;
                my Num $rhs = self.parse-unary;
                fail-with('division by zero') if $rhs == 0;
                $value = finite(fmod($value, $rhs));
            }
            elsif $tok.kind eq 'LPAREN'
                    || ($tok.kind eq 'IDENT' && $tok.value ne 'mod') {
                # Implicit multiplication.
                my Num $rhs = self.parse-unary;
                $value = finite($value * $rhs);
            }
            else {
                last;
            }
        }
        return $value;
    }

    method parse-unary(--> Num) {
        my Token $tok = self.peek;
        if $tok.kind eq 'OP' && ($tok.value eq '+' || $tok.value eq '-') {
            self.advance;
            my Num $value = self.parse-unary;
            return $tok.value eq '-' ?? finite(-$value) !! $value;
        }
        return self.parse-power;
    }

    method parse-power(--> Num) {
        my Num $base = self.parse-postfix;
        my Token $tok = self.peek;
        if $tok.kind eq 'OP' && $tok.value eq '^' {
            self.advance;
            my Num $exponent = self.parse-unary;
            return power($base, $exponent);
        }
        return $base;
    }

    method parse-postfix(--> Num) {
        my Num $value = self.parse-primary;
        loop {
            my Token $tok = self.peek;
            if $tok.kind eq 'BANG' {
                self.advance;
                $value = factorial($value);
            }
            elsif $tok.kind eq 'PERCENT' {
                self.advance;
                $value = finite($value / 100e0);
            }
            else {
                last;
            }
        }
        return $value;
    }

    method parse-primary(--> Num) {
        my Token $tok = self.peek;

        if $tok.kind eq 'NUMBER' {
            self.advance;
            return parse-number-text($tok.value);
        }

        if $tok.kind eq 'LPAREN' {
            self.advance;
            my Num $value = self.parse-add;
            fail-with('syntax') unless self.peek.kind eq 'RPAREN';
            self.advance;
            return $value;
        }

        if $tok.kind eq 'IDENT' {
            my Str $name = $tok.value;

            if $name eq 'ans' {
                self.advance;
                return finite($!ans);
            }

            if %CONSTANTS{$name}:exists {
                self.advance;
                return %CONSTANTS{$name};
            }

            if %FUNCTIONS{$name}:exists {
                self.advance;
                fail-with('syntax') unless self.peek.kind eq 'LPAREN';
                self.advance;
                my Num $arg = self.parse-add;
                fail-with('syntax') unless self.peek.kind eq 'RPAREN';
                self.advance;
                return self.call-function($name, $arg);
            }

            fail-with('syntax');
        }

        fail-with('syntax');
    }

    method call-function(Str $name, Num $x --> Num) {
        given $name {
            when 'sqrt' {
                fail-with('domain') if $x < 0;
                return finite(sqrt($x));
            }
            when 'cbrt' {
                my Num $r = $x < 0
                    ?? -((-$x) ** (1e0 / 3e0))
                    !! ($x ** (1e0 / 3e0));
                return finite($r);
            }
            when 'abs' {
                return finite(abs($x));
            }
            when 'ln' {
                fail-with('domain') if $x <= 0;
                return finite(log($x));
            }
            when 'log' {
                fail-with('domain') if $x <= 0;
                return finite(log10($x));
            }
            when 'log2' {
                fail-with('domain') if $x <= 0;
                return finite(log2($x));
            }
            when 'exp' {
                return finite(exp($x));
            }
            when 'sin' {
                my Num $rad = $!deg ?? $x * DEG2RAD !! $x;
                return finite(sin($rad));
            }
            when 'cos' {
                my Num $rad = $!deg ?? $x * DEG2RAD !! $x;
                return finite(cos($rad));
            }
            when 'tan' {
                my Num $rad = $!deg ?? $x * DEG2RAD !! $x;
                return finite(tan($rad));
            }
            when 'asin' {
                fail-with('domain') if $x < -1 || $x > 1;
                my Num $r = asin($x);
                return finite($!deg ?? $r * RAD2DEG !! $r);
            }
            when 'acos' {
                fail-with('domain') if $x < -1 || $x > 1;
                my Num $r = acos($x);
                return finite($!deg ?? $r * RAD2DEG !! $r);
            }
            when 'atan' {
                my Num $r = atan($x);
                return finite($!deg ?? $r * RAD2DEG !! $r);
            }
            when 'sinh' {
                return finite(sinh($x));
            }
            when 'cosh' {
                return finite(cosh($x));
            }
            when 'tanh' {
                return finite(tanh($x));
            }
            when 'asinh' {
                return finite(asinh($x));
            }
            when 'acosh' {
                fail-with('domain') if $x < 1;
                return finite(acosh($x));
            }
            when 'atanh' {
                fail-with('domain') if $x <= -1 || $x >= 1;
                return finite(atanh($x));
            }
            when 'floor' {
                return finite(floor($x).Num);
            }
            when 'ceil' {
                return finite(ceiling($x).Num);
            }
            when 'round' {
                return finite(round-half-away($x));
            }
        }
        fail-with('syntax');
    }
}

sub evaluate(Str $expr, Num $ans = 0e0, Bool $deg = False --> Num) {
    my @tokens = tokenize($expr);
    my $parser = Parser.new(tokens => @tokens, ans => $ans, deg => $deg);
    return $parser.parse;
}

sub evaluate-safe(Str $expr, Num $ans, Bool $deg --> Hash) {
    my Num $value;
    {
        $value = evaluate($expr, $ans, $deg);
        CATCH {
            when CalcError {
                return %( ok => False, kind => .kind );
            }
            default {
                return %( ok => False, kind => 'syntax' );
            }
        }
    }
    return %( ok => True, value => $value );
}

sub format-number(Num $value --> Str) {
    return '0' if $value == 0;
    return sprintf('%.17g', $value);
}

sub parse-number-arg(Str $text --> Num) {
    my $value;
    {
        $value = $text.Num;
        CATCH {
            default { fail-with('syntax'); }
        }
    }
    return finite($value.Num);
}

# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

sub run-stdin(Bool $deg0, Num $ans0 --> Int) {
    my Bool $deg = $deg0;
    my Num $ans = $ans0;

    for $*IN.lines -> $raw {
        my Str $line = $raw.trim;
        last if $line eq '';

        if $line.starts-with('#') {
            my @parts = $line.split(/\s+/, :skip-empty);
            my Str $directive = @parts[0].lc;
            if $directive eq '#deg' {
                $deg = True;
            }
            elsif $directive eq '#rad' {
                $deg = False;
            }
            elsif $directive eq '#ans' && @parts.elems >= 2 {
                my $parsed = try parse-number-arg(@parts[1]);
                $ans = $parsed if $parsed.defined;
            }
            next;
        }

        my $result = evaluate-safe($line, $ans, $deg);
        if $result<ok> {
            my Num $value = $result<value>;
            $*OUT.say(format-number($value));
            $ans = $value;
        }
        else {
            $*OUT.say('Error: ' ~ $result<kind>);
        }
        $*OUT.flush;
    }
    return 0;
}

sub main(--> Int) {
    my Bool $deg = False;
    my Num $ans = 0e0;
    my @positional;
    my @args = @*ARGS;
    my Int $i = 0;
    my Bool $bad-args = False;

    while $i < @args.elems {
        my Str $arg = @args[$i];
        if $arg eq '--deg' {
            $deg = True;
        }
        elsif $arg eq '--rad' {
            $deg = False;
        }
        elsif $arg eq '--ans' {
            if $i + 1 >= @args.elems {
                $bad-args = True;
                last;
            }
            $i++;
            my $parsed = try parse-number-arg(@args[$i]);
            if $parsed.defined {
                $ans = $parsed;
            }
            else {
                $bad-args = True;
                last;
            }
        }
        elsif $arg eq '--help' || $arg eq '-h' {
            $*OUT.say('Usage: raku calc.raku [--deg] [--rad] [--ans N] <expr>');
            return 0;
        }
        else {
            @positional.push($arg);
        }
        $i++;
    }

    if $bad-args {
        $*ERR.say('Error: syntax');
        $*ERR.flush;
        return 1;
    }

    return run-stdin($deg, $ans) if @positional.elems == 0;

    my Str $expr = @positional.join(' ');
    my $result = evaluate-safe($expr, $ans, $deg);
    if $result<ok> {
        $*OUT.say(format-number($result<value>));
        $*OUT.flush;
        return 0;
    }

    $*ERR.say('Error: ' ~ $result<kind>);
    $*ERR.flush;
    return 1;
}

exit(main());
