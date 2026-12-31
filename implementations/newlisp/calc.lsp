;; Self-contained scientific calculator in newLISP.
;; Hand-written tokenizer and recursive-descent parser; no eval, no external tools.

(setq *c-pi* 3.1415926535897932384626433832795)
(setq *c-e* 2.7182818284590452353602874713527)
(setq *c-tau* 6.283185307179586476925286766559)
(setq *c-phi* 1.6180339887498948482045868343656)
(setq *c-ln2* 0.693147180559945309417232121458176568)
(setq *c-ln10* 2.302585092994045684017991454684364208)
(setq *c-deg2rad* 0.017453292519943295769236907684886)
(setq *c-rad2deg* 57.295779513082320876798154814105)
(setq *c-max-double* 1.7976931348623157e308)
(setq *c-two52* 4503599627370496.0)

(setq *c-const-names* (list "pi" "e" "tau" "phi" "ans"))
(setq *c-func-names*
      (list "sqrt" "cbrt" "abs" "ln" "log" "log2" "exp"
            "sin" "cos" "tan" "asin" "acos" "atan"
            "sinh" "cosh" "tanh" "asinh" "acosh" "atanh"
            "floor" "ceil" "round"))

(setq *c-ans* 0.0)
(setq *c-deg* nil)
(setq *c-err* nil)
(setq *c-tokens* (list))
(setq *c-pos* 0)
(setq *c-src* "")
(setq *c-chars* (list))
(setq *c-n* 0)

;; Error handling and numeric helpers

(define (c-fail kind)
  (if (not *c-err*) (setq *c-err* kind))
  nil)

(define (c-finite? x)
  (and (number? x)
       (= x x)
       (<= (abs x) *c-max-double*)))

(define (c-checked x)
  (if (c-finite? x) x (c-fail "overflow")))

(define (c-space? code)
  (or (= code 32) (= code 9) (= code 10)
      (= code 11) (= code 12) (= code 13)))

(define (c-digit? code)
  (and (>= code 48) (<= code 57)))

(define (c-alpha? code)
  (or (and (>= code 65) (<= code 90))
      (and (>= code 97) (<= code 122))))

(define (c-alnum? code)
  (or (c-alpha? code) (c-digit? code)))

(define (c-at i)
  (if (and (>= i 0) (< i *c-n*))
      (char (nth i *c-chars*))
      -1))

(define (c-floor-val x)
  (if (>= (abs x) *c-two52*) x (float (floor x))))

(define (c-ceil-val x)
  (if (>= (abs x) *c-two52*) x (float (ceil x))))

(define (c-integer? x)
  (if (>= (abs x) *c-two52*) true (= x (c-floor-val x))))

(define (c-with-sign val x)
  (if (< x 0.0) (sub 0.0 val) val))

(define (c-trim-ascii s)
  (let (chars (explode s) n 0 l 0 r 0)
    (setq n (length chars))
    (setq r (- n 1))
    (while (and (<= l r) (c-space? (char (nth l chars))))
      (setq l (+ l 1)))
    (while (and (>= r l) (c-space? (char (nth r chars))))
      (setq r (- r 1)))
    (if (<= l r)
        (slice s l (- (+ r 1) l))
        "")))

;; Tokenizer: tokens are (type value); ends with ("eof" "")

(define (c-exp-digits? pos)
  (let (k pos c (c-at pos))
    (cond
      ((= c 43) (setq k (+ pos 1)))
      ((= c 45) (setq k (+ pos 1))))
    (c-digit? (c-at k))))

(define (c-scan-number i)
  (let (j i start i val 0.0 raw "")
    (while (c-digit? (c-at j)) (setq j (+ j 1)))
    (if (= (c-at j) 46)
        (begin
          (setq j (+ j 1))
          (while (c-digit? (c-at j)) (setq j (+ j 1)))))
    (if (and (= (c-at j) 101) (c-exp-digits? (+ j 1)))
        (begin
          (setq j (+ j 1))
          (if (or (= (c-at j) 43) (= (c-at j) 45)) (setq j (+ j 1)))
          (while (c-digit? (c-at j)) (setq j (+ j 1)))))
    (setq raw (slice *c-src* start (- j start)))
    (setq val (float raw))
    (if (c-finite? val)
        (setq *c-tokens* (cons (list "num" val) *c-tokens*))
        (c-fail "overflow"))
    j))

(define (c-scan-ident i)
  (let (j i start i word "")
    (while (c-alnum? (c-at j)) (setq j (+ j 1)))
    (setq word (slice *c-src* start (- j start)))
    (cond
      ((= word "mod")
       (setq *c-tokens* (cons (list "op" "mod") *c-tokens*)))
      ((member word *c-const-names*)
       (setq *c-tokens* (cons (list "const" word) *c-tokens*)))
      ((member word *c-func-names*)
       (setq *c-tokens* (cons (list "func" word) *c-tokens*)))
      (true (c-fail "syntax")))
    j))

(define (c-tokenize s)
  (setq *c-err* nil)
  (setq *c-src* s)
  (setq *c-chars* (explode s))
  (setq *c-n* (length *c-chars*))
  (setq *c-tokens* (list))
  (let (i 0 c 0)
    (while (and (not *c-err*) (< i *c-n*))
      (setq c (c-at i))
      (cond
        ((c-space? c)
         (setq i (+ i 1)))
        ((c-digit? c)
         (setq i (c-scan-number i)))
        ((= c 46)
         (if (c-digit? (c-at (+ i 1)))
             (setq i (c-scan-number i))
             (c-fail "syntax")))
        ((c-alpha? c)
         (setq i (c-scan-ident i)))
        ((or (= c 43) (= c 45) (= c 42) (= c 47) (= c 94))
         (setq *c-tokens*
               (cons (list "op" (slice s i 1)) *c-tokens*))
         (setq i (+ i 1)))
        ((= c 40)
         (setq *c-tokens* (cons (list "lp" "(") *c-tokens*))
         (setq i (+ i 1)))
        ((= c 41)
         (setq *c-tokens* (cons (list "rp" ")") *c-tokens*))
         (setq i (+ i 1)))
        ((= c 33)
         (setq *c-tokens* (cons (list "fact" "!") *c-tokens*))
         (setq i (+ i 1)))
        ((= c 37)
         (setq *c-tokens* (cons (list "pct" "%") *c-tokens*))
         (setq i (+ i 1)))
        (true (c-fail "syntax"))))
  (if *c-err*
      nil
      (begin
        (setq *c-tokens* (reverse *c-tokens*))
        (setq *c-tokens* (append *c-tokens* (list (list "eof" ""))))
        *c-tokens*)))

;; Token stream helpers

)
(define (c-peek-type)
  (if (< *c-pos* (length *c-tokens*))
      (first (nth *c-pos* *c-tokens*))
      "eof"))

(define (c-peek-val)
  (if (< *c-pos* (length *c-tokens*))
      (nth 1 (nth *c-pos* *c-tokens*))
      ""))

(define (c-token-type k)
  (first (nth k *c-tokens*)))

(define (c-token-val k)
  (nth 1 (nth k *c-tokens*)))

(define (c-next)
  (if (< *c-pos* (length *c-tokens*))
      (setq *c-pos* (+ *c-pos* 1)))
  nil)

;; Arithmetic operations

(define (c-fmod-pos r d)
  (let (scaled d)
    (if (< r d)
        r
        (begin
          (while (and (<= scaled (div r 2.0)) (c-finite? (mul scaled 2.0)))
            (setq scaled (mul scaled 2.0)))
          (while (>= scaled d)
            (if (>= r scaled) (setq r (sub r scaled)))
            (setq scaled (div scaled 2.0)))
          r))))

(define (c-fmod a b)
  (let (r (c-fmod-pos (abs a) (abs b)))
    (c-checked (c-with-sign r a))))

(define (c-apply-mul op a b)
  (cond
    ((= op "*") (c-checked (mul a b)))
    ((= op "/")
     (if (= b 0.0)
         (c-fail "division by zero")
         (c-checked (div a b))))
    ((= op "mod")
     (if (= b 0.0)
         (c-fail "division by zero")
         (c-fmod a b)))
    (true (c-fail "syntax"))))

(define (c-power base expo)
  (cond
    ((or (not (c-finite? base)) (not (c-finite? expo))) (c-fail "overflow"))
    ((= base 0.0)
     (cond
       ((= expo 0.0) 1.0)
       ((> expo 0.0) 0.0)
       (true (c-fail "domain"))))
    ((= expo 0.0) 1.0)
    ((and (< base 0.0) (not (c-integer? expo))) (c-fail "domain"))
    (true (c-checked (pow base expo)))))

(define (c-factorial x)
  (cond
    ((not (c-finite? x)) (c-fail "overflow"))
    ((< x 0.0) (c-fail "domain"))
    ((not (c-integer? x)) (c-fail "domain"))
    ((> x 170.0) (c-fail "overflow"))
    (true
     (let (i 2.0 acc 1.0)
       (while (<= i x)
         (setq acc (mul acc i))
         (setq i (add i 1.0)))
       (c-checked acc)))))

(define (c-round-val x)
  (if (>= (abs x) *c-two52*)
      x
      (let (f (c-floor-val x) d 0.0)
        (setq d (sub x f))
        (cond
          ((< d 0.5) f)
          ((> d 0.5) (add f 1.0))
          ((>= x 0.0) (add f 1.0))
          (true f)))))

;; Function implementations (guarding cancellation and intermediate overflow)

(define (c-cbrt x)
  (let (ax (abs x) r 0.0)
    (if (= ax 0.0)
        0.0
        (begin
          (setq r (pow ax 0.3333333333333333))
          (if (and (> r 0.0) (c-finite? r))
              (setq r (div (add (mul 2.0 r) (div ax (mul r r))) 3.0))
              (c-fail "overflow"))
          (if *c-err*
              nil
              (c-checked (c-with-sign r x)))))))

(define (c-sinh-pos ax)
  (let (x2 (mul ax ax))
    (cond
      ((< ax 0.0001) (mul ax (add 1.0 (div x2 6.0) (div (mul x2 x2) 120.0))))
      ((> ax 700.0) (exp (sub ax *c-ln2*)))
      (true (div (sub (exp ax) (exp (sub 0.0 ax))) 2.0)))))

(define (c-cosh x)
  (letn (ax (abs x) x2 (mul ax ax))
    (cond
      ((< ax 0.0001) (add 1.0 (div x2 2.0) (div (mul x2 x2) 24.0)))
      ((> ax 700.0) (exp (sub ax *c-ln2*)))
      (true (div (add (exp ax) (exp (sub 0.0 ax))) 2.0)))))

(define (c-tanh x)
  (letn (ax (abs x) x2 (mul ax ax) r 0.0)
    (cond
      ((< ax 0.0001)
       (setq r (mul ax (sub 1.0 (div x2 3.0)) (div (mul 2.0 x2 x2) 15.0)))
       (setq r (mul ax (add 1.0 (sub 0.0 (div x2 3.0)) (div (mul 2.0 x2 x2) 15.0)))))
      ((> ax 20.0) (setq r 1.0))
      (true
       (let (e2 (exp (mul 2.0 ax)))
         (setq r (sub 1.0 (div 2.0 (add e2 1.0)))))))
    (c-checked (c-with-sign r x))))

(define (c-tanh-fixed x)
  (letn (ax (abs x) x2 (mul ax ax) r 0.0)
    (cond
      ((< ax 0.0001)
       (setq r (mul ax (add 1.0 (sub 0.0 (div x2 3.0)) (div (mul 2.0 x2 x2) 15.0)))))
      ((> ax 20.0) (setq r 1.0))
      (true
       (let (e2 (exp (mul 2.0 ax)))
         (setq r (sub 1.0 (div 2.0 (add e2 1.0)))))))
    (c-checked (c-with-sign r x))))

(define (c-asinh x)
  (letn (ax (abs x) x2 (mul ax ax) r 0.0)
    (cond
      ((< ax 0.0001)
       (setq r (mul ax (add 1.0 (sub 0.0 (div x2 6.0)) (div (mul 3.0 x2 x2) 40.0)))))
      ((> ax 1e150) (setq r (add (log ax) *c-ln2*)))
      (true (setq r (log (add ax (sqrt (add (mul ax ax) 1.0)))))))
    (c-checked (c-with-sign r x))))

(define (c-acosh x)
  (cond
    ((< x 1.0) (c-fail "domain"))
    ((= x 1.0) 0.0)
    ((> x 1e150) (c-checked (add (log x) *c-ln2*)))
    (true (c-checked (log (add x (mul (sqrt (sub x 1.0)) (sqrt (add x 1.0)))))))))

(define (c-atanh x)
  (if (or (<= x -1.0) (>= x 1.0))
      (c-fail "domain")
      (letn (ax (abs x) x2 (mul ax ax) r 0.0)
        (cond
          ((< ax 0.0001)
           (setq r (mul ax (add 1.0 (div x2 3.0) (div (mul x2 x2) 5.0)))))
          (true
           (setq r (mul 0.5 (log (div (add 1.0 ax) (sub 1.0 ax)))))))
        (c-checked (c-with-sign r x)))))

(define (c-trig-in x)
  (if *c-deg* (mul x *c-deg2rad*) x))

(define (c-trig-out r)
  (if *c-deg* (mul r *c-rad2deg*) r))

(define (c-apply-func name x)
  (cond
    ((= name "sqrt")
     (if (< x 0.0) (c-fail "domain") (c-checked (sqrt x))))
    ((= name "cbrt") (c-cbrt x))
    ((= name "abs") (c-checked (abs x)))
    ((= name "ln")
     (if (<= x 0.0) (c-fail "domain") (c-checked (log x))))
    ((= name "log")
     (if (<= x 0.0) (c-fail "domain") (c-checked (div (log x) *c-ln10*))))
    ((= name "log2")
     (if (<= x 0.0) (c-fail "domain") (c-checked (div (log x) *c-ln2*))))
    ((= name "exp") (c-checked (exp x)))
    ((= name "sin") (c-checked (sin (c-trig-in x))))
    ((= name "cos") (c-checked (cos (c-trig-in x))))
    ((= name "tan") (c-checked (tan (c-trig-in x))))
    ((= name "asin")
     (if (or (< x -1.0) (> x 1.0))
         (c-fail "domain")
         (c-checked (c-trig-out (asin x)))))
    ((= name "acos")
     (if (or (< x -1.0) (> x 1.0))
         (c-fail "domain")
         (c-checked (c-trig-out (acos x)))))
    ((= name "atan") (c-checked (c-trig-out (atan x))))
    ((= name "sinh") (c-checked (c-with-sign (c-sinh-pos (abs x)) x)))
    ((= name "cosh") (c-checked (c-cosh x)))
    ((= name "tanh") (c-tanh-fixed x))
    ((= name "asinh") (c-asinh x))
    ((= name "acosh") (c-acosh x))
    ((= name "atanh") (c-atanh x))
    ((= name "floor") (c-checked (c-floor-val x)))
    ((= name "ceil") (c-checked (c-ceil-val x)))
    ((= name "round") (c-checked (c-round-val x)))
    (true (c-fail "syntax"))))

(define (c-const-value name)
  (cond
    ((= name "pi") *c-pi*)
    ((= name "e") *c-e*)
    ((= name "tau") *c-tau*)
    ((= name "phi") *c-phi*)
    ((= name "ans") *c-ans*)
    (true (c-fail "syntax"))))

;; Recursive-descent parser
;; add -> mul (('+'|'-') mul)*
;; mul -> unary (('*'|'/'|'mod') unary | implicit unary)*
;; unary -> ('+'|'-') unary | power
;; power -> postfix ('^' unary)?        ; right associative via unary -> power
;; postfix -> primary ('!'|'%')*

(define (c-parse-add)

  (let (lhs (c-parse-mul) op "")
    (while (and (not *c-err*)
                (= (c-peek-type) "op")
                (or (= (c-peek-val) "+") (= (c-peek-val) "-")))
      (setq op (c-peek-val))
      (c-next)
      (let (rhs (c-parse-mul))
        (if (not *c-err*)
            (if (= op "+")
                (setq lhs (c-checked (add lhs rhs)))
                (setq lhs (c-checked (sub lhs rhs)))))))
    (if *c-err* nil lhs)))

(define (c-implicit-start?)
  (let (t (c-peek-type))
    (or (= t "const") (= t "func") (= t "lp"))))

(define (c-parse-mul)
  (let (lhs (c-parse-unary) t "" op "")
    (while (and (not *c-err*)
                (begin
                  (setq t (c-peek-type))
                  (or (and (= t "op")
                           (or (= (c-peek-val) "*")
                               (= (c-peek-val) "/")
                               (= (c-peek-val) "mod")))
                      (c-implicit-start?))))
      (if (= t "op")
          (begin
            (setq op (c-peek-val))
            (c-next))
          (setq op "*"))
      (let (rhs (c-parse-unary))
        (if (not *c-err*)
            (setq lhs (c-apply-mul op lhs rhs)))))
    (if *c-err* nil lhs)))

(define (c-parse-unary)
  (let (t (c-peek-type) uop "" v nil)
    (if (and (= t "op") (or (= (c-peek-val) "+") (= (c-peek-val) "-")))
        (begin
          (setq uop (c-peek-val))
          (c-next)
          (setq v (c-parse-unary))
          (if *c-err*
              nil
              (if (= uop "-") (c-checked (sub 0.0 v)) (c-checked v))))
        (c-parse-power))))

(define (c-parse-power)
  (let (base (c-parse-postfix) expo nil)
    (if (and (not *c-err*)
             (= (c-peek-type) "op")
             (= (c-peek-val) "^"))
        (begin
          (c-next)
          (setq expo (c-parse-unary))
          (if (not *c-err*)
              (setq base (c-power base expo)))))
    (if *c-err* nil base)))

(define (c-parse-postfix)
  (let (val (c-parse-primary) t "")
    (while (and (not *c-err*)
                (or (= (c-peek-type) "fact") (= (c-peek-type) "pct")))
      (setq t (c-peek-type))
      (c-next)
      (if (= t "fact")
          (setq val (c-factorial val))
          (setq val (c-checked (div val 100.0)))))
    (if *c-err* nil val)))

(define (c-parse-primary)
  (let (typ (c-peek-type) val nil name "")
    (cond
      ((= typ "num")
       (setq val (c-peek-val))
       (c-next)
       val)
      ((= typ "const")
       (setq name (c-peek-val))
       (c-next)
       (c-const-value name))
      ((= typ "lp")
       (c-next)
       (setq val (c-parse-add))
       (if (not *c-err*)
           (if (= (c-peek-type) "rp")
               (c-next)
               (c-fail "syntax")))
       (if *c-err* nil val))
      ((= typ "func")
       (setq name (c-peek-val))
       (c-next)
       (if (not (= (c-peek-type) "lp"))
           (c-fail "syntax")
           (begin
             (c-next)
             (setq val (c-parse-add))
             (if (not *c-err*)
                 (if (= (c-peek-type) "rp")
                     (c-next)
                     (c-fail "syntax")))
             (if *c-err* nil (c-apply-func name val)))))
      (true (c-fail "syntax")))))

;; Evaluation and formatting

(define (c-evaluate s)
  (setq *c-err* nil)
  (setq *c-pos* 0)
  (if (c-tokenize s)
      (let (val (c-parse-add))
        (if (and (not *c-err*) (= (c-peek-type) "eof"))
            (begin
              (setq *c-ans* (float val))
              (float val))
            (begin
              (if (not *c-err*) (c-fail "syntax"))
              nil)))
      nil))

(define (c-parse-number-literal s)
  (let (val nil ok nil)
    (if (c-tokenize s)
        (begin
          (cond
            ((and (= (length *c-tokens*) 2)
                  (= (c-token-type 0) "num"))
             (setq val (c-token-val 0))
             (setq ok true))
            ((and (= (length *c-tokens*) 3)
                  (= (c-token-type 0) "op")
                  (or (= (c-token-val 0) "+") (= (c-token-val 0) "-"))
                  (= (c-token-type 1) "num"))
             (setq val (c-token-val 1))
             (if (= (c-token-val 0) "-") (setq val (sub 0.0 val)))
             (setq ok true))
            (true (c-fail "syntax")))
          (if ok (setq val (c-checked val))))
      nil)
    (if *c-err* nil val)))

(define (c-format-result x)
  (if (= x 0.0)
      "0"
      (format "%.15g" (float x))))

;; Directives and I/O modes

(define (c-run-directive s)
  (let (chars (explode s) n 0 i 0 word "" rest-s "" num nil)
    (setq n (length chars))
    (while (and (< i n) (not (c-space? (char (nth i chars)))))
      (setq i (+ i 1)))
    (setq word (slice s 0 i))
    (if (< i n)
        (setq rest-s (c-trim-ascii (slice s i (- n i))))
        (setq rest-s ""))
    (cond
      ((= word "#deg")
       (if (= rest-s "")
           (setq *c-deg* true)
           (println "Error: syntax")))
      ((= word "#rad")
       (if (= rest-s "")
           (setq *c-deg* nil)
           (println "Error: syntax")))
      ((= word "#ans")
       (setq num (c-parse-number-literal rest-s))
       (if *c-err*
           (println (append "Error: " *c-err*))
           (setq *c-ans* num)))
      (true (println "Error: syntax")))))

(define (c-run-stdin)
  (let (line (read-line) trimmed "" done nil res nil)
    (while (and line (not done))
      (setq trimmed (c-trim-ascii line))
      (cond
        ((= trimmed "") (setq done true))
        ((= (slice trimmed 0 1) "#")
         (c-run-directive trimmed))
        (true
         (setq res (c-evaluate trimmed))
         (if *c-err*
             (println (append "Error: " *c-err*))
             (println (c-format-result res)))))
      (if (not done) (setq line (read-line))))))

(define (c-print-error-stderr msg)
  (device 2)
  (println msg)
  (device 1))

(define (c-main)
  (let (cli-items (rest (rest (main-args)))
             have-expr nil expr "" arg "" num nil res nil)
    (setq *c-ans* 0.0)
    (setq *c-deg* nil)
    (setq *c-err* nil)
    (while (and cli-items (not *c-err*))
      (setq arg (first cli-items))
      (setq cli-items (rest cli-items))
      (cond
        ((= arg "--deg")
         (setq *c-deg* true))
        ((= arg "--ans")
         (if (not cli-items)
             (c-fail "syntax")
             (begin
               (setq arg (first cli-items))
               (setq cli-items (rest cli-items))
               (setq num (c-parse-number-literal arg))
               (if (not *c-err*) (setq *c-ans* num)))))
        (true
         (if have-expr
             (c-fail "syntax")
             (begin
               (setq have-expr true)
               (setq expr arg))))))
    (cond
      (*c-err*
       (c-print-error-stderr (append "Error: " *c-err*))
       (exit 1))
      (have-expr
       (setq res (c-evaluate expr))
       (if *c-err*
           (begin
             (c-print-error-stderr (append "Error: " *c-err*))
             (exit 1))
           (begin
             (println (c-format-result res))
             (exit 0))))
      (true
       (c-run-stdin)
       (exit 0)))))

(c-main)