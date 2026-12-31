#lang racket/base

;; Polycalc engineering calculator - Racket implementation.
;; Hand-written tokenizer and recursive-descent evaluator using inexact doubles.

(require racket/string racket/math)

(struct calc-error (kind) #:transparent)
(define (fail kind) (raise (calc-error kind)))

(struct tok (kind val) #:transparent)
(struct parser (tokens [pos #:mutable] ans deg))

(define pi-val 3.141592653589793)
(define e-val 2.718281828459045)
(define tau-val 6.283185307179586)
(define phi-val 1.618033988749895)
(define rad-factor (/ pi-val 180.0))
(define deg-factor (/ 180.0 pi-val))

(define (finite x)
  (if (and (real? x) (not (nan? x)) (not (infinite? x)))
      (exact->inexact x)
      (fail "overflow")))

(define (digit? ch) (and (char>=? ch #\0) (char<=? ch #\9)))
(define (id-start? ch) (or (char-alphabetic? ch) (char=? ch #\_)))
(define (id-char? ch) (or (char-alphabetic? ch) (digit? ch) (char=? ch #\_)))

(define (scan-number s i n)
  ;; Integer digits
  (let loop-a ([k i])
    (if (and (< k n) (digit? (string-ref s k)))
        (loop-a (add1 k))
        (let ([after-frac
               (if (and (< k n) (char=? (string-ref s k) #\.))
                   (let loop-b ([j (add1 k)])
                     (if (and (< j n) (digit? (string-ref s j)))
                         (loop-b (add1 j))
                         j))
                   k)])
          (let ([eidx after-frac])
            (if (and (< eidx n)
                     (let ([c (string-ref s eidx)]) (or (char=? c #\e) (char=? c #\E))))
                (let* ([j0 (add1 eidx)]
                       [j1 (if (and (< j0 n)
                                    (let ([c (string-ref s j0)]) (or (char=? c #\+) (char=? c #\-))))
                                (add1 j0)
                                j0)])
                  (if (and (< j1 n) (digit? (string-ref s j1)))
                      (let loop-c ([m (add1 j1)])
                        (if (and (< m n) (digit? (string-ref s m))) (loop-c (add1 m)) m))
                      after-frac))
                after-frac))))))

(define (tokenize src)
  (let loop ([i 0] [acc '()])
    (if (>= i (string-length src))
        (list->vector (reverse (cons (tok 'EOF "") acc)))
        (let ([ch (string-ref src i)]
              [n (string-length src)])
          (cond
            [(char-whitespace? ch) (loop (add1 i) acc)]
            [(or (digit? ch)
                 (and (char=? ch #\.) (< (add1 i) n) (digit? (string-ref src (add1 i)))))
             (let ([end (scan-number src i n)])
               (loop end (cons (tok 'NUMBER (substring src i end)) acc)))]
            [(id-start? ch)
             (let loop-id ([j i])
               (if (and (< j n) (id-char? (string-ref src j)))
                   (loop-id (add1 j))
                   (loop j (cons (tok 'IDENT (substring src i j)) acc))))]
            [(or (char=? ch #\+) (char=? ch #\-) (char=? ch #\*)
                 (char=? ch #\/) (char=? ch #\^))
             (loop (add1 i) (cons (tok 'OP (string ch)) acc))]
            [(char=? ch #\() (loop (add1 i) (cons (tok 'LPAREN "(") acc))]
            [(char=? ch #\)) (loop (add1 i) (cons (tok 'RPAREN ")") acc))]
            [(char=? ch #\!) (loop (add1 i) (cons (tok 'BANG "!") acc))]
            [(char=? ch #\%) (loop (add1 i) (cons (tok 'PERCENT "%") acc))]
            [else (fail "syntax")])))))

(define (peek p) (vector-ref (parser-tokens p) (parser-pos p)))
(define (advance p)
  (let ([t (peek p)])
    (set-parser-pos! p (add1 (parser-pos p)))
    t))
(define (op? t opname) (and (eq? (tok-kind t) 'OP) (string=? (tok-val t) opname)))

(define (fmod-calc a b)
  (if (= b 0.0) (fail "division by zero")
      (finite (- a (* (truncate (/ a b)) b)))))

(define (power-calc base exponent)
  (when (and (= base 0.0) (< exponent 0.0)) (fail "domain"))
  (when (and (< base 0.0) (not (integer? exponent))) (fail "domain"))
  (let ([r (with-handlers ([exn:fail? (lambda (e) (fail "overflow"))])
             (expt base exponent))])
    (if (real? r) (finite r) (fail "domain"))))

(define (fact-calc x)
  (when (or (< x 0.0) (not (integer? x))) (fail "domain"))
  (when (> x 170.0) (fail "overflow"))
  (let ([r (for/product ([i (in-range 1 (add1 (inexact->exact (truncate x))))])
             i)])
    (finite r)))

(define (parse p)
  (when (eq? (tok-kind (peek p)) 'EOF) (fail "syntax"))
  (let ([v (parse-add p)])
    (unless (eq? (tok-kind (peek p)) 'EOF) (fail "syntax"))
    (finite v)))

(define (parse-add p)
  (let loop ([value (parse-mul p)])
    (let ([t (peek p)])
      (cond
        [(or (op? t "+") (op? t "-"))
         (let* ([op (tok-val (advance p))]
                [rhs (parse-mul p)])
           (loop (finite (if (string=? op "+") (+ value rhs) (- value rhs)))))]
        [else value]))))

(define (parse-mul p)
  (let loop ([value (parse-unary p)])
    (let* ([t (peek p)] [k (tok-kind t)] [v (tok-val t)])
      (cond
        [(and (eq? k 'OP) (or (string=? v "*") (string=? v "/")))
         (advance p)
         (let ([rhs (parse-unary p)])
           (cond
             [(string=? v "*") (loop (finite (* value rhs)))]
             [(= rhs 0.0) (fail "division by zero")]
             [else (loop (finite (/ value rhs)))]))]
        [(and (eq? k 'IDENT) (string=? v "mod"))
         (advance p)
         (loop (fmod-calc value (parse-unary p)))]
        [(or (eq? k 'LPAREN) (and (eq? k 'IDENT) (not (string=? v "mod"))))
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
        [(eq? (tok-kind t) 'BANG) (advance p) (loop (fact-calc value))]
        [(eq? (tok-kind t) 'PERCENT) (advance p) (loop (finite (/ value 100.0)))]
        [else value]))))

(define constants-list
  (list (cons "pi" pi-val) (cons "e" e-val) (cons "tau" tau-val) (cons "phi" phi-val)))

(define functions-list
  '("sqrt" "cbrt" "abs" "ln" "log" "log2" "exp"
    "sin" "cos" "tan" "asin" "acos" "atan"
    "sinh" "cosh" "tanh" "asinh" "acosh" "atanh"
    "floor" "ceil" "round"))

(define (parse-primary p)
  (let* ([t (peek p)] [k (tok-kind t)] [v (tok-val t)])
    (cond
      [(eq? k 'NUMBER)
       (advance p)
       (let ([num (with-handlers ([exn:fail? (lambda (e) (fail "syntax"))]) (string->number v))])
         (unless (and (number? num) (real? num)) (fail "syntax"))
         (finite num))]
      [(eq? k 'LPAREN)
       (advance p)
       (let ([value (parse-add p)])
         (unless (eq? (tok-kind (peek p)) 'RPAREN) (fail "syntax"))
         (advance p)
         value)]
      [(eq? k 'IDENT)
       (cond
         [(string=? v "ans") (advance p) (finite (parser-ans p))]
         [(assoc v constants-list string=?)
          (advance p)
          (cdr (assoc v constants-list string=?))]
         [(member v functions-list string=?)
          (advance p)
          (unless (eq? (tok-kind (peek p)) 'LPAREN) (fail "syntax"))
          (advance p)
          (let ([arg (parse-add p)])
            (unless (eq? (tok-kind (peek p)) 'RPAREN) (fail "syntax"))
            (advance p)
            (call-fn p v arg))]
         [else (fail "syntax")])]
      [else (fail "syntax")])))

(define (stable-tanh x)
  (if (>= x 0.0)
      (let ([e (exp (* -2.0 x))]) (finite (/ (- 1.0 e) (+ 1.0 e))))
      (finite (- (stable-tanh (- x))))))

(define (call-fn p name x)
  (define (nonpos-domain) (when (<= x 0.0) (fail "domain")))
  (let ([r
         (with-handlers ([calc-error? (lambda (e) (raise e))]
                         [exn:fail? (lambda (e) (fail "overflow"))])
           (cond
             [(string=? name "sqrt") (when (< x 0.0) (fail "domain")) (sqrt x)]
             [(string=? name "cbrt") (if (< x 0.0) (- (expt (- x) (/ 1.0 3.0))) (expt x (/ 1.0 3.0)))]
             [(string=? name "abs") (abs x)]
             [(string=? name "ln") (nonpos-domain) (log x)]
             [(string=? name "log") (nonpos-domain) (/ (log x) (log 10.0))]
             [(string=? name "log2") (nonpos-domain) (/ (log x) (log 2.0))]
             [(string=? name "exp") (exp x)]
             [(string=? name "sin") (sin (if (parser-deg p) (* x rad-factor) x))]
             [(string=? name "cos") (cos (if (parser-deg p) (* x rad-factor) x))]
             [(string=? name "tan") (tan (if (parser-deg p) (* x rad-factor) x))]
             [(string=? name "asin")
              (when (or (< x -1.0) (> x 1.0)) (fail "domain"))
              (let ([r (asin x)]) (if (parser-deg p) (* r deg-factor) r))]
             [(string=? name "acos")
              (when (or (< x -1.0) (> x 1.0)) (fail "domain"))
              (let ([r (acos x)]) (if (parser-deg p) (* r deg-factor) r))]
             [(string=? name "atan")
              (let ([r (atan x)]) (if (parser-deg p) (* r deg-factor) r))]
             [(string=? name "sinh") (* 0.5 (- (exp x) (exp (- x))))]
             [(string=? name "cosh") (* 0.5 (+ (exp x) (exp (- x))))]
             [(string=? name "tanh") (stable-tanh x)]
             [(string=? name "asinh")
              (if (< x 0.0)
                  (- (log (+ (- x) (sqrt (+ (* x x) 1.0)))))
                  (log (+ x (sqrt (+ (* x x) 1.0)))))]
             [(string=? name "acosh")
              (when (< x 1.0) (fail "domain"))
              (log (+ x (sqrt (- (* x x) 1.0))))]
             [(string=? name "atanh")
              (when (or (<= x -1.0) (>= x 1.0)) (fail "domain"))
              (* 0.5 (log (/ (+ 1.0 x) (- 1.0 x))))]
             [(string=? name "floor") (floor x)]
             [(string=? name "ceil") (ceiling x)]
             [(string=? name "round") (if (>= x 0.0) (floor (+ x 0.5)) (ceiling (- x 0.5)))]
             [else (fail "syntax")]))])
    (finite r)))

(define (evaluate expr ans deg)
  (parse (parser (tokenize expr) 0 (finite ans) deg)))

(define (format-number value)
  (cond
    [(= value 0.0) "0"]
    [(and (integer? value) (< (abs value) 1e16))
     (number->string (inexact->exact (truncate value)))]
    [else (number->string value)]))

(define (parse-number-text txt)
  (let ([num (with-handlers ([exn:fail? (lambda (e) #f)]) (string->number txt))])
    (if (and (number? num) (real? num) (not (nan? num)) (not (infinite? num)))
        (exact->inexact num)
        #f)))

(define (die kind)
  (displayln (string-append "Error: " kind) (current-error-port))
  (exit 1))

(define (apply-directive line deg ans)
  (let ([parts (string-split line)])
    (if (null? parts)
        (values deg ans)
        (let ([directive (string-downcase (car parts))])
          (cond
            [(string=? directive "#deg") (values #t ans)]
            [(string=? directive "#rad") (values #f ans)]
            [(and (string=? directive "#ans") (>= (length parts) 2))
             (let ([n (parse-number-text (cadr parts))])
               (values deg (if n n ans)))]
            [else (values deg ans)])))))

(define (run-stdin deg ans)
  (let loop ([deg deg] [ans ans])
    (let ([raw (read-line (current-input-port) 'any)])
      (unless (eof-object? raw)
        (let ([line (string-trim raw)])
          (cond
            [(string=? line "") (exit 0)]
            [(string-prefix? line "#")
             (let-values ([(ndg nans) (apply-directive line deg ans)])
               (loop ndg nans))]
            [else
             (let ([res (with-handlers ([calc-error? (lambda (e) e)]) (evaluate line ans deg))])
               (if (calc-error? res)
                   (displayln (string-append "Error: " (calc-error-kind res)))
                   (begin (displayln (format-number res)) (set! ans res)))
               (flush-output (current-output-port))
               (loop deg ans))]))))))

(define argv (vector->list (current-command-line-arguments)))

(let loop ([args argv] [deg #f] [ans 0.0] [pos '()])
  (if (null? args)
      (if (null? pos)
          (run-stdin deg ans)
          (let ([expr (string-join (reverse pos) " ")])
            (with-handlers ([calc-error? (lambda (e) (die (calc-error-kind e)))])
              (let ([result (evaluate expr ans deg)])
                (displayln (format-number result))
                (exit 0)))))
      (let ([arg (car args)] [rest (cdr args)])
        (cond
          [(string=? arg "--deg") (loop rest #t ans pos)]
          [(string=? arg "--rad") (loop rest #f ans pos)]
          [(string=? arg "--ans")
           (if (null? rest)
               (die "syntax")
               (let ([n (parse-number-text (car rest))])
                 (if n (loop (cdr rest) deg n pos) (die "syntax"))))]
          [(or (string=? arg "--help") (string=? arg "-h"))
           (displayln "Usage: racket calc.rkt [--deg] [--rad] [--ans N] [expr]")
           (exit 0)]
          [else (loop rest deg ans (cons arg pos))]))))
