#!/usr/bin/env fish

set -gx LC_NUMERIC C

set -g G_ERR ''
set -g G_VAL ''
set -g G_ANS 0
set -g G_DEG 0
set -g G_TOK_TYPE
set -g G_TOK_VAL
set -g G_NTOK 0
set -g G_POS 1

set -g C_PI 3.141592653589793238462643383279502884
set -g C_E 2.718281828459045235360287471352662498
set -g C_TAU 6.283185307179586476925286766559005768
set -g C_PHI 1.618033988749894848204586834365638118
set -g C_LN10 2.302585092994045684017991454684364208
set -g C_LN2 0.693147180559945309417232121458176568

function is_zero
    string match -q -r '^[+-]?0+(\.0*)?([eE][+-]?[0-9]+)?$' -- "$argv[1]"
end

function is_negative
    string match -q -r '^-' -- "$argv[1]"
end

function is_digit
    contains -- "$argv[1]" 0 1 2 3 4 5 6 7 8 9
end

function is_ident_start
    set -l c "$argv[1]"
    if test "$c" = '_'
        return 0
    end
    string match -q -r '^[A-Za-z]$' -- "$c"
end

function is_ident_char
    string match -q -r '^[A-Za-z0-9_]$' -- "$argv[1]"
end

function char_at
    string sub -s $argv[2] -l 1 -- "$argv[1]"
end

function normalize_ws
    string replace -r -a '[\x09\x0A\x0B\x0C\x0D]' ' ' -- "$argv[1]"
end

function trim_spaces
    string replace -r -a '^ +| +$' '' -- "$argv[1]"
end

function normalize_number_literal
    set -l s "$argv[1]"
    set -l sign ''
    if string match -q -r '^[+-]' -- "$s"
        set sign (string sub -s 1 -l 1 -- "$s")
        set s (string sub -s 2 -- "$s")
    end
    if string match -q -r '^\.' -- "$s"
        set s "0$s"
    end
    set s (string replace -r '\.e' '.0e' -- "$s")
    set s (string replace -r '\.$' '.0' -- "$s")
    if test "$sign" = '+'
        set sign ''
    end
    printf '%s%s' "$sign" "$s"
end

function validate_number
    string match -q -r '^[+-]?([0-9]+(\.[0-9]*)?|\.[0-9]+)(e[+-]?[0-9]+)?$' -- "$argv[1]"
end

function is_constant_name
    contains -- "$argv[1]" pi e tau phi ans
end

function is_function_name
    contains -- "$argv[1]" sqrt cbrt abs ln log log2 exp sin cos tan asin acos atan sinh cosh tanh asinh acosh atanh floor ceil round
end

function tokenize
    set -l raw "$argv[1]"
    set -l s (normalize_ws "$raw")
    set -g G_TOK_TYPE
    set -g G_TOK_VAL
    set -l n (string length -- "$s")
    set -l i 1
    set -l ch ''
    set -l num ''
    set -l id ''
    set -l j 0
    set -l c2 ''
    set -l c3 ''
    set -l cexp ''
    set -l is_num 0
    while test $i -le $n
        set ch (char_at "$s" $i)
        if test "$ch" = ' '
            set i (math "$i + 1")
            continue
        end
        set is_num 0
        if is_digit "$ch"
            set is_num 1
        else if test "$ch" = '.'
            set j (math "$i + 1")
            if test $j -le $n
                set c2 (char_at "$s" $j)
                if is_digit "$c2"
                    set is_num 1
                end
            end
        end
        if test $is_num -eq 1
            set num ''
            if test "$ch" = '.'
                set num '.'
                set i (math "$i + 1")
                while test $i -le $n
                    set ch (char_at "$s" $i)
                    if is_digit "$ch"
                        set num "$num$ch"
                        set i (math "$i + 1")
                    else
                        break
                    end
                end
            else
                while test $i -le $n
                    set ch (char_at "$s" $i)
                    if is_digit "$ch"
                        set num "$num$ch"
                        set i (math "$i + 1")
                    else
                        break
                    end
                end
                if test $i -le $n
                    set ch (char_at "$s" $i)
                    if test "$ch" = '.'
                        set num "$num."
                        set i (math "$i + 1")
                        while test $i -le $n
                            set ch (char_at "$s" $i)
                            if is_digit "$ch"
                                set num "$num$ch"
                                set i (math "$i + 1")
                            else
                                break
                            end
                        end
                    end
                end
            end
            if test $i -le $n
                set ch (char_at "$s" $i)
                if test "$ch" = 'e'
                    set j (math "$i + 1")
                    if test $j -le $n
                        set c2 (char_at "$s" $j)
                        if test "$c2" = '+' -o "$c2" = '-'
                            set j (math "$j + 1")
                        end
                    end
                    if test $j -le $n
                        set c3 (char_at "$s" $j)
                        if is_digit "$c3"
                            set num "$num"e
                            set i (math "$i + 1")
                            set cexp (char_at "$s" $i)
                            if test "$cexp" = '+' -o "$cexp" = '-'
                                set num "$num$cexp"
                                set i (math "$i + 1")
                            end
                            while test $i -le $n
                                set cexp (char_at "$s" $i)
                                if is_digit "$cexp"
                                    set num "$num$cexp"
                                    set i (math "$i + 1")
                                else
                                    break
                                end
                            end
                        end
                    end
                end
            end
            set num (normalize_number_literal "$num")
            set -a G_TOK_TYPE NUMBER
            set -a G_TOK_VAL "$num"
            continue
        end
        if is_ident_start "$ch"
            set id ''
            while test $i -le $n
                set ch (char_at "$s" $i)
                if is_ident_char "$ch"
                    set id "$id$ch"
                    set i (math "$i + 1")
                else
                    break
                end
            end
            set -a G_TOK_TYPE IDENT
            set -a G_TOK_VAL "$id"
            continue
        end
        if contains -- "$ch" '+' '-' '*' '/' '^' '!' '%' '(' ')'
            set -a G_TOK_TYPE "$ch"
            set -a G_TOK_VAL "$ch"
            set i (math "$i + 1")
            continue
        end
        set -g G_ERR 'Error: syntax'
        return 1
    end
    set -g G_NTOK (count $G_TOK_TYPE)
    return 0
end
function is_implicit_start
    set -l t "$argv[1]"
    set -l v "$argv[2]"
    if test "$t" = '('
        return 0
    end
    if test "$t" = IDENT
        if is_constant_name "$v"
            return 0
        end
        if is_function_name "$v"
            return 0
        end
    end
    return 1
end

function parse_program
    if test $G_NTOK -eq 0
        set -g G_ERR 'Error: syntax'
        return 1
    end
    parse_add
    or return 1
    if test $G_POS -le $G_NTOK
        set -g G_ERR 'Error: syntax'
        return 1
    end
    return 0
end

function parse_add
    set -l left ''
    set -l t ''
    set -l right ''
    parse_mul
    or return 1
    set left "$G_VAL"
    while test $G_POS -le $G_NTOK
        set t $G_TOK_TYPE[$G_POS]
        if contains -- "$t" '+' '-'
            set -g G_POS (math "$G_POS + 1")
            parse_mul
            or return 1
            set right "$G_VAL"
            if test "$t" = '+'
                apply_binary_add "$left" "$right"
            else
                apply_binary_sub "$left" "$right"
            end
            or return 1
            set left "$G_VAL"
        else
            break
        end
    end
    set -g G_VAL "$left"
    return 0
end

function parse_mul
    set -l left ''
    set -l t ''
    set -l tv ''
    set -l right ''
    set -l is_op 0
    parse_unary
    or return 1
    set left "$G_VAL"
    while test $G_POS -le $G_NTOK
        set t $G_TOK_TYPE[$G_POS]
        set tv $G_TOK_VAL[$G_POS]
        set is_op 0
        if contains -- "$t" '*' '/'
            set is_op 1
        else if test "$t" = IDENT
            if test "$tv" = mod
                set is_op 1
            end
        end
        if test $is_op -eq 1
            set -g G_POS (math "$G_POS + 1")
            parse_unary
            or return 1
            set right "$G_VAL"
            if test "$t" = '*'
                apply_binary_mul "$left" "$right"
            else if test "$t" = '/'
                apply_binary_div "$left" "$right"
            else
                apply_binary_mod "$left" "$right"
            end
            or return 1
            set left "$G_VAL"
        else if is_implicit_start "$t" "$tv"
            parse_unary
            or return 1
            set right "$G_VAL"
            apply_binary_mul "$left" "$right"
            or return 1
            set left "$G_VAL"
        else
            break
        end
    end
    set -g G_VAL "$left"
    return 0
end

function parse_unary
    set -l t ''
    if test $G_POS -le $G_NTOK
        set t $G_TOK_TYPE[$G_POS]
        if test "$t" = '+'
            set -g G_POS (math "$G_POS + 1")
            parse_unary
            return $status
        else if test "$t" = '-'
            set -g G_POS (math "$G_POS + 1")
            parse_unary
            or return 1
            apply_unary_neg "$G_VAL"
            return $status
        end
    end
    parse_power
end

function parse_power
    set -l base ''
    set -l t ''
    set -l exp ''
    parse_postfix
    or return 1
    set base "$G_VAL"
    if test $G_POS -le $G_NTOK
        set t $G_TOK_TYPE[$G_POS]
        if test "$t" = '^'
            set -g G_POS (math "$G_POS + 1")
            parse_unary
            or return 1
            set exp "$G_VAL"
            apply_binary_pow "$base" "$exp"
            or return 1
        end
    end
    return 0
end

function parse_postfix
    set -l val ''
    set -l t ''
    parse_primary
    or return 1
    set val "$G_VAL"
    while test $G_POS -le $G_NTOK
        set t $G_TOK_TYPE[$G_POS]
        if test "$t" = '!'
            set -g G_POS (math "$G_POS + 1")
            apply_factorial "$val"
            or return 1
            set val "$G_VAL"
        else if test "$t" = '%'
            set -g G_POS (math "$G_POS + 1")
            apply_percent "$val"
            or return 1
            set val "$G_VAL"
        else
            break
        end
    end
    set -g G_VAL "$val"
    return 0
end

function parse_primary
    set -l t ''
    set -l v ''
    set -l t2 ''
    set -l lp ''
    set -l rp ''
    set -l arg ''
    if test $G_POS -gt $G_NTOK
        set -g G_ERR 'Error: syntax'
        return 1
    end
    set t $G_TOK_TYPE[$G_POS]
    set v $G_TOK_VAL[$G_POS]
    if test "$t" = NUMBER
        set -g G_POS (math "$G_POS + 1")
        set -g G_VAL "$v"
        return 0
    else if test "$t" = '('
        set -g G_POS (math "$G_POS + 1")
        parse_add
        or return 1
        if test $G_POS -gt $G_NTOK
            set -g G_ERR 'Error: syntax'
            return 1
        end
        set t2 $G_TOK_TYPE[$G_POS]
        if test "$t2" != ')'
            set -g G_ERR 'Error: syntax'
            return 1
        end
        set -g G_POS (math "$G_POS + 1")
        return 0
    else if test "$t" = IDENT
        if is_constant_name "$v"
            set -g G_POS (math "$G_POS + 1")
            apply_constant "$v"
            return $status
        else if is_function_name "$v"
            set -g G_POS (math "$G_POS + 1")
            if test $G_POS -gt $G_NTOK
                set -g G_ERR 'Error: syntax'
                return 1
            end
            set lp $G_TOK_TYPE[$G_POS]
            if test "$lp" != '('
                set -g G_ERR 'Error: syntax'
                return 1
            end
            set -g G_POS (math "$G_POS + 1")
            parse_add
            or return 1
            if test $G_POS -gt $G_NTOK
                set -g G_ERR 'Error: syntax'
                return 1
            end
            set rp $G_TOK_TYPE[$G_POS]
            if test "$rp" != ')'
                set -g G_ERR 'Error: syntax'
                return 1
            end
            set -g G_POS (math "$G_POS + 1")
            set arg "$G_VAL"
            apply_function "$v" "$arg"
            return $status
        else
            set -g G_ERR 'Error: syntax'
            return 1
        end
    else
        set -g G_ERR 'Error: syntax'
        return 1
    end
end
function apply_constant
    switch "$argv[1]"
        case pi
            set -g G_VAL "$C_PI"
            return 0
        case e
            set -g G_VAL "$C_E"
            return 0
        case tau
            set -g G_VAL "$C_TAU"
            return 0
        case phi
            set -g G_VAL "$C_PHI"
            return 0
        case ans
            set -g G_VAL "$G_ANS"
            return 0
        case '*'
            set -g G_ERR 'Error: syntax'
            return 1
    end
end


function fail
    set -g G_ERR "Error: $argv[1]"
    return 1
end

function primitive
    set -l result (./primitive $argv)
    if test (count $result) -ne 1
        fail overflow
        return 1
    end
    if contains -- "$result" domain overflow
        fail "$result"
        return 1
    end
    set -g G_VAL "$result"
    return 0
end

function apply_binary_add
    primitive add $argv
end

function apply_binary_sub
    primitive sub $argv
end

function apply_binary_mul
    primitive mul $argv
end

function apply_binary_div
    if is_zero "$argv[2]"
        fail "division by zero"
        return 1
    end
    primitive div $argv
end

function apply_binary_mod
    if is_zero "$argv[2]"
        fail "division by zero"
        return 1
    end
    primitive mod $argv
end

function apply_binary_pow
    if is_zero "$argv[1]"; and is_negative "$argv[2]"; and not is_zero "$argv[2]"
        fail domain
        return 1
    end
    primitive pow $argv
end


function apply_unary_neg
    primitive neg "$argv[1]"
end

function apply_percent
    primitive div "$argv[1]" 100
end

function apply_factorial
    primitive number "$argv[1]"; or return 1
    set -l n $G_VAL
    if test $n -lt 0
        fail domain
        return 1
    end
    primitive floor $n; or return 1
    if test "$n" != "$G_VAL"
        fail domain
        return 1
    end
    if test $n -gt 170
        fail overflow
        return 1
    end
    set -g G_VAL 1
    while test $n -gt 1
        primitive mul $G_VAL $n; or return 1
        set n (math "$n - 1")
    end
    return 0
end

function apply_function
    set -l name "$argv[1]"
    set -l x "$argv[2]"
    if contains -- $name ln log log2; and is_zero "$x"
        fail domain
        return 1
    end
    if test "$name" = atanh
        primitive abs "$x"; or return 1
        if test "$G_VAL" = 1
            fail domain
            return 1
        end
    end
    if test $G_DEG = 1; and contains -- $name sin cos tan
        if test "$name" = tan
            primitive mod "$x" 180; or return 1
            if contains -- "$G_VAL" -90 90
                fail domain
                return 1
            end
        end
        primitive mul $x 0.017453292519943295; or return 1
        set x $G_VAL
    end
    primitive $name $x; or return 1
    if test $G_DEG = 1; and contains -- $name asin acos atan
        primitive mul $G_VAL 57.29577951308232; or return 1
    end
    return 0
end

function evaluate_line
    set -g G_ERR 'Error: syntax'
    set -g G_POS 1
    tokenize "$argv[1]"; or return 1
    parse_program; or return 1
    primitive number "$G_VAL"; or return 1
    set -g G_ANS "$G_VAL"
    echo $G_VAL
end

set -l expression
while test (count $argv) -gt 0
    switch "$argv[1]"
        case --deg
            set -g G_DEG 1
        case --ans
            set -e argv[1]
            if not validate_number "$argv[1]"
                echo 'Error: syntax' >&2
                exit 1
            end
            set -g G_ANS "$argv[1]"
        case '*'
            if set -q expression[1]
                echo 'Error: syntax' >&2
                exit 1
            end
            set expression "$argv[1]"
    end
    set -e argv[1]
end
if set -q expression[1]
    if not evaluate_line "$expression"
        echo "$G_ERR" >&2
        exit 1
    end
    exit 0
end
while read -l line
    set line (string trim -- "$line")
    test -n "$line"; or break
    switch "$line"
        case '#deg'
            set -g G_DEG 1
        case '#rad'
            set -g G_DEG 0
        case '#ans *'
            set -l value (string trim -- (string sub -s 6 -- "$line"))
            if validate_number "$value"
                set -g G_ANS "$value"
            else
                echo 'Error: syntax'
            end
        case '*'
            evaluate_line "$line"; or echo "$G_ERR"
    end
end
exit 0
