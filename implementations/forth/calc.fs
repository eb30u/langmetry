\ Gforth 0.7.3. Input is data only. Numeric intermediates live on the FP stack.
fvariable last-value
variable degrees
variable ptr
variable limit
variable word-start
variable word-len
variable symbol
256 constant literal-token
257 constant name-token
258 constant mod-token

: syntax-error -701 throw ;
: domain-error -702 throw ;
: check-range fdup fabs 1.7976931348623157e308 f<= 0= if -703 throw then ;
: denominator fdup f0= if -704 throw then ;
: step-char 1 ptr +! ;
: here-char ptr @ limit @ < if ptr @ c@ else 0 then ;
: decimal? [char] 0 [char] 9 1+ within ;
: letter? 32 or [char] a [char] z 1+ within ;
: math-sign? dup [char] + = swap [char] - = or ;
: skip-space begin here-char 1 33 within while step-char repeat ;
: digits begin here-char decimal? while step-char repeat ;
: token-text word-start @ word-len @ ;
: named token-text compare 0= ;
: save-span ptr @ word-start @ - word-len ! ;
: number-scan
    here-char [char] . = if
        step-char here-char decimal? 0= if syntax-error then digits
    else
        digits here-char [char] . = if step-char digits then
    then
    here-char 32 or [char] e = if
        ptr @ step-char here-char math-sign? if step-char then
        here-char decimal? if drop digits else ptr ! then
    then save-span literal-token symbol ! ;
: scan-next
    skip-space ptr @ word-start !
    here-char dup 0= if symbol ! exit then
    dup decimal? over [char] . = or if drop number-scan exit then
    dup letter? if
        drop begin here-char letter? while step-char repeat save-span
        s" mod" named if mod-token symbol ! exit then
        s" log" named here-char [char] 2 = and if step-char save-span then
        name-token symbol ! exit
    then symbol ! step-char ;
: start-input over + limit ! ptr ! scan-next ;
: literal-f token-text >float 0= if syntax-error then check-range ;
: read-signed start-input symbol @ [char] - = >r
    symbol @ math-sign? if scan-next then
    symbol @ literal-token <> if syntax-error then literal-f
    scan-next symbol @ if syntax-error then r> if fnegate then ;

: to-rad degrees @ if pi 180e f/ f* then ;
: to-angle degrees @ if 180e pi f/ f* then ;
: positive-only fdup f0> 0= if domain-error then ;
: unit-only fdup fabs 1e f> if domain-error then ;
: cube-root fdup f0< >r fabs 1e 3e f/ f** r> if fnegate then ;
: round-away fdup f0< >r fabs 0.5e f+ floor r> if fnegate then ;
: unary-function ( -- xt )
    s" sqrt" named if ['] fsqrt exit then
    s" cbrt" named if ['] cube-root exit then
    s" abs" named if ['] fabs exit then
    s" ln" named if ['] fln exit then
    s" log" named if ['] flog exit then
    s" log2" named if ['] fln exit then
    s" exp" named if ['] fexp exit then
    s" sin" named if ['] fsin exit then
    s" cos" named if ['] fcos exit then
    s" tan" named if ['] ftan exit then
    s" asin" named if ['] fasin exit then
    s" acos" named if ['] facos exit then
    s" atan" named if ['] fatan exit then
    s" sinh" named if ['] fsinh exit then
    s" cosh" named if ['] fcosh exit then
    s" tanh" named if ['] ftanh exit then
    s" asinh" named if ['] fasinh exit then
    s" acosh" named if ['] facosh exit then
    s" atanh" named if ['] fatanh exit then
    s" floor" named if ['] floor exit then
    s" ceil" named if ['] fnegate exit then
    s" round" named if ['] round-away exit then syntax-error ;
: apply-math { xt -- }
    xt ['] fsqrt = if fdup f0< if domain-error then then
    xt ['] fln = xt ['] flog = or if positive-only then
    xt ['] fasin = xt ['] facos = or if unit-only then
    xt ['] facosh = if fdup 1e f< if domain-error then then
    xt ['] fatanh = if fdup fabs 1e f>= if domain-error then then
    xt ['] fsin = xt ['] fcos = or xt ['] ftan = or if to-rad then
    xt execute
    xt ['] fnegate = if floor fnegate then
    xt ['] fasin = xt ['] facos = or xt ['] fatan = or if to-angle then ;
: named-value
    s" ans" named if last-value f@ true exit then
    s" e" named s" E" named or if 1e fexp true exit then
    s" pi" named if pi true exit then
    s" tau" named if pi 2e f* true exit then
    s" phi" named if 5e fsqrt 1e f+ 2e f/ true exit then false ;
: factorial-f
    fdup f0< if domain-error then
    fdup fdup floor f= 0= if domain-error then
    fdup 170e f> if -703 throw then
    f>s 1e 1+ 1 ?do i s>f f* loop ;
: power-f
    fover f0= if fdup f0< if domain-error then then
    fover f0< if fdup fdup floor f= 0= if domain-error then then f** ;
defer expression
: group-f
    symbol @ [char] ( <> if syntax-error then scan-next 0 expression
    symbol @ [char] ) <> if syntax-error then scan-next ;
: prefix-f
    symbol @ case
        [char] + of scan-next 30 expression endof
        [char] - of scan-next 30 expression fnegate endof
        [char] ( of group-f endof
        literal-token of literal-f scan-next endof
        name-token of named-value if scan-next else
            s" log2" named unary-function scan-next group-f apply-math
            if 2e fln f/ then
        then endof
        syntax-error
    endcase ;
: precedence-f
    symbol @ case
        [char] + of 10 endof [char] - of 10 endof
        [char] * of 20 endof [char] / of 20 endof mod-token of 20 endof
        name-token of 20 endof [char] ( of 20 endof
        [char] ^ of 40 endof [char] ! of 50 endof [char] % of 50 endof
        0 swap
    endcase ;
: infix-f
    symbol @ dup name-token = over [char] ( = or if drop 21 expression f* exit then
    scan-next case
        [char] + of 11 expression f+ endof [char] - of 11 expression f- endof
        [char] * of 21 expression f* endof [char] / of 21 expression denominator f/ endof
        mod-token of 21 expression denominator fmod endof
        [char] ^ of 40 expression power-f endof
        [char] ! of factorial-f endof [char] % of 100e f/ endof
    endcase ;
: parse-f { bp -- }
    prefix-f check-range
    begin precedence-f dup 0> swap bp >= and while infix-f check-range repeat ;
' parse-f is expression
: calculate start-input 0 expression symbol @ if syntax-error then
    fdup last-value f! fs. cr stdout flush-file throw ;
: error-text case
    -702 of s" Error: domain" endof -703 of s" Error: overflow" endof
    -704 of s" Error: division by zero" endof s" Error: syntax" rot
    endcase ;
create input-buffer 65536 allot
: line-action { a n -- }
    a n s" #deg" compare 0= if degrees on exit then
    a n s" #rad" compare 0= if degrees off exit then
    n 5 >= if a 5 s" #ans " compare 0= if a n 5 /string read-signed last-value f! exit then then
    a n calculate ;
: batch-f
    begin input-buffer 65536 stdin read-line throw while
        input-buffer swap -trailing dup 0= if 2drop exit then
        ['] line-action catch ?dup if >r 2drop r> error-text type cr stdout flush-file throw then
    repeat drop ;
variable argaddr
variable arglen
: run-f
    17 set-precision
    begin argc @ 1 > while
        next-arg 2dup s" --deg" compare 0= if 2drop degrees on else
        2dup s" --ans" compare 0= if 2drop next-arg read-signed last-value f! else
        argaddr @ if syntax-error then arglen ! argaddr !
        then then
    repeat
    argaddr @ if argaddr @ arglen @ calculate else batch-f then ;
: cli-f ['] run-f catch ?dup if error-text stderr write-line throw 1 (bye) then bye ;
cli-f
