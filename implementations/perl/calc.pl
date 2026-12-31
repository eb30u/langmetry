#!/usr/bin/env perl
#
# Polycalc engineering calculator - stdlib-only Perl 5 implementation.
#
# Hand-written tokenizer and recursive-descent parser supporting the full
# Polycalc v1 expression language, single-shot CLI mode, and stdin mode.
use strict;
use warnings;

use POSIX qw(
    fmod floor ceil isinf isnan
    asin acos atan
    sinh cosh tanh asinh acosh atanh
    cbrt tan
);

my %CONSTANTS = (
    pi  => 3.14159265358979323846,
    e   => 2.71828182845904523536,
    tau => 6.28318530717958647692,
    phi => (1.0 + sqrt(5.0)) / 2.0,
);

my %FUNCTIONS = map { $_ => 1 } qw(
    sqrt cbrt abs ln log log2 exp
    sin cos tan asin acos atan
    sinh cosh tanh asinh acosh atanh
    floor ceil round
);

my $NUMBER_RE = qr/\A[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?\z/;

# ---------------------------------------------------------------------------
# Errors and numeric helpers
# ---------------------------------------------------------------------------

sub fail {
    my ($kind) = @_;
    die { kind => $kind };
}

sub finite {
    my ($value) = @_;
    fail('overflow') if isnan($value) || isinf($value);
    return $value;
}

sub factorial {
    my ($x) = @_;
    fail('domain') if $x < 0 || $x != floor($x);
    fail('overflow') if $x > 170;
    my $result = 1.0;
    for (my $i = 2; $i <= $x; $i++) {
        $result *= $i;
    }
    return finite($result);
}

sub power {
    my ($base, $exponent) = @_;
    fail('domain') if $base == 0 && $exponent < 0;
    fail('domain') if $base < 0 && $exponent != floor($exponent);
    my $result = eval { $base ** $exponent };
    fail('domain') if $@;
    return finite($result);
}

# ---------------------------------------------------------------------------
# Tokenizer
# ---------------------------------------------------------------------------

sub tokenize {
    my ($src) = @_;
    my @tokens;
    my $length = length $src;
    my $i = 0;

    while ($i < $length) {
        my $ch = substr($src, $i, 1);
        if ($ch =~ /[ \t\r\n\f\x0b]/) {
            $i++;
            next;
        }

        my $rest = substr($src, $i);

        # Number: decimal literal, with exponent only when e/E is followed by
        # an optional sign and at least one digit. Otherwise the number ends
        # before the e (so "2e" is 2 * e).
        if ($rest =~ /\A((?:\d+(?:\.\d*)?|\.\d+))/) {
            my $number = $1;
            my $after = substr($src, $i + length($number));
            if ($after =~ /\A[eE][+-]?\d/) {
                $after =~ /\A([eE][+-]?\d+)/;
                $number .= $1;
            }
            push @tokens, ['NUMBER', $number];
            $i += length($number);
            next;
        }

        if ($rest =~ /\A([A-Za-z_][A-Za-z0-9_]*)/) {
            push @tokens, ['IDENT', $1];
            $i += length($1);
            next;
        }

        if ($rest =~ /\A([+\-*\/^])/) {
            push @tokens, ['OP', $1];
            $i++;
            next;
        }

        if ($ch eq '(') {
            push @tokens, ['LPAREN', $ch];
            $i++;
            next;
        }
        if ($ch eq ')') {
            push @tokens, ['RPAREN', $ch];
            $i++;
            next;
        }
        if ($ch eq '!') {
            push @tokens, ['BANG', $ch];
            $i++;
            next;
        }
        if ($ch eq '%') {
            push @tokens, ['PERCENT', $ch];
            $i++;
            next;
        }

        fail('syntax');
    }

    push @tokens, ['EOF', ''];
    return \@tokens;
}

# ---------------------------------------------------------------------------
# Parser / evaluator
# ---------------------------------------------------------------------------

sub new_parser {
    my ($tokens, $ans, $deg) = @_;
    return {
        tokens => $tokens,
        pos    => 0,
        ans    => $ans,
        deg    => $deg ? 1 : 0,
    };
}

sub peek {
    my ($self) = @_;
    return $self->{tokens}[$self->{pos}];
}

sub advance {
    my ($self) = @_;
    my $tok = $self->{tokens}[$self->{pos}];
    $self->{pos}++;
    return $tok;
}

sub parse_expression {
    my ($self) = @_;
    fail('syntax') if peek($self)->[0] eq 'EOF';
    my $value = parse_add($self);
    fail('syntax') if peek($self)->[0] ne 'EOF';
    return finite($value);
}

sub parse_add {
    my ($self) = @_;
    my $value = parse_mul($self);
    while (1) {
        my $tok = peek($self);
        last unless $tok->[0] eq 'OP' && ($tok->[1] eq '+' || $tok->[1] eq '-');
        my $op = advance($self)->[1];
        my $rhs = parse_mul($self);
        $value = $op eq '+' ? finite($value + $rhs) : finite($value - $rhs);
    }
    return $value;
}

sub parse_mul {
    my ($self) = @_;
    my $value = parse_unary($self);
    while (1) {
        my $tok = peek($self);
        if ($tok->[0] eq 'OP' && ($tok->[1] eq '*' || $tok->[1] eq '/')) {
            my $op = advance($self)->[1];
            my $rhs = parse_unary($self);
            if ($op eq '*') {
                $value = finite($value * $rhs);
            }
            else {
                fail('division by zero') if $rhs == 0;
                $value = finite($value / $rhs);
            }
        }
        elsif ($tok->[0] eq 'IDENT' && $tok->[1] eq 'mod') {
            advance($self);
            my $rhs = parse_unary($self);
            fail('division by zero') if $rhs == 0;
            $value = finite(fmod($value, $rhs));
        }
        elsif ($tok->[0] eq 'LPAREN'
            || ($tok->[0] eq 'IDENT' && $tok->[1] ne 'mod'))
        {
            # Implicit multiplication: 2pi, 2(3+4), (1+2)(3+4), 2sin(...).
            my $rhs = parse_unary($self);
            $value = finite($value * $rhs);
        }
        else {
            last;
        }
    }
    return $value;
}

sub parse_unary {
    my ($self) = @_;
    my $tok = peek($self);
    if ($tok->[0] eq 'OP' && ($tok->[1] eq '+' || $tok->[1] eq '-')) {
        my $op = advance($self)->[1];
        my $value = parse_unary($self);
        return $op eq '-' ? finite(-$value) : $value;
    }
    return parse_power($self);
}

sub parse_power {
    my ($self) = @_;
    my $base = parse_postfix($self);
    my $tok = peek($self);
    if ($tok->[0] eq 'OP' && $tok->[1] eq '^') {
        advance($self);
        my $exponent = parse_unary($self);
        return power($base, $exponent);
    }
    return $base;
}

sub parse_postfix {
    my ($self) = @_;
    my $value = parse_primary($self);
    while (1) {
        my $tok = peek($self);
        if ($tok->[0] eq 'BANG') {
            advance($self);
            $value = factorial($value);
        }
        elsif ($tok->[0] eq 'PERCENT') {
            advance($self);
            $value = finite($value / 100.0);
        }
        else {
            last;
        }
    }
    return $value;
}

sub parse_primary {
    my ($self) = @_;
    my $tok = peek($self);

    if ($tok->[0] eq 'NUMBER') {
        advance($self);
        my $value = $tok->[1] + 0.0;
        return finite($value);
    }

    if ($tok->[0] eq 'LPAREN') {
        advance($self);
        my $value = parse_add($self);
        fail('syntax') unless peek($self)->[0] eq 'RPAREN';
        advance($self);
        return $value;
    }

    if ($tok->[0] eq 'IDENT') {
        my $name = $tok->[1];
        if ($name eq 'ans') {
            advance($self);
            return finite($self->{ans});
        }
        if (exists $CONSTANTS{$name}) {
            advance($self);
            return $CONSTANTS{$name};
        }
        if ($FUNCTIONS{$name}) {
            advance($self);
            fail('syntax') unless peek($self)->[0] eq 'LPAREN';
            advance($self);
            my $arg = parse_add($self);
            fail('syntax') unless peek($self)->[0] eq 'RPAREN';
            advance($self);
            return call_function($name, $arg, $self->{deg});
        }
        fail('syntax');
    }

    fail('syntax');
}

sub call_function {
    my ($name, $x, $deg) = @_;

    if ($name eq 'sqrt') {
        fail('domain') if $x < 0;
        return finite(sqrt($x));
    }
    if ($name eq 'cbrt') {
        return finite(cbrt($x));
    }
    if ($name eq 'abs') {
        return finite(abs($x));
    }
    if ($name eq 'ln') {
        fail('domain') if $x <= 0;
        return finite(log($x));
    }
    if ($name eq 'log') {
        fail('domain') if $x <= 0;
        return finite(log($x) / log(10.0));
    }
    if ($name eq 'log2') {
        fail('domain') if $x <= 0;
        return finite(log($x) / log(2.0));
    }
    if ($name eq 'exp') {
        return finite(exp($x));
    }
    if ($name eq 'sin' || $name eq 'cos' || $name eq 'tan') {
        my $rad = $deg ? $x * 3.14159265358979323846 / 180.0 : $x;
        my $result = $name eq 'sin' ? sin($rad)
                   : $name eq 'cos' ? cos($rad)
                   : tan($rad);
        return finite($result);
    }
    if ($name eq 'asin' || $name eq 'acos' || $name eq 'atan') {
        if (($name eq 'asin' || $name eq 'acos') && ($x < -1 || $x > 1)) {
            fail('domain');
        }
        my $result = $name eq 'asin' ? asin($x)
                   : $name eq 'acos' ? acos($x)
                   : atan($x);
        if ($deg) {
            $result = $result * 180.0 / 3.14159265358979323846;
        }
        return finite($result);
    }
    if ($name eq 'sinh') {
        return finite(sinh($x));
    }
    if ($name eq 'cosh') {
        return finite(cosh($x));
    }
    if ($name eq 'tanh') {
        return finite(tanh($x));
    }
    if ($name eq 'asinh') {
        return finite(asinh($x));
    }
    if ($name eq 'acosh') {
        fail('domain') if $x < 1;
        return finite(acosh($x));
    }
    if ($name eq 'atanh') {
        fail('domain') if $x <= -1 || $x >= 1;
        return finite(atanh($x));
    }
    if ($name eq 'floor') {
        return finite(floor($x));
    }
    if ($name eq 'ceil') {
        return finite(ceil($x));
    }
    if ($name eq 'round') {
        my $result = $x >= 0 ? floor($x + 0.5) : -floor(-$x + 0.5);
        return finite($result);
    }

    fail('syntax');
}

sub evaluate {
    my ($expr, $ans, $deg) = @_;
    my $tokens = tokenize($expr);
    my $parser = new_parser($tokens, $ans, $deg);
    return parse_expression($parser);
}

sub evaluate_safe {
    my ($expr, $ans, $deg) = @_;
    my $result = eval { evaluate($expr, $ans, $deg) };
    my $err = $@;
    if ($err) {
        if (ref($err) eq 'HASH' && exists $err->{kind}) {
            return (undef, $err->{kind});
        }
        die $err;
    }
    return ($result, undef);
}

# ---------------------------------------------------------------------------
# Formatting and CLI
# ---------------------------------------------------------------------------

sub format_number {
    my ($value) = @_;
    $value = 0 if $value == 0;    # normalize negative zero
    return sprintf('%.17g', $value);
}

sub parse_number_arg {
    my ($text) = @_;
    return undef unless defined $text && $text =~ $NUMBER_RE;
    return $text + 0.0;
}

sub run_stdin {
    my ($deg, $ans) = @_;
    $| = 1;
    while (my $line = <STDIN>) {
        $line =~ s/^\s+//;
        $line =~ s/\s+$//;
        last if $line eq '';

        if ($line =~ /^#/) {
            my @parts = split ' ', $line;
            my $directive = lc($parts[0] // '');
            if ($directive eq '#deg') {
                $deg = 1;
            }
            elsif ($directive eq '#rad') {
                $deg = 0;
            }
            elsif ($directive eq '#ans' && @parts >= 2) {
                my $parsed = parse_number_arg($parts[1]);
                $ans = $parsed if defined $parsed;
            }
            next;
        }

        my ($result, $error) = evaluate_safe($line, $ans, $deg);
        if (defined $error) {
            print "Error: $error\n";
        }
        else {
            print format_number($result), "\n";
            $ans = $result;
        }
    }
    return 0;
}

sub main {
    my @argv = @_;
    my $deg = 0;
    my $ans = 0.0;
    my @positional;

    my $i = 0;
    while ($i < @argv) {
        my $arg = $argv[$i];
        if ($arg eq '--deg') {
            $deg = 1;
        }
        elsif ($arg eq '--rad') {
            $deg = 0;
        }
        elsif ($arg eq '--ans') {
            if ($i + 1 >= @argv) {
                print STDERR "Error: syntax\n";
                return 1;
            }
            $i++;
            my $parsed = parse_number_arg($argv[$i]);
            if (!defined $parsed) {
                print STDERR "Error: syntax\n";
                return 1;
            }
            $ans = $parsed;
        }
        elsif ($arg eq '--help' || $arg eq '-h') {
            print "Usage: perl calc.pl [--deg|--rad] [--ans N] <expr>\n";
            return 0;
        }
        else {
            push @positional, $arg;
        }
        $i++;
    }

    return run_stdin($deg, $ans) unless @positional;

    my $expr = join ' ', @positional;
    my ($result, $error) = evaluate_safe($expr, $ans, $deg);
    if (defined $error) {
        print STDERR "Error: $error\n";
        return 1;
    }
    print format_number($result), "\n";
    return 0;
}

exit(main(@ARGV));
