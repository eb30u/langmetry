;; Polycalc calculator in standard R6RS Scheme (Petite Chez Scheme 8.4).
;; Hand-written tokenizer and recursive-descent parser using flonum arithmetic.

(import (rnrs))

(define pi-val 3.141592653589793)
(define e-val 2.718281828459045)
(define tau-val 6.283185307179586)
(define phi-val 1.618033988749895)
(define rad-factor (/ pi-val 180.0))
(define deg-factor (/ 180.0 pi-val))
(define log10-val (log 10.0))
(define log2-val 0.6931471805599453)
(define ln2-val 0.6931471805599453)

;; ---------------------------------------------------------------------------
;; Errors and numeric helpers
;; ---------------------------------------------------------------------------

(define (calc-error? ex)
  (and (pair? ex) (eq? (car ex) 'polycalc-error)))

(define (calc-error-kind ex)
  (cdr ex))

(define (fail kind)
  (raise (cons 'polycalc-error kind)))

(define (finite x)
  (if (and (number? x) (real? x))
      (let ([v (guard (ex [else #f]) (inexact x))])
        (if (and v (real? v) (not (nan? v)) (not (infinite? v)))
            v
            (fail "overflow")))
      (fail "overflow")))

(define (constant-value name)
  (cond
    [(string=? name "pi") pi-val]
    [(string=? name "e") e-val]
    [(string=? name "tau") tau-val]
    [(string=? name "phi") phi-val]
    [else #f]))

(define (function-name? name)
  (let loop ([lst '("sqrt" "cbrt" "abs" "ln" "log" "log2" "exp"
                    "sin" "cos" "tan" "asin" "acos" "atan"
                    "sinh" "cosh" "tanh" "asinh" "acosh" "atanh"
                    "floor" "ceil" "round")])
    (and (pair? lst)
         (or (string=? name (car lst)) (loop (cdr lst))))))

(define (factorial-calc x)
  (cond
    [(or (< x 0.0) (not (integer? x))) (fail "domain")]
    [(> x 170.0) (fail "overflow")]
    [else
     (let loop ([i 2] [acc 1.0] [n (inexact (truncate x))])
       (if (> i n)
           (finite acc)
           (loop (+ i 1) (* acc (inexact i)) n)))]))

(define (power-calc base exponent)
  (when (and (= base 0.0) (< exponent 0.0)) (fail "domain"))
  (when (and (< base 0.0) (not (integer? exponent))) (fail "domain"))
  (let ([r (guard (ex [(calc-error? ex) (raise ex)] [else (fail "overflow")])
            (expt base exponent))])
    (if (real? r) (finite r) (fail "domain"))))

(define (fmod-calc a b)
  (if (= b 0.0)
      (fail "division by zero")
      (finite (- a (* (truncate (/ a b)) b)))))

(define (cbrt-calc x)
  (let ([third 0.333333333333333333333333333333])
    (if (< x 0.0)
        (- (expt (- x) third))
        (expt x third))))

(define (sinh-calc x)
  (if (> (abs x) 350.0)
      (* (if (< x 0.0) -0.5 0.5) (exp (abs x)))
      (* 0.5 (- (exp x) (exp (- x))))))

(define (cosh-calc x)
  (if (> (abs x) 350.0)
      (* 0.5 (exp (abs x)))
      (* 0.5 (+ (exp x) (exp (- x))))))

(define (tanh-calc x)
  (if (>= x 0.0)
      (let ([e (exp (* -2.0 x))])
        (/ (- 1.0 e) (+ 1.0 e)))
      (- (tanh-calc (- x)))))

(define (asinh-calc x)
  (cond
    [(< x -0.0) (- (asinh-calc (- x)))]
    [(< x 1e-8) x]
    [(> x 1e8) (+ (log x) ln2-val)]
    [else (log (+ x (sqrt (+ (* x x) 1.0))))]))

(define (acosh-calc x)
  (when (< x 1.0) (fail "domain"))
  (if (> x 1e8)
      (+ (log x) ln2-val)
      (log (+ x (sqrt (- (* x x) 1.0))))))

(define (atanh-calc x)
  (when (or (<= x -1.0) (>= x 1.0)) (fail "domain"))
  (* 0.5 (log (/ (+ 1.0 x) (- 1.0 x)))))

(define (call-fn deg name x)
  (let ([r
         (guard (ex [(calc-error? ex) (raise ex)] [else (fail "overflow")])
           (cond
             [(string=? name "sqrt")
              (when (< x 0.0) (fail "domain"))
              (sqrt x)]
             [(string=? name "cbrt") (cbrt-calc x)]
             [(string=? name "abs") (abs x)]
             [(string=? name "ln")
              (when (<= x 0.0) (fail "domain"))
              (log x)]
             [(string=? name "log")
              (when (<= x 0.0) (fail "domain"))
              (/ (log x) log10-val)]
             [(string=? name "log2")
              (when (<= x 0.0) (fail "domain"))
              (/ (log x) log2-val)]
             [(string=? name "exp") (exp x)]
             [(string=? name "sin") (sin (if deg (* x rad-factor) x))]
             [(string=? name "cos") (cos (if deg (* x rad-factor) x))]
             [(string=? name "tan") (tan (if deg (* x rad-factor) x))]
             [(string=? name "asin")
              (when (or (< x -1.0) (> x 1.0)) (fail "domain"))
              (let ([v (asin x)]) (if deg (* v deg-factor) v))]
             [(string=? name "acos")
              (when (or (< x -1.0) (> x 1.0)) (fail "domain"))
              (let ([v (acos x)]) (if deg (* v deg-factor) v))]
             [(string=? name "atan")
              (let ([v (atan x)]) (if deg (* v deg-factor) v))]
             [(string=? name "sinh") (sinh-calc x)]
             [(string=? name "cosh") (cosh-calc x)]
             [(string=? name "tanh") (tanh-calc x)]
             [(string=? name "asinh") (asinh-calc x)]
             [(string=? name "acosh") (acosh-calc x)]
             [(string=? name "atanh") (atanh-calc x)]
             [(string=? name "floor") (floor x)]
             [(string=? name "ceil") (ceiling x)]
             [(string=? name "round")
              (if (>= x 0.0) (floor (+ x 0.5)) (ceiling (- x 0.5)))]
             [else (fail "syntax")]))])
    (finite r)))

;; ---------------------------------------------------------------------------
;; Tokenizer
;; ---------------------------------------------------------------------------

(define (digit? ch) (and (char>=? ch #\0) (char<=? ch #\9)))
(define (id-start? ch) (or (char-alphabetic? ch) (char=? ch #\_)))
(define (id-char? ch) (or (char-alphabetic? ch) (digit? ch) (char=? ch #\_)))

(define (tok kind val) (vector kind val))
(define (tok-kind t) (vector-ref t 0))
(define (tok-val t) (vector-ref t 1))

(define (scan-number s i n)
  (let loop-a ([k i])
    (if (and (< k n) (digit? (string-ref s k)))
        (loop-a (+ k 1))
        (let ([after-frac
               (if (and (< k n) (char=? (string-ref s k) #\.))
                   (let loop-b ([j (+ k 1)])
                     (if (and (< j n) (digit? (string-ref s j)))
                         (loop-b (+ j 1))
                         j))
                   k)])
          (let ([eidx after-frac])
            (if (and (< eidx n)
                     (let ([c (string-ref s eidx)]) (or (char=? c #\e) (char=? c #\E))))
                (let* ([j0 (+ eidx 1)]
                       [j1 (if (and (< j0 n)
                                    (let ([c (string-ref s j0)]) (or (char=? c #\+) (char=? c #\-))))
                               (+ j0 1)
                               j0)])
                  (if (and (< j1 n) (digit? (string-ref s j1)))
                      (let loop-c ([m (+ j1 1)])
                        (if (and (< m n) (digit? (string-ref s m))) (loop-c (+ m 1)) m))
                      after-frac))
                after-frac))))))

(define (tokenize src)
  (let ([n (string-length src)])
    (let loop ([i 0] [acc '()])
      (if (>= i n)
          (list->vector (reverse (cons (tok 'eof "") acc)))
          (let ([ch (string-ref src i)])
            (cond
              [(char-whitespace? ch) (loop (+ i 1) acc)]
              [(or (digit? ch)
                   (and (char=? ch #\.) (< (+ i 1) n) (digit? (string-ref src (+ i 1)))))
               (let ([end (scan-number src i n)])
                 (loop end (cons (tok 'number (substring src i end)) acc)))]
              [(id-start? ch)
               (let loop-id ([j i])
                 (if (and (< j n) (id-char? (string-ref src j)))
                     (loop-id (+ j 1))
                     (loop j (cons (tok 'ident (substring src i j)) acc))))]
              [(or (char=? ch #\+) (char=? ch #\-) (char=? ch #\*) (char=? ch #\/) (char=? ch #\^))
               (loop (+ i 1) (cons (tok 'op (string ch)) acc))]
              [(char=? ch #\() (loop (+ i 1) (cons (tok 'lparen "(") acc))]
              [(char=? ch #\)) (loop (+ i 1) (cons (tok 'rparen ")") acc))]
              [(char=? ch #\!) (loop (+ i 1) (cons (tok 'bang "!") acc))]
              [(char=? ch #\%) (loop (+ i 1) (cons (tok 'percent "%") acc))]
              [else (fail "syntax")]))))))

;; ---------------------------------------------------------------------------
;; Parser / evaluator: state vector #(tokens pos ans deg)
;; ---------------------------------------------------------------------------

(define (make-parser tokens ans deg) (vector tokens 0 ans deg))
(define (parser-tokens p) (vector-ref p 0))
(define (parser-pos p) (vector-ref p 1))
(define (parser-ans p) (vector-ref p 2))
(define (parser-deg p) (vector-ref p 3))
(define (parser-pos-set! p v) (vector-set! p 1 v))

(define (peek p)
  (vector-ref (parser-tokens p) (parser-pos p)))

(define (advance p)
  (let ([t (peek p)])
    (parser-pos-set! p (+ (parser-pos p) 1))
    t))

(define (op? t name)
  (and (eq? (tok-kind t) 'op) (string=? (tok-val t) name)))

(define (expect-kind p kind)
  (if (eq? (tok-kind (peek p)) kind)
      (advance p)
      (fail "syntax")))

(define (evaluate expr ans deg)
  (let* ([tokens (tokenize expr)]
         [p (make-parser tokens ans deg)])
    (when (eq? (tok-kind (peek p)) 'eof) (fail "syntax"))
    (let ([value (parse-add p)])
      (unless (eq? (tok-kind (peek p)) 'eof) (fail "syntax"))
      (finite value))))

(define (parse-add p)
  (let loop ([value (parse-mul p)])
    (let ([t (peek p)])
      (cond
        [(op? t "+")
         (advance p)
         (loop (finite (+ value (parse-mul p))))]
        [(op? t "-")
         (advance p)
         (loop (finite (- value (parse-mul p))))]
        [else value]))))

(define (parse-mul p)
  (let loop ([value (parse-unary p)])
    (let ([t (peek p)])
      (cond
        [(op? t "*")
         (advance p)
         (loop (finite (* value (parse-unary p))))]
        [(op? t "/")
         (advance p)
         (let ([rhs (parse-unary p)])
           (when (= rhs 0.0) (fail "division by zero"))
           (loop (finite (/ value rhs))))]
        [(and (eq? (tok-kind t) 'ident) (string=? (tok-val t) "mod"))
         (advance p)
         (loop (fmod-calc value (parse-unary p)))]
        [(or (eq? (tok-kind t) 'lparen)
             (and (eq? (tok-kind t) 'ident) (not (string=? (tok-val t) "mod"))))
         (loop (finite (* value (parse-unary p))))]
        [else value]))))

(define (parse-unary p)
  (let ([t (peek p)])
    (cond
      [(op? t "+") (advance p) (parse-unary p)]
      [(op? t "-") (advance p) (finite (- (parse-unary p)))]
      [else (parse-power p)])))

(define (parse-power p)
  (let ([base (parse-postfix p)])
    (if (op? (peek p) "^")
        (begin (advance p) (power-calc base (parse-unary p)))
        base)))

(define (parse-postfix p)
  (let loop ([value (parse-primary p)])
    (let ([t (peek p)])
      (cond
        [(eq? (tok-kind t) 'bang) (advance p) (loop (factorial-calc value))]
        [(eq? (tok-kind t) 'percent) (advance p) (loop (finite (/ value 100.0)))]
        [else value]))))

(define (parse-primary p)
  (let* ([t (peek p)] [k (tok-kind t)] [v (tok-val t)])
    (cond
      [(eq? k 'number)
       (advance p)
       (let ([num (guard (ex [else (fail "syntax")]) (string->number v))])
         (if (and (number? num) (real? num)) (finite num) (fail "syntax")))]
      [(eq? k 'lparen)
       (advance p)
       (let ([value (parse-add p)])
         (expect-kind p 'rparen)
         value)]
      [(eq? k 'ident)
       (cond
         [(string=? v "ans") (advance p) (finite (parser-ans p))]
         [(constant-value v) => (lambda (cv) (advance p) cv)]
         [(function-name? v)
          (advance p)
          (expect-kind p 'lparen)
          (let ([arg (parse-add p)])
            (expect-kind p 'rparen)
            (call-fn (parser-deg p) v arg))]
         [else (fail "syntax")])]
      [else (fail "syntax")])))

;; ---------------------------------------------------------------------------
;; Formatting, CLI and stdin modes
;; ---------------------------------------------------------------------------

(define (format-number value)
  (if (= value 0.0)
      "0"
      (number->string (inexact value))))

(define (string-trim s)
  (let ([n (string-length s)])
    (let loop-start ([i 0])
      (if (and (< i n) (char-whitespace? (string-ref s i)))
          (loop-start (+ i 1))
          (let loop-end ([j n])
            (if (and (> j i) (char-whitespace? (string-ref s (- j 1))))
                (loop-end (- j 1))
                (substring s i j)))))))

(define (split-whitespace s)
  (let ([n (string-length s)])
    (let loop ([i 0] [acc '()])
      (if (>= i n)
          (reverse acc)
          (if (char-whitespace? (string-ref s i))
              (loop (+ i 1) acc)
              (let scan ([j i])
                (if (and (< j n) (not (char-whitespace? (string-ref s j))))
                    (scan (+ j 1))
                    (loop j (cons (substring s i j) acc)))))))))

(define (string-join strs sep)
  (if (null? strs)
      ""
      (let loop ([lst (cdr strs)] [acc (car strs)])
        (if (null? lst)
            acc
            (loop (cdr lst) (string-append acc sep (car lst)))))))

(define (parse-number-text txt)
  (let ([ok (let loop ([i 0] [n (string-length txt)])
              (or (>= i n)
                  (and (let ([c (string-ref txt i)])
                         (or (digit? c) (memv c '(#\+ #\- #\. #\e #\E))))
                       (loop (+ i 1) n))))])
    (if (and ok (> (string-length txt) 0))
        (guard (ex [else #f])
          (let ([num (string->number txt)])
            (if (and (number? num) (real? num))
                (let ([v (inexact num)])
                  (and (not (nan? v)) (not (infinite? v)) v))
                #f)))
        #f)))

(define (die kind)
  (display (string-append "Error: " kind "\n") (current-error-port))
  (flush-output-port (current-error-port))
  (exit 1))

(define (apply-directive line deg ans)
  (let ([parts (split-whitespace line)])
    (if (null? parts)
        (values deg ans)
        (let ([directive (string-downcase (car parts))])
          (cond
            [(string=? directive "#deg") (values #t ans)]
            [(string=? directive "#rad") (values #f ans)]
            [(and (string=? directive "#ans") (pair? (cdr parts)))
             (let ([n (parse-number-text (cadr parts))])
               (values deg (if n n ans)))]
            [else (values deg ans)])))))

(define (run-stdin deg ans)
  (let loop ([deg deg] [ans ans])
    (let ([raw (get-line (current-input-port))])
      (if (eof-object? raw)
          (begin (flush-output-port (current-output-port)) (exit 0))
          (let ([line (string-trim raw)])
            (cond
              [(string=? line "") (begin (flush-output-port (current-output-port)) (exit 0))]
              [(char=? (string-ref line 0) #\#)
               (call-with-values
                   (lambda () (apply-directive line deg ans))
                 (lambda (ndg nans) (loop ndg nans)))]
              [else
               (let ([outcome
                      (guard (ex [(calc-error? ex) (cons 'err (calc-error-kind ex))]
                                 [else (cons 'err "syntax")])
                        (cons 'ok (evaluate line ans deg)))])
                 (if (eq? (car outcome) 'ok)
                     (begin
                       (display (format-number (cdr outcome)))
                       (newline)
                       (flush-output-port (current-output-port))
                       (loop deg (cdr outcome)))
                     (begin
                       (display (string-append "Error: " (cdr outcome) "\n"))
                       (flush-output-port (current-output-port))
                       (loop deg ans))))]))))))

(define (run-single expr ans deg)
  (let ([outcome
         (guard (ex [(calc-error? ex) (cons 'err (calc-error-kind ex))]
                    [else (cons 'err "overflow")])
           (cons 'ok (evaluate expr ans deg)))])
    (if (eq? (car outcome) 'ok)
        (begin
          (display (format-number (cdr outcome)))
          (newline)
          (flush-output-port (current-output-port))
          (exit 0))
        (die (cdr outcome)))))

(let* ([cl (command-line)]
       [argv (if (or (null? cl) (not (string? (car cl)))) cl (cdr cl))])
  (let loop ([args argv] [deg #f] [ans 0.0] [pos '()])
    (if (null? args)
        (if (null? pos)
            (run-stdin deg ans)
            (run-single (string-join (reverse pos) " ") ans deg))
        (let ([arg (car args)] [rest (cdr args)])
          (cond
            [(string=? arg "--deg") (loop rest #t ans pos)]
            [(string=? arg "--rad") (loop rest #f ans pos)]
            [(string=? arg "--ans")
             (if (null? rest)
                 (die "syntax")
                 (let ([n (parse-number-text (car rest))])
                   (if n
                       (loop (cdr rest) deg n pos)
                       (die "syntax"))))]
            [(or (string=? arg "--help") (string=? arg "-h"))
             (display "Usage: scheme-script calc.ss [--deg] [--rad] [--ans N] [expr]\n")
             (flush-output-port (current-output-port))
             (exit 0)]
            [else (loop rest deg ans (cons arg pos))])))))
