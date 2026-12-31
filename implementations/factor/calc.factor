! Polycalc expression evaluator in Factor 0.102.
! Hand-written tokenizer, recursive-descent parser and evaluator.
USING: accessors arrays ascii combinators command-line continuations
io kernel locals math math.combinatorics math.constants math.floats
math.functions math.libm math.parser namespaces sequences splitting
strings system vectors ;
IN: scratchpad

! ---------------------------------------------------------------------------
! Errors and numeric helpers
! ---------------------------------------------------------------------------

ERROR: calc-error kind ;

: fail ( kind -- * ) calc-error ;

: finite ( x -- x )
    dup fp-special? [ drop "overflow" fail ] when ;

: try-parse-number ( str -- x/f )
    string>number
    dup [ dup integer? [ >float ] [ dup float? [ ] [ drop f ] if ] if ] [ drop f ] if ;

: parse-number-arg ( str -- x )
    try-parse-number dup [ ] [ drop "syntax" fail ] if ;

: format-number ( x -- str )
    dup zero? [ drop "0" ] [ number>string ] if ;

! ---------------------------------------------------------------------------
! Tokenizer
! ---------------------------------------------------------------------------

: ws? ( ch -- ? ) { 32 9 13 10 12 11 } member? ;

: ident-start? ( ch -- ? )
    dup CHAR: _ = [ drop t ] [ Letter? ] if ;

: ident-char? ( ch -- ? )
    dup CHAR: _ = [ drop t ] [ dup Letter? [ drop t ] [ digit? ] if ] if ;

:: scan-number ( src start -- end str )
    src length :> n
    start :> j!
    start :> k!
    [ j n < [ j src nth digit? ] [ f ] if ] [ j 1 + j! ] while
    j n < [ j src nth CHAR: . = ] [ f ] if [
        j 1 + j!
        [ j n < [ j src nth digit? ] [ f ] if ] [ j 1 + j! ] while
    ] when
    j n < [ j src nth CHAR: e = j src nth CHAR: E = or ] [ f ] if [
        j 1 + k!
        k n < [ k src nth CHAR: + = k src nth CHAR: - = or ] [ f ] if [
            k 1 + k!
        ] when
        k n < [ k src nth digit? ] [ f ] if [
            k 1 + j!
            [ j n < [ j src nth digit? ] [ f ] if ] [ j 1 + j! ] while
        ] when
    ] when
    j start j src subseq ;

:: scan-ident ( src start -- end str )
    src length :> n
    start :> j!
    [ j n < [ j src nth ident-char? ] [ f ] if ] [ j 1 + j! ] while
    j start j src subseq ;

: <tok> ( kind value -- tok ) 2array ;
: push-tok ( out kind value -- ) <tok> suffix! drop ;
: tok-kind ( tok -- kind ) first ;
: tok-val ( tok -- value ) second ;

:: tokenize ( src -- tokens )
    src length :> n
    0 :> i!
    V{ } clone :> out
    [ i n < ] [
        i src nth :> ch
        ch ws? [
            i 1 + i!
        ] [
            ch digit? [
                src i scan-number :> ( j s )
                out "num" s push-tok
                j i!
            ] [
                ch CHAR: . = [ i 1 + n < [ i 1 + src nth digit? ] [ f ] if ] [ f ] if [
                    src i scan-number :> ( j s )
                    out "num" s push-tok
                    j i!
                ] [
                    ch ident-start? [
                        src i scan-ident :> ( j s )
                        out "id" s push-tok
                        j i!
                    ] [
                        ch CHAR: ( = [
                            out "lp" "(" push-tok i 1 + i!
                        ] [
                            ch CHAR: ) = [
                                out "rp" ")" push-tok i 1 + i!
                            ] [
                                ch CHAR: ! = [
                                    out "bang" "!" push-tok i 1 + i!
                                ] [
                                    ch CHAR: % = [
                                        out "pct" "%" push-tok i 1 + i!
                                    ] [
                                        ch "+-*/^" member? [
                                            out "op" ch 1string push-tok i 1 + i!
                                        ] [
                                            "syntax" fail
                                        ] if
                                    ] if
                                ] if
                            ] if
                        ] if
                    ] if
                ] if
            ] if
        ] if
    ] while
    out "eof" "" push-tok
    out >array ;

! ---------------------------------------------------------------------------
! Parser / evaluator
! ---------------------------------------------------------------------------

SYMBOL: p-tokens
SYMBOL: p-pos
SYMBOL: p-ans
SYMBOL: p-deg

: peek-tok ( -- tok )
    p-pos get p-tokens get nth ;

: advance-tok ( -- tok )
    p-pos get p-tokens get nth
    p-pos get 1 + p-pos set ;

: tok-kind-is? ( tok kind -- ? ) swap tok-kind = ;

: is-op? ( tok op -- ? )
    over tok-kind "op" = [ swap tok-val = ] [ 2drop f ] if ;

: is-ident? ( tok name -- ? )
    over tok-kind "id" = [ swap tok-val = ] [ 2drop f ] if ;

: constant? ( name -- ? )
    { "pi" "e" "tau" "phi" } member? ;

: constant-value ( name -- x )
    {
        { "pi" [ pi ] }
        { "e" [ e ] }
        { "tau" [ 2.0 pi * ] }
        { "phi" [ phi ] }
    } case ;

: function? ( name -- ? )
    {
        "sqrt" "cbrt" "abs" "ln" "log" "log2" "exp"
        "sin" "cos" "tan" "asin" "acos" "atan"
        "sinh" "cosh" "tanh" "asinh" "acosh" "atanh"
        "floor" "ceil" "round"
    } member? ;

:: calc-factorial ( x -- y )
    x 0.0 < [ "domain" fail ] when
    x floor x number= [ ] [ "domain" fail ] if
    x 170.0 > [ "overflow" fail ] when
    x >integer factorial >float finite ;

:: calc-pow ( base exponent -- result )
    base zero? [
        exponent zero? [ 1.0 ] [
            exponent 0.0 < [ "domain" fail ] when
            0.0
        ] if
    ] [
        base 0.0 < [
            exponent floor exponent number= [ ] [ "domain" fail ] if
        ] [ ] if
        base exponent fpow finite
    ] if ;

: call-function ( name x -- y )
    swap {
        { "sqrt" [ dup 0.0 < [ "domain" fail ] when sqrt finite ] }
        { "cbrt" [
            dup 0.0 <
            [ neg 1.0 3.0 /f fpow neg ]
            [ 1.0 3.0 /f fpow ] if finite
        ] }
        { "abs" [ abs finite ] }
        { "ln" [ dup 0.0 <= [ "domain" fail ] when log finite ] }
        { "log" [ dup 0.0 <= [ "domain" fail ] when log10 finite ] }
        { "log2" [ dup 0.0 <= [ "domain" fail ] when log 2.0 log /f finite ] }
        { "exp" [ e^ finite ] }
        { "sin" [ p-deg get [ pi * 180.0 /f ] when sin finite ] }
        { "cos" [ p-deg get [ pi * 180.0 /f ] when cos finite ] }
        { "tan" [ p-deg get [ pi * 180.0 /f ] when tan finite ] }
        { "asin" [
            dup -1.0 < [ drop "domain" fail ] when
            dup 1.0 > [ drop "domain" fail ] when
            asin p-deg get [ 180.0 * pi /f ] when finite
        ] }
        { "acos" [
            dup -1.0 < [ drop "domain" fail ] when
            dup 1.0 > [ drop "domain" fail ] when
            acos p-deg get [ 180.0 * pi /f ] when finite
        ] }
        { "atan" [
            atan p-deg get [ 180.0 * pi /f ] when finite
        ] }
        { "sinh" [ sinh finite ] }
        { "cosh" [ cosh finite ] }
        { "tanh" [ tanh finite ] }
        { "asinh" [ asinh finite ] }
        { "acosh" [ dup 1.0 < [ "domain" fail ] when acosh finite ] }
        { "atanh" [
            dup -1.0 <= [ drop "domain" fail ] when
            dup 1.0 >= [ drop "domain" fail ] when
            atanh finite
        ] }
        { "floor" [ floor finite ] }
        { "ceil" [ ceiling finite ] }
        { "round" [ round finite ] }
    } case ;

DEFER: parse-add
DEFER: parse-unary

:: parse-primary ( -- value )
    peek-tok :> t
    t tok-kind :> k
    k "num" = [
        advance-tok tok-val :> s
        s string>number :> n
        n [ n >float finite ] [ "overflow" fail ] if
    ] [
        k "lp" = [
            advance-tok drop
            parse-add :> value
            peek-tok tok-kind "rp" = [ ] [ "syntax" fail ] if
            advance-tok drop
            value
        ] [
            k "id" = [
                advance-tok tok-val :> name
                name "ans" = [
                    p-ans get >float finite
                ] [
                    name constant? [
                        name constant-value >float finite
                    ] [
                        name function? [
                            peek-tok tok-kind "lp" = [ ] [ "syntax" fail ] if
                            advance-tok drop
                            parse-add :> arg
                            peek-tok tok-kind "rp" = [ ] [ "syntax" fail ] if
                            advance-tok drop
                            name arg call-function
                        ] [
                            "syntax" fail
                        ] if
                    ] if
                ] if
            ] [
                "syntax" fail
            ] if
        ] if
    ] if ;

:: parse-postfix ( -- value )
    parse-primary :> value!
    f :> done!
    [ done not ] [
        peek-tok :> t
        t tok-kind :> k
        k "bang" = [
            advance-tok drop
            value calc-factorial value!
        ] [
            k "pct" = [
                advance-tok drop
                value 100.0 /f finite value!
            ] [
                t done!
            ] if
        ] if
    ] while
    value ;

:: parse-power ( -- value )
    parse-postfix :> base
    peek-tok :> t
    t tok-kind "op" = [ t tok-val "^" = ] [ f ] if
    [
        advance-tok drop
        parse-unary :> exponent
        base exponent calc-pow
    ] [ base ] if ;

:: parse-unary ( -- value )
    peek-tok :> t
    t tok-kind "op" = [ t tok-val "-" = t tok-val "+" = or ] [ f ] if
    [
        advance-tok tok-val :> op
        parse-unary :> v
        op "-" = [ v neg finite ] [ v ] if
    ] [ parse-power ] if ;

:: parse-mul ( -- value )
    parse-unary :> value!
    [
        peek-tok :> t
        t tok-kind :> k
        t tok-val :> v
        k "op" = [ v "*" = v "/" = or ] [ f ] if :> op?
        k "id" = [ v "mod" = ] [ f ] if :> mod?
        k "lp" = :> lp?
        k "id" = [ v "mod" = not ] [ f ] if :> imp?
        op? [ t ] [ mod? [ t ] [ lp? [ t ] [ imp? ] if ] if ] if
    ] [
        peek-tok :> t
        t tok-kind :> k
        t tok-val :> v
        k "op" = [
            advance-tok drop
            parse-unary :> rhs
            v "*" = [
                value rhs * finite value!
            ] [
                rhs zero? [ "division by zero" fail ] when
                value rhs /f finite value!
            ] if
        ] [
            k "id" = [
                v "mod" = [
                    advance-tok drop
                    parse-unary :> rhs
                    rhs zero? [ "division by zero" fail ] when
                    value rhs mod finite value!
                ] [
                    parse-unary :> rhs
                    value rhs * finite value!
                ] if
            ] [
                parse-unary :> rhs
                value rhs * finite value!
            ] if
        ] if
    ] while
    value ;

:: parse-add ( -- value )
    parse-mul :> value!
    [
        peek-tok :> t
        t tok-kind "op" = [ t tok-val "+" = t tok-val "-" = or ] [ f ] if
    ] [
        advance-tok tok-val :> op
        parse-mul :> rhs
        op "+" = [ value rhs + finite ] [ value rhs - finite ] if value!
    ] while
    value ;

: parse-all ( -- value )
    peek-tok tok-kind "eof" = [ "syntax" fail ] when
    parse-add
    peek-tok tok-kind "eof" = [ ] [ "syntax" fail ] if
    finite ;

:: eval-expr ( expr ans deg -- result )
    deg p-deg set
    ans p-ans set
    [
        expr tokenize p-tokens set
        0 p-pos set
        parse-all
    ] [
        dup calc-error? [ kind>> ] [ rethrow ] if
    ] recover ;

! ---------------------------------------------------------------------------
! CLI
! ---------------------------------------------------------------------------

:: parse-cli ( args -- deg ans pos )
    f :> deg!
    0.0 :> ans!
    V{ } clone :> pos
    0 :> i!
    args length :> n
    [ i n < ] [
        i args nth :> arg
        arg "--deg" = [
            t deg!
        ] [
            arg "--rad" = [
                f deg!
            ] [
                arg "--ans" = [
                    i 1 + n >= [ "syntax" fail ] when
                    i 1 + i!
                    i args nth parse-number-arg ans!
                ] [
                    arg "--help" = arg "-h" = or [
                        "Usage: calc.factor [--deg] [--rad] [--ans N] <expr>" print
                        0 exit
                    ] [
                        arg pos push
                    ] if
                ] if
            ] if
        ] if
        i 1 + i!
    ] while
    deg ans pos ;

:: run-stdin ( deg ans -- )
    deg :> deg!
    ans :> ans!
    f :> done!
    [ done not ] [
        readln :> raw
        raw [
            raw [ blank? ] trim :> line
            line empty? [
                t done!
            ] [
                line first CHAR: # = [
                    line " \t" split [ empty? not ] filter [ >string ] map :> words
                    words first >lower :> directive
                    directive "#deg" = [
                        t deg!
                    ] [
                        directive "#rad" = [
                            f deg!
                        ] [
                            directive "#ans" = [
                                words length 2 >= [
                                    words second try-parse-number dup [
                                        ans!
                                    ] [ drop ] if
                                ] [ ] if
                            ] [ ] if
                        ] if
                    ] if
                ] [
                    line ans deg eval-expr :> res
                    res string? [
                        "Error: " res append print flush
                    ] [
                        res format-number print flush
                        res ans!
                    ] if
                ] if
            ] if
        ] [ t done! ] if
    ] while ;

:: main ( -- )
    command-line get parse-cli :> ( deg ans pos )
    pos empty? [
        deg ans run-stdin
    ] [
        pos " " join :> expr
        expr ans deg eval-expr :> res
        res string? [
            "Error: " res append [ print flush ] with-output>error
            1 exit
        ] [
            res format-number print flush
        ] if
    ] if ;

main
