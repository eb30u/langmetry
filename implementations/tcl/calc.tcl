# Polycalc engineering calculator — stdlib-only Tcl implementation.
#
# Usage:
#   tclsh calc.tcl [--deg|--rad] [--ans N] <expr>
#   tclsh calc.tcl [--deg|--rad] [--ans N]        (stdin session mode)

namespace eval ::polycalc {
    variable tokens {}
    variable pos 0
    variable current_ans 0.0
    variable use_deg 0
    variable pi [expr {acos(-1.0)}]
    variable constants [dict create \
        pi $pi \
        e  [expr {exp(1.0)}] \
        tau [expr {2.0 * $pi}] \
        phi [expr {(1.0 + sqrt(5.0)) / 2.0}]]
    variable functions [dict create \
        sqrt 1 cbrt 1 abs 1 ln 1 log 1 log2 1 exp 1 \
        sin 1 cos 1 tan 1 asin 1 acos 1 atan 1 \
        sinh 1 cosh 1 tanh 1 asinh 1 acosh 1 atanh 1 \
        floor 1 ceil 1 round 1]
}

# ---------------------------------------------------------------------------
# Errors and numeric helpers
# ---------------------------------------------------------------------------

proc ::polycalc::fail {kind} {
    return -code error -errorcode [list POLYCALC $kind] $kind
}

proc ::polycalc::finite {x} {
    if {[expr {isinf($x) || isnan($x)}]} {
        fail overflow
    }
    return $x
}

proc ::polycalc::error_kind {} {
    set ec $::errorCode
    if {[lindex $ec 0] eq "POLYCALC"} {
        return [lindex $ec 1]
    }
    if {[lindex $ec 0] eq "ARITH"} {
        switch -- [lindex $ec 1] {
            DOMAIN   { return domain }
            DIVZERO  { return "division by zero" }
            OVERFLOW { return overflow }
            IOVERFLOW { return overflow }
        }
    }
    return syntax
}

proc ::polycalc::format_number {value} {
    if {$value == 0.0} {
        return "0"
    }
    return [format %.17g $value]
}

# ---------------------------------------------------------------------------
# Tokenizer
# ---------------------------------------------------------------------------

proc ::polycalc::is_digit {ch} {
    return [string is digit -strict $ch]
}

proc ::polycalc::is_ident_start {ch} {
    return [expr {[string is alpha -strict $ch] || $ch eq "_"}]
}

proc ::polycalc::is_ident_part {ch} {
    return [expr {[string is alnum -strict $ch] || $ch eq "_"}]
}

proc ::polycalc::tokenize {src} {
    set tokens {}
    set n [string length $src]
    set i 0
    while {$i < $n} {
        set ch [string index $src $i]
        if {[string is space -strict $ch]} {
            incr i
            continue
        }

        # Number: digits with optional fraction and optional exponent.
        # An e/E begins an exponent only when followed by an optional sign
        # and at least one digit; otherwise it is left for the identifier
        # scanner (so "2e" tokenizes as NUMBER 2, IDENT e).
        if {[is_digit $ch] || ($ch eq "." && $i + 1 < $n && [is_digit [string index $src [expr {$i + 1}]]])} {
            set start $i
            while {$i < $n && [is_digit [string index $src $i]]} {
                incr i
            }
            if {$i < $n && [string index $src $i] eq "."} {
                incr i
                while {$i < $n && [is_digit [string index $src $i]]} {
                    incr i
                }
            }
            if {$i < $n && ([string index $src $i] eq "e" || [string index $src $i] eq "E")} {
                set j [expr {$i + 1}]
                if {$j < $n && ([string index $src $j] eq "+" || [string index $src $j] eq "-")} {
                    incr j
                }
                if {$j < $n && [is_digit [string index $src $j]]} {
                    set i [expr {$j + 1}]
                    while {$i < $n && [is_digit [string index $src $i]]} {
                        incr i
                    }
                }
            }
            lappend tokens [list NUMBER [string range $src $start [expr {$i - 1}]]]
            continue
        }

        if {[is_ident_start $ch]} {
            set start $i
            incr i
            while {$i < $n && [is_ident_part [string index $src $i]]} {
                incr i
            }
            lappend tokens [list IDENT [string range $src $start [expr {$i - 1}]]]
            continue
        }

        switch -- $ch {
            "+" - "-" - "*" - "/" - "^" {
                lappend tokens [list OP $ch]
            }
            "(" { lappend tokens [list LPAREN $ch] }
            ")" { lappend tokens [list RPAREN $ch] }
            "!" { lappend tokens [list BANG $ch] }
            "%" { lappend tokens [list PERCENT $ch] }
            default { fail syntax }
        }
        incr i
    }
    lappend tokens [list EOF ""]
    return $tokens
}

# ---------------------------------------------------------------------------
# Recursive-descent parser / evaluator
# ---------------------------------------------------------------------------

proc ::polycalc::peek {} {
    variable tokens
    variable pos
    return [lindex $tokens $pos]
}

proc ::polycalc::advance {} {
    variable tokens
    variable pos
    set tok [lindex $tokens $pos]
    incr pos
    return $tok
}

proc ::polycalc::parse_add {} {
    set value [parse_mul]
    while {1} {
        set tok [peek]
        set kind [lindex $tok 0]
        set text [lindex $tok 1]
        if {$kind eq "OP" && ($text eq "+" || $text eq "-")} {
            advance
            set rhs [parse_mul]
            if {$text eq "+"} {
                set value [finite [expr {$value + $rhs}]]
            } else {
                set value [finite [expr {$value - $rhs}]]
            }
        } else {
            break
        }
    }
    return $value
}

proc ::polycalc::parse_mul {} {
    set value [parse_unary]
    while {1} {
        set tok [peek]
        set kind [lindex $tok 0]
        set text [lindex $tok 1]
        if {$kind eq "OP" && ($text eq "*" || $text eq "/")} {
            advance
            set rhs [parse_unary]
            if {$text eq "*"} {
                set value [finite [expr {$value * $rhs}]]
            } else {
                if {$rhs == 0.0} {
                    fail "division by zero"
                }
                set value [finite [expr {$value / $rhs}]]
            }
        } elseif {$kind eq "IDENT" && $text eq "mod"} {
            advance
            set rhs [parse_unary]
            if {$rhs == 0.0} {
                fail "division by zero"
            }
            set value [finite [expr {fmod($value, $rhs)}]]
        } elseif {$kind eq "LPAREN" || ($kind eq "IDENT" && $text ne "mod")} {
            # Implicit multiplication: 2pi, 2(3+4), (1+2)(3+4), 2sin(pi/2)
            set rhs [parse_unary]
            set value [finite [expr {$value * $rhs}]]
        } else {
            break
        }
    }
    return $value
}

proc ::polycalc::parse_unary {} {
    set tok [peek]
    set kind [lindex $tok 0]
    set text [lindex $tok 1]
    if {$kind eq "OP" && ($text eq "+" || $text eq "-")} {
        advance
        set value [parse_unary]
        if {$text eq "-"} {
            return [finite [expr {-$value}]]
        }
        return $value
    }
    return [parse_power]
}

proc ::polycalc::parse_power {} {
    set base [parse_postfix]
    set tok [peek]
    if {[lindex $tok 0] eq "OP" && [lindex $tok 1] eq "^"} {
        advance
        set exponent [parse_unary]
        return [power $base $exponent]
    }
    return $base
}

proc ::polycalc::parse_postfix {} {
    set value [parse_primary]
    while {1} {
        set tok [peek]
        set kind [lindex $tok 0]
        if {$kind eq "BANG"} {
            advance
            set value [factorial $value]
        } elseif {$kind eq "PERCENT"} {
            advance
            set value [finite [expr {$value / 100.0}]]
        } else {
            break
        }
    }
    return $value
}

proc ::polycalc::parse_primary {} {
    variable current_ans
    variable constants
    variable functions

    set tok [peek]
    set kind [lindex $tok 0]
    set text [lindex $tok 1]

    if {$kind eq "NUMBER"} {
        advance
        if {[catch {expr {double($text)}} value]} {
            fail syntax
        }
        return [finite $value]
    }

    if {$kind eq "LPAREN"} {
        advance
        set value [parse_add]
        if {[lindex [peek] 0] ne "RPAREN"} {
            fail syntax
        }
        advance
        return $value
    }

    if {$kind eq "IDENT"} {
        if {$text eq "ans"} {
            advance
            return [finite $current_ans]
        }
        if {[dict exists $constants $text]} {
            advance
            return [dict get $constants $text]
        }
        if {[dict exists $functions $text]} {
            advance
            if {[lindex [peek] 0] ne "LPAREN"} {
                fail syntax
            }
            advance
            set arg [parse_add]
            if {[lindex [peek] 0] ne "RPAREN"} {
                fail syntax
            }
            advance
            return [call_function $text $arg]
        }
        fail syntax
    }

    fail syntax
}

proc ::polycalc::power {base exponent} {
    if {$base == 0.0 && $exponent < 0.0} {
        fail domain
    }
    if {$base < 0.0} {
        set floored [expr {floor($exponent)}]
        if {$exponent != $floored} {
            fail domain
        }
    }
    if {[catch {expr {$base ** $exponent}} result]} {
        fail domain
    }
    return [finite $result]
}

proc ::polycalc::factorial {x} {
    if {$x < 0.0 || $x != [expr {floor($x)}]} {
        fail domain
    }
    if {$x > 170.0} {
        fail overflow
    }
    set n [expr {int($x)}]
    set result 1.0
    for {set i 2} {$i <= $n} {incr i} {
        set result [expr {$result * $i}]
    }
    return [finite $result]
}

proc ::polycalc::to_radians {x} {
    variable use_deg
    variable pi
    if {$use_deg} {
        return [expr {$x * $pi / 180.0}]
    }
    return $x
}

proc ::polycalc::from_radians {x} {
    variable use_deg
    variable pi
    if {$use_deg} {
        return [expr {$x * 180.0 / $pi}]
    }
    return $x
}

proc ::polycalc::call_function {name x} {
    switch -- $name {
        sqrt {
            if {$x < 0.0} { fail domain }
            return [finite [expr {sqrt($x)}]]
        }
        cbrt {
            return [finite [expr {cbrt($x)}]]
        }
        abs {
            return [finite [expr {abs($x)}]]
        }
        ln {
            if {$x <= 0.0} { fail domain }
            return [finite [expr {log($x)}]]
        }
        log {
            if {$x <= 0.0} { fail domain }
            return [finite [expr {log10($x)}]]
        }
        log2 {
            if {$x <= 0.0} { fail domain }
            return [finite [expr {log2($x)}]]
        }
        exp {
            return [finite [expr {exp($x)}]]
        }
        sin {
            set rad [to_radians $x]
            return [finite [expr {sin($rad)}]]
        }
        cos {
            set rad [to_radians $x]
            return [finite [expr {cos($rad)}]]
        }
        tan {
            set rad [to_radians $x]
            return [finite [expr {tan($rad)}]]
        }
        asin {
            if {$x < -1.0 || $x > 1.0} { fail domain }
            return [finite [from_radians [expr {asin($x)}]]]
        }
        acos {
            if {$x < -1.0 || $x > 1.0} { fail domain }
            return [finite [from_radians [expr {acos($x)}]]]
        }
        atan {
            return [finite [from_radians [expr {atan($x)}]]]
        }
        sinh {
            return [finite [expr {sinh($x)}]]
        }
        cosh {
            return [finite [expr {cosh($x)}]]
        }
        tanh {
            return [finite [expr {tanh($x)}]]
        }
        asinh {
            return [finite [expr {asinh($x)}]]
        }
        acosh {
            if {$x < 1.0} { fail domain }
            return [finite [expr {acosh($x)}]]
        }
        atanh {
            if {$x <= -1.0 || $x >= 1.0} { fail domain }
            return [finite [expr {atanh($x)}]]
        }
        floor {
            return [finite [expr {floor($x)}]]
        }
        ceil {
            return [finite [expr {ceil($x)}]]
        }
        round {
            if {$x >= 0.0} {
                return [finite [expr {floor($x + 0.5)}]]
            }
            return [finite [expr {ceil($x - 0.5)}]]
        }
        default {
            fail syntax
        }
    }
}

proc ::polycalc::evaluate {expr ans deg} {
    variable tokens
    variable pos
    variable current_ans
    variable use_deg

    set tokens [tokenize $expr]
    set pos 0
    set current_ans $ans
    set use_deg $deg

    if {[lindex $tokens 0 0] eq "EOF"} {
        fail syntax
    }
    set value [parse_add]
    if {[lindex $tokens $pos 0] ne "EOF"} {
        fail syntax
    }
    return [finite $value]
}

# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

proc ::polycalc::run_stdin {deg ans} {
    while {[gets stdin raw] >= 0} {
        set line [string trim $raw]
        if {$line eq ""} {
            break
        }
        if {[string index $line 0] eq "#"} {
            set parts [regexp -all -inline {\S+} $line]
            set directive [string tolower [lindex $parts 0]]
            switch -- $directive {
                "#deg" { set deg 1 }
                "#rad" { set deg 0 }
                "#ans" {
                    if {[llength $parts] >= 2} {
                        if {![catch {expr {double([lindex $parts 1])}} value]} {
                            set ans $value
                        }
                    }
                }
            }
            continue
        }
        if {[catch {evaluate $line $ans $deg} result]} {
            puts stdout "Error: [error_kind]"
        } else {
            puts stdout [format_number $result]
            set ans $result
        }
    }
    return 0
}

proc ::polycalc::main {argv} {
    set deg 0
    set ans 0.0
    set positional {}
    set n [llength $argv]
    set i 0
    while {$i < $n} {
        set arg [lindex $argv $i]
        switch -- $arg {
            "--deg" { set deg 1 }
            "--rad" { set deg 0 }
            "--ans" {
                incr i
                if {$i >= $n} {
                    puts stderr "Error: syntax"
                    return 1
                }
                if {[catch {expr {double([lindex $argv $i])}} value]} {
                    puts stderr "Error: syntax"
                    return 1
                }
                set ans $value
            }
            "--help" - "-h" {
                puts stdout "Usage: calc.tcl \[--deg\] \[--rad\] \[--ans N\] <expr>"
                return 0
            }
            default {
                lappend positional $arg
            }
        }
        incr i
    }

    if {[llength $positional] == 0} {
        return [run_stdin $deg $ans]
    }

    set expr [join $positional " "]
    if {[catch {evaluate $expr $ans $deg} result]} {
        puts stderr "Error: [error_kind]"
        return 1
    }
    puts stdout [format_number $result]
    return 0
}

exit [::polycalc::main $argv]
