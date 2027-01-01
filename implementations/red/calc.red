Red []

; Polycalc scientific calculator implemented independently in Red 0.6.6.
; Tokenization, recursive-descent parsing, evaluation and formatting are all
; performed here.  The thin Python launcher only bridges process I/O because
; the Red CLI has no stderr port and reports script errors on stdout.

; ---- State and constants ----

calc-deg: false
calc-ans: 0.0

c-pi: 3.14159265358979323846
c-e: 2.71828182845904523536
c-tau: 6.28318530717958647692
c-phi: 1.61803398874989484820
c-deg-to-rad: c-pi / 180.0
c-rad-to-deg: 180.0 / c-pi
c-ln2: 0.6931471805599453

tk-num: 1
tk-ident: 2
tk-op: 3
tk-lparen: 4
tk-rparen: 5

calc-directive-tag: 'directive
calc-const-names: ["pi" "e" "tau" "phi" "ans"]
calc-function-names: [
    "sqrt" "cbrt" "abs" "ln" "log" "log2" "exp"
    "sin" "cos" "tan" "asin" "acos" "atan"
    "sinh" "cosh" "tanh" "asinh" "acosh" "atanh"
    "floor" "ceil" "round"
]

p-tokens: []
p-len: 0
p-pos: 1

; ---- Basic helpers ----

calc-space?: func [c] [
    any [
        c = #" "
        c = #"^-"
        c = #"^M"
        c = #"^J"
        c = #"^L"
        c = #"^K"
    ]
]

calc-digit?: func [c] [
    not (none? (find/case "0123456789" c))
]

calc-ident-start?: func [c] [
    not (none? (find/case "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_" c))
]

calc-ident-char?: func [c] [
    not (none? (find/case "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_" c))
]

calc-fail: func [kind] [
    throw reduce ['calc-error kind]
]

calc-finite?: func [x] [
    all [(x = x) ((x - x) = 0.0)]
]

calc-check: func [x] [
    either calc-finite? x [x] [calc-fail "overflow"]
]

calc-trim: func [s /local i j n] [
    n: length? s
    i: 1
    while [all [(i <= n) (calc-space? (pick s i))]] [i: i + 1]
    if i > n [return ""]
    j: n
    while [all [(j >= i) (calc-space? (pick s j))]] [j: j - 1]
    copy/part (skip s (i - 1)) (j - i + 1)
]

; ---- Tokenizer ----

calc-number-start?: func [s i /local c n] [
    c: pick s i
    n: length? s
    either calc-digit? c [
        true
    ] [
        either all [(c = #".") (i < n) (calc-digit? (pick s (i + 1)))] [true] [false]
    ]
]

calc-convert-number: func [numstr /local epos mant expo norm r val] [
    epos: find/case numstr "e"
    if none? epos [epos: find/case numstr "E"]
    either epos [
        mant: copy/part numstr ((index? epos) - 1)
        expo: copy epos
        replace/all expo "E" "e"
    ] [
        mant: copy numstr
        expo: none
    ]
    if all [((length? mant) > 0) ((first mant) = #".")] [
        insert mant "0"
    ]
    if all [((length? mant) > 0) ((last mant) = #".")] [
        append mant "0"
    ]
    if none? find mant "." [
        append mant ".0"
    ]
    norm: either expo [rejoin [mant expo]] [mant]
    r: try [to float! norm]
    either error? r [
        calc-fail "overflow"
    ] [
        val: r
        if not calc-finite? val [calc-fail "overflow"]
        val
    ]
]

calc-tokenize: func [text /local tokens n i c start j numstr val ident] [
    tokens: make block! 16
    n: length? text
    i: 1
    while [i <= n] [
        c: pick text i
        either calc-space? c [
            i: i + 1
        ] [
            either calc-number-start? text i [
                start: i
                while [all [(i <= n) (calc-digit? (pick text i))]] [
                    i: i + 1
                ]
                if all [(i <= n) ((pick text i) = #".")] [
                    i: i + 1
                    while [all [(i <= n) (calc-digit? (pick text i))]] [
                        i: i + 1
                    ]
                ]
                if all [(i <= n) (any [((pick text i) = #"e") ((pick text i) = #"E")])] [
                    j: i + 1
                    if all [(j <= n) (any [((pick text j) = #"+") ((pick text j) = #"-")])] [
                        j: j + 1
                    ]
                    if all [(j <= n) (calc-digit? (pick text j))] [
                        i: j
                        while [all [(i <= n) (calc-digit? (pick text i))]] [
                            i: i + 1
                        ]
                    ]
                ]
                numstr: copy/part (skip text (start - 1)) (i - start)
                val: calc-convert-number numstr
                append/only tokens reduce [tk-num val]
            ] [
                either calc-ident-start? c [
                    start: i
                    while [all [(i <= n) (calc-ident-char? (pick text i))]] [
                        i: i + 1
                    ]
                    ident: copy/part (skip text (start - 1)) (i - start)
                    either strict-equal? ident "mod" [
                        append/only tokens reduce [tk-op "mod"]
                    ] [
                        append/only tokens reduce [tk-ident ident]
                    ]
                ] [
                    case [
                        c = #"+" [append/only tokens reduce [tk-op "+"] i: i + 1]
                        c = #"-" [append/only tokens reduce [tk-op "-"] i: i + 1]
                        c = #"*" [append/only tokens reduce [tk-op "*"] i: i + 1]
                        c = #"/" [append/only tokens reduce [tk-op "/"] i: i + 1]
                        c = #"^^" [append/only tokens reduce [tk-op "^^"] i: i + 1]
                        c = #"!" [append/only tokens reduce [tk-op "!"] i: i + 1]
                        c = #"%" [append/only tokens reduce [tk-op "%"] i: i + 1]
                        c = #"(" [append/only tokens reduce [tk-lparen "("] i: i + 1]
                        c = #")" [append/only tokens reduce [tk-rparen ")"] i: i + 1]
                        true [calc-fail "syntax"]
                    ]
                ]
            ]
        ]
    ]
    tokens
]

; ---- Parser ----

p-type: func [/local tok] [
    either p-pos <= p-len [
        tok: pick p-tokens p-pos
        tok/1
    ] [0]
]

p-val: func [/local tok] [
    either p-pos <= p-len [
        tok: pick p-tokens p-pos
        tok/2
    ] [none]
]

p-advance: func [] [
    p-pos: p-pos + 1
]

calc-is-const: func [name] [
    not (none? (find/case calc-const-names name))
]

calc-is-func: func [name] [
    not (none? (find/case calc-function-names name))
]

calc-implicit-start?: func [/local typ val] [
    typ: p-type
    either typ = tk-lparen [
        true
    ] [
        either typ = tk-ident [
            val: p-val
            either any [calc-is-const val calc-is-func val] [true] [false]
        ] [false]
    ]
]

parse-primary: func [/local typ val name arg] [
    typ: p-type
    if typ = 0 [calc-fail "syntax"]
    if typ = tk-num [
        val: p-val
        p-advance
        return val
    ]
    if typ = tk-lparen [
        p-advance
        val: parse-expr
        if p-type <> tk-rparen [calc-fail "syntax"]
        p-advance
        return val
    ]
    if typ = tk-ident [
        name: p-val
        if calc-is-const name [
            p-advance
            return calc-const-value name
        ]
        if calc-is-func name [
            p-advance
            if p-type <> tk-lparen [calc-fail "syntax"]
            p-advance
            arg: parse-expr
            if p-type <> tk-rparen [calc-fail "syntax"]
            p-advance
            return calc-call-func name arg
        ]
        calc-fail "syntax"
    ]
    calc-fail "syntax"
]

parse-postfix: func [/local val op] [
    val: parse-primary
    while [all [((p-type) = tk-op) (any [strict-equal? (p-val) "!" strict-equal? (p-val) "%"])]] [
        op: p-val
        p-advance
        either strict-equal? op "!" [
            val: calc-factorial val
        ] [
            val: calc-div val 100.0
        ]
    ]
    val
]

parse-power: func [/local base expo] [
    base: parse-postfix
    if all [((p-type) = tk-op) (strict-equal? (p-val) "^^")] [
        p-advance
        expo: parse-unary
        return calc-pow base expo
    ]
    base
]

parse-unary: func [/local op val] [
    if all [((p-type) = tk-op) (any [strict-equal? (p-val) "+" strict-equal? (p-val) "-"])] [
        op: p-val
        p-advance
        val: parse-unary
        either strict-equal? op "-" [
            if val = 0.0 [return 0.0]
            return negate val
        ] [
            return val
        ]
    ]
    parse-power
]

parse-term: func [/local left right op typ done] [
    left: parse-unary
    done: false
    while [not done] [
        typ: p-type
        either typ = 0 [
            done: true
        ] [
            either all [(typ = tk-op) (any [strict-equal? (p-val) "*" strict-equal? (p-val) "/" strict-equal? (p-val) "mod"])] [
                op: p-val
                p-advance
                right: parse-unary
                either strict-equal? op "*" [
                    left: calc-mul left right
                ] [
                    either strict-equal? op "/" [
                        left: calc-div left right
                    ] [
                        left: calc-mod left right
                    ]
                ]
            ] [
                either calc-implicit-start? [
                    right: parse-unary
                    left: calc-mul left right
                ] [
                    done: true
                ]
            ]
        ]
    ]
    left
]

parse-expr: func [/local left right op typ done] [
    left: parse-term
    done: false
    while [not done] [
        typ: p-type
        either all [(typ = tk-op) (any [strict-equal? (p-val) "+" strict-equal? (p-val) "-"])] [
            op: p-val
            p-advance
            right: parse-term
            either strict-equal? op "+" [
                left: calc-add left right
            ] [
                left: calc-sub left right
            ]
        ] [
            done: true
        ]
    ]
    left
]

; ---- Arithmetic with error checking ----

calc-add: func [a b /local r] [
    r: try [a + b]
    either error? r [calc-fail "overflow"] [calc-check r]
]

calc-sub: func [a b /local r] [
    r: try [a - b]
    either error? r [calc-fail "overflow"] [calc-check r]
]

calc-mul: func [a b /local r] [
    r: try [a * b]
    either error? r [calc-fail "overflow"] [calc-check r]
]

calc-div: func [a b /local r] [
    if b = 0.0 [calc-fail "division by zero"]
    r: try [a / b]
    either error? r [calc-fail "overflow"] [calc-check r]
]

calc-mod: func [a b /local r] [
    if b = 0.0 [calc-fail "division by zero"]
    r: try [remainder a b]
    either error? r [calc-fail "overflow"] [calc-check r]
]

calc-pow: func [a b /local r m odd] [
    if all [(a = 0.0) (b = 0.0)] [return 1.0]
    if all [(a = 0.0) (b < 0.0)] [calc-fail "domain"]
    either a < 0.0 [
        if b <> (round/floor b) [calc-fail "domain"]
        if b = 0.0 [return 1.0]
        odd: (remainder b 2.0) <> 0.0
        m: negate a
        r: try [power m b]
        if error? r [calc-fail "overflow"]
        r: calc-check r
        either odd [negate r] [r]
    ] [
        r: try [power a b]
        if error? r [calc-fail "overflow"]
        calc-check r
    ]
]

calc-factorial: func [x /local n acc i] [
    if x < 0.0 [calc-fail "domain"]
    if x <> (round/floor x) [calc-fail "domain"]
    if x > 170.0 [calc-fail "overflow"]
    n: to integer! x
    acc: 1.0
    i: 2
    while [i <= n] [
        acc: acc * i
        i: i + 1
    ]
    calc-check acc
]

; ---- Functions ----

calc-sqrt: func [x /local r] [
    if x < 0.0 [calc-fail "domain"]
    r: try [sqrt x]
    either error? r [calc-fail "overflow"] [calc-check r]
]

calc-cbrt: func [x /local neg y r] [
    if x = 0.0 [return 0.0]
    neg: x < 0.0
    if neg [x: negate x]
    r: try [power x (1.0 / 3.0)]
    either error? r [calc-fail "overflow"] [y: r]
    if not calc-finite? y [calc-fail "overflow"]
    loop 3 [
        y: ((2.0 * y) + (x / (y * y))) / 3.0
    ]
    y: calc-check y
    either neg [negate y] [y]
]

calc-abs: func [x /local r] [
    r: try [absolute x]
    either error? r [calc-fail "overflow"] [calc-check r]
]

calc-ln: func [x /local r] [
    if x <= 0.0 [calc-fail "domain"]
    r: try [log-e x]
    either error? r [calc-fail "overflow"] [calc-check r]
]

calc-log: func [x /local r] [
    if x <= 0.0 [calc-fail "domain"]
    r: try [log-10 x]
    either error? r [calc-fail "overflow"] [calc-check r]
]

calc-log2: func [x /local r] [
    if x <= 0.0 [calc-fail "domain"]
    r: try [log-2 x]
    either error? r [calc-fail "overflow"] [calc-check r]
]

calc-exp: func [x /local r] [
    r: try [exp x]
    either error? r [calc-fail "overflow"] [calc-check r]
]

calc-sin: func [x /local r] [
    if calc-deg [x: x * c-deg-to-rad]
    r: try [sin x]
    either error? r [calc-fail "overflow"] [calc-check r]
]

calc-cos: func [x /local r] [
    if calc-deg [x: x * c-deg-to-rad]
    r: try [cos x]
    either error? r [calc-fail "overflow"] [calc-check r]
]

calc-tan: func [x /local r] [
    if calc-deg [x: x * c-deg-to-rad]
    r: try [tan x]
    either error? r [calc-fail "overflow"] [calc-check r]
]

calc-asin: func [x /local r] [
    if any [(x < -1.0) (x > 1.0)] [calc-fail "domain"]
    r: try [asin x]
    either error? r [calc-fail "overflow"] [
        r: calc-check r
        if calc-deg [r: r * c-rad-to-deg]
        calc-check r
    ]
]

calc-acos: func [x /local r] [
    if any [(x < -1.0) (x > 1.0)] [calc-fail "domain"]
    r: try [acos x]
    either error? r [calc-fail "overflow"] [
        r: calc-check r
        if calc-deg [r: r * c-rad-to-deg]
        calc-check r
    ]
]

calc-atan: func [x /local r] [
    r: try [atan x]
    either error? r [calc-fail "overflow"] [
        r: calc-check r
        if calc-deg [r: r * c-rad-to-deg]
        calc-check r
    ]
]

calc-sinh: func [x /local ax x2 r ex] [
    if x = 0.0 [return 0.0]
    ax: absolute x
    either ax < 0.5 [
        x2: x * x
        r: 1.0 + (x2 / 156.0)
        r: 1.0 + ((x2 / 110.0) * r)
        r: 1.0 + ((x2 / 72.0) * r)
        r: 1.0 + ((x2 / 42.0) * r)
        r: 1.0 + ((x2 / 20.0) * r)
        r: 1.0 + ((x2 / 6.0) * r)
        r: x * r
    ] [
        ex: try [exp ax]
        if error? ex [calc-fail "overflow"]
        if not calc-finite? ex [calc-fail "overflow"]
        r: (ex - (1.0 / ex)) / 2.0
    ]
    r: calc-check r
    either x < 0.0 [negate r] [r]
]

calc-cosh: func [x /local ax x2 r ex] [
    if x = 0.0 [return 1.0]
    ax: absolute x
    either ax < 0.5 [
        x2: ax * ax
        r: 1.0 + (x2 / 132.0)
        r: 1.0 + ((x2 / 90.0) * r)
        r: 1.0 + ((x2 / 56.0) * r)
        r: 1.0 + ((x2 / 30.0) * r)
        r: 1.0 + ((x2 / 12.0) * r)
        r: 1.0 + ((x2 / 2.0) * r)
    ] [
        ex: try [exp ax]
        if error? ex [calc-fail "overflow"]
        if not calc-finite? ex [calc-fail "overflow"]
        r: (ex + (1.0 / ex)) / 2.0
    ]
    calc-check r
]

calc-tanh: func [x /local ax a r] [
    if x = 0.0 [return 0.0]
    if x > 20.0 [return 1.0]
    if x < -20.0 [return -1.0]
    ax: absolute x
    either ax < 0.5 [
        r: (calc-sinh x) / (calc-cosh x)
    ] [
        a: exp (2.0 * x)
        r: (a - 1.0) / (a + 1.0)
    ]
    calc-check r
]

calc-asinh: func [x /local neg ax y] [
    if x = 0.0 [return 0.0]
    neg: x < 0.0
    ax: absolute x
    either ax > 1e150 [
        y: (log-e ax) + c-ln2
    ] [
        y: log-e (ax + sqrt ((ax * ax) + 1.0))
    ]
    y: calc-check y
    either neg [negate y] [y]
]

calc-acosh: func [x /local y] [
    if x < 1.0 [calc-fail "domain"]
    if x = 1.0 [return 0.0]
    either x > 1e150 [
        y: (log-e x) + c-ln2
    ] [
        y: log-e (x + sqrt ((x * x) - 1.0))
    ]
    calc-check y
]

calc-atanh: func [x /local y] [
    if any [(x <= -1.0) (x >= 1.0)] [calc-fail "domain"]
    if x = 0.0 [return 0.0]
    y: 0.5 * log-e ((1.0 + x) / (1.0 - x))
    calc-check y
]

calc-floor: func [x /local r] [
    r: try [round/floor x]
    either error? r [calc-fail "overflow"] [calc-check r]
]

calc-ceil: func [x /local r] [
    r: try [round/ceiling x]
    either error? r [calc-fail "overflow"] [calc-check r]
]

calc-round: func [x /local f c] [
    either x >= 0.0 [
        f: round/floor x
        if (x - f) >= 0.5 [f: f + 1.0]
        calc-check f
    ] [
        c: round/ceiling x
        if (c - x) >= 0.5 [c: c - 1.0]
        calc-check c
    ]
]

calc-const-value: func [name] [
    case [
        strict-equal? name "pi" [c-pi]
        strict-equal? name "e" [c-e]
        strict-equal? name "tau" [c-tau]
        strict-equal? name "phi" [c-phi]
        strict-equal? name "ans" [calc-ans]
        true [calc-fail "syntax"]
    ]
]

calc-call-func: func [name arg] [
    case [
        strict-equal? name "sqrt" [calc-sqrt arg]
        strict-equal? name "cbrt" [calc-cbrt arg]
        strict-equal? name "abs" [calc-abs arg]
        strict-equal? name "ln" [calc-ln arg]
        strict-equal? name "log" [calc-log arg]
        strict-equal? name "log2" [calc-log2 arg]
        strict-equal? name "exp" [calc-exp arg]
        strict-equal? name "sin" [calc-sin arg]
        strict-equal? name "cos" [calc-cos arg]
        strict-equal? name "tan" [calc-tan arg]
        strict-equal? name "asin" [calc-asin arg]
        strict-equal? name "acos" [calc-acos arg]
        strict-equal? name "atan" [calc-atan arg]
        strict-equal? name "sinh" [calc-sinh arg]
        strict-equal? name "cosh" [calc-cosh arg]
        strict-equal? name "tanh" [calc-tanh arg]
        strict-equal? name "asinh" [calc-asinh arg]
        strict-equal? name "acosh" [calc-acosh arg]
        strict-equal? name "atanh" [calc-atanh arg]
        strict-equal? name "floor" [calc-floor arg]
        strict-equal? name "ceil" [calc-ceil arg]
        strict-equal? name "round" [calc-round arg]
        true [calc-fail "syntax"]
    ]
]

; ---- Formatting ----

calc-strip-mant: func [m /local i] [
    if none? find m "." [return m]
    i: length? m
    while [all [(i > 0) ((pick m i) = #"0")]] [i: i - 1]
    if all [(i > 0) ((pick m i) = #".")] [i: i - 1]
    copy/part m i
]

calc-format: func [x /local s epos mant expo] [
    if x = 0.0 [return "0"]
    s: copy mold x
    replace/all s "E" "e"
    epos: find s "e"
    either epos [
        mant: copy/part s ((index? epos) - 1)
        expo: copy epos
        mant: calc-strip-mant mant
        rejoin [mant expo]
    ] [
        calc-strip-mant s
    ]
]

; ---- Expression evaluation ----

calc-eval-core: func [text /local n toks t1 t2 t3 name len val result pbal tk] [
    text: calc-trim text
    n: length? text
    if n = 0 [calc-fail "syntax"]
    if (pick text 1) = #"#" [
        toks: calc-tokenize (copy/part (skip text 1) (n - 1))
        if (length? toks) = 0 [calc-fail "syntax"]
        t1: first toks
        if t1/1 <> tk-ident [calc-fail "syntax"]
        name: t1/2
        len: length? toks
        case [
            strict-equal? name "deg" [
                if len <> 1 [calc-fail "syntax"]
                calc-deg: true
                return calc-directive-tag
            ]
            strict-equal? name "rad" [
                if len <> 1 [calc-fail "syntax"]
                calc-deg: false
                return calc-directive-tag
            ]
            strict-equal? name "ans" [
                either len = 2 [
                    t2: second toks
                    if t2/1 <> tk-num [calc-fail "syntax"]
                    val: t2/2
                ] [
                    either len = 3 [
                        t2: second toks
                        t3: third toks
                        if t2/1 <> tk-op [calc-fail "syntax"]
                        if not any [strict-equal? t2/2 "-" strict-equal? t2/2 "+"] [calc-fail "syntax"]
                        if t3/1 <> tk-num [calc-fail "syntax"]
                        val: t3/2
                        if strict-equal? t2/2 "-" [val: negate val]
                    ] [
                        calc-fail "syntax"
                    ]
                ]
                if val = 0.0 [val: 0.0]
                calc-ans: val
                return calc-directive-tag
            ]
            true [calc-fail "syntax"]
        ]
    ]
    toks: calc-tokenize text
    if (length? toks) = 0 [calc-fail "syntax"]
    ; Iterative parenthesis-balance pre-check: unbalanced input is syntax, never overflow.
    ; Prevents deep unclosed parens from exhausting recursive parser stack before EOF check.
    pbal: 0
    foreach tk toks [
        if tk/1 = tk-lparen [pbal: pbal + 1]
        if tk/1 = tk-rparen [pbal: pbal - 1]
        if pbal < 0 [calc-fail "syntax"]
    ]
    if pbal <> 0 [calc-fail "syntax"]
    p-tokens: toks
    p-len: length? toks
    p-pos: 1
    result: parse-expr
    if p-pos <= p-len [calc-fail "syntax"]
    if integer? result [result: to float! result]
    if result = 0.0 [result: 0.0]
    if not calc-finite? result [calc-fail "overflow"]
    calc-ans: result
    result
]

calc-eval: func [text /local r e] [
    r: catch [
        e: try [calc-eval-core text]
        either error? e [calc-fail "overflow"] [e]
    ]
    either all [block? r (first r) = 'calc-error] [
        r/2
    ] [
        r
    ]
]

; ---- Command line and stdin ----

calc-parse-number-arg: func [s /local toks n t1 t2 val] [
    toks: calc-tokenize s
    n: length? toks
    either n = 1 [
        t1: first toks
        if t1/1 <> tk-num [calc-fail "syntax"]
        val: t1/2
    ] [
        either n = 2 [
            t1: first toks
            t2: second toks
            if t1/1 <> tk-op [calc-fail "syntax"]
            if not any [strict-equal? t1/2 "-" strict-equal? t1/2 "+"] [calc-fail "syntax"]
            if t2/1 <> tk-num [calc-fail "syntax"]
            val: t2/2
            if strict-equal? t1/2 "-" [val: negate val]
        ] [
            calc-fail "syntax"
        ]
    ]
    if val = 0.0 [val: 0.0]
    val
]

calc-parse-cli: func [args /local i n arg expr val] [
    expr: none
    i: 1
    n: length? args
    while [i <= n] [
        arg: pick args i
        either strict-equal? arg "--deg" [
            calc-deg: true
            i: i + 1
        ] [
            either strict-equal? arg "--rad" [
                calc-deg: false
                i: i + 1
            ] [
                either strict-equal? arg "--ans" [
                    if i >= n [calc-fail "syntax"]
                    val: calc-parse-number-arg (pick args (i + 1))
                    calc-ans: val
                    i: i + 2
                ] [
                    if not (none? expr) [calc-fail "syntax"]
                    expr: arg
                    i: i + 1
                ]
            ]
        ]
    ]
    expr
]

calc-print-err: func [kind] [
    print rejoin ["Error: " kind]
]

calc-run-expr: func [expr /local r] [
    r: calc-eval expr
    either number? r [
        print calc-format r
        quit/return 0
    ] [
        either string? r [
            calc-print-err r
            quit/return 1
        ] [
            quit/return 0
        ]
    ]
]

calc-run-stdin: func [/local line r done] [
    done: false
    while [not done] [
        line: try [input]
        if any [error? line none? line] [done: true]
        if not done [
            line: calc-trim line
            if (length? line) = 0 [done: true]
        ]
        if not done [
            r: calc-eval line
            if number? r [print calc-format r]
            if string? r [print rejoin ["Error: " r]]
        ]
    ]
    quit/return 0
]

calc-main: func [/local args r expr] [
    args: system/options/args
    if none? args [args: copy []]
    r: catch [reduce [true calc-parse-cli args]]
    if not block? r [
        calc-print-err "overflow"
        quit/return 1
    ]
    either all [(first r) = 'calc-error] [
        calc-print-err r/2
        quit/return 1
    ] [
        expr: r/2
        either none? expr [
            calc-run-stdin
        ] [
            calc-run-expr expr
        ]
    ]
]

calc-main
