# Polycalc engineering calculator — stdlib-only Janet implementation.
#
# Tokenizer, recursive-descent parser, and evaluator for the Polycalc v1
# expression language. Single-shot mode evaluates one expression from argv;
# stdin mode reads one expression per line until EOF or a blank line.

(def constants
  {"pi" math/pi
   "e" math/e
   "tau" (* 2.0 math/pi)
   "phi" (/ (+ 1.0 (math/sqrt 5.0)) 2.0)})

(def functions
  {"sqrt" true
   "cbrt" true
   "abs" true
   "ln" true
   "log" true
   "log2" true
   "exp" true
   "sin" true
   "cos" true
   "tan" true
   "asin" true
   "acos" true
   "atan" true
   "sinh" true
   "cosh" true
   "tanh" true
   "asinh" true
   "acosh" true
   "atanh" true
   "floor" true
   "ceil" true
   "round" true})

# ---------------------------------------------------------------------------
# Errors and numeric checks
# ---------------------------------------------------------------------------

(defn fail [kind]
  (error {:calc-error true :kind kind}))

(defn calc-error? [e]
  (and (struct? e) (get e :calc-error)))

(defn finite [x]
  (if (or (not= x x) (= x math/inf) (= x math/-inf))
    (fail "overflow")
    x))

(defn checked-add [a b]
  (finite (+ a b)))

(defn checked-sub [a b]
  (finite (- a b)))

(defn checked-mul [a b]
  (finite (* a b)))

(defn checked-div [a b]
  (if (= b 0)
    (fail "division by zero")
    (finite (/ a b))))

(defn checked-mod [a b]
  (if (= b 0)
    (fail "division by zero")
    # fmod semantics: truncate quotient toward zero, keep dividend sign.
    (finite (- a (* b (math/trunc (/ a b)))))))

(defn checked-pow [base exponent]
  (cond
    (and (= base 0) (< exponent 0)) (fail "domain")
    (and (< base 0) (not= exponent (math/floor exponent))) (fail "domain")
    (finite (math/pow base exponent))))

(defn checked-factorial [x]
  (when (or (< x 0) (not= x (math/floor x)))
    (fail "domain"))
  (when (> x 170)
    (fail "overflow"))
  (var result 1.0)
  (var i 2)
  (let [n (math/floor x)]
    (while (<= i n)
      (set result (* result i))
      (++ i)))
  (finite result))

(defn deg->rad [x]
  (* x (/ math/pi 180.0)))

(defn rad->deg [x]
  (* x (/ 180.0 math/pi)))

(defn apply-function [name x deg]
  (cond
    (= name "sqrt")
      (do
        (when (< x 0) (fail "domain"))
        (finite (math/sqrt x)))
    (= name "cbrt") (finite (math/cbrt x))
    (= name "abs") (finite (math/abs x))
    (= name "ln")
      (do
        (when (<= x 0) (fail "domain"))
        (finite (math/log x)))
    (= name "log")
      (do
        (when (<= x 0) (fail "domain"))
        (finite (math/log10 x)))
    (= name "log2")
      (do
        (when (<= x 0) (fail "domain"))
        (finite (math/log2 x)))
    (= name "exp") (finite (math/exp x))
    (= name "sin") (finite (math/sin (if deg (deg->rad x) x)))
    (= name "cos") (finite (math/cos (if deg (deg->rad x) x)))
    (= name "tan") (finite (math/tan (if deg (deg->rad x) x)))
    (= name "asin")
      (do
        (when (or (< x -1) (> x 1)) (fail "domain"))
        (let [r (math/asin x)]
          (finite (if deg (rad->deg r) r))))
    (= name "acos")
      (do
        (when (or (< x -1) (> x 1)) (fail "domain"))
        (let [r (math/acos x)]
          (finite (if deg (rad->deg r) r))))
    (= name "atan")
      (let [r (math/atan x)]
        (finite (if deg (rad->deg r) r)))
    (= name "sinh") (finite (math/sinh x))
    (= name "cosh") (finite (math/cosh x))
    (= name "tanh") (finite (math/tanh x))
    (= name "asinh") (finite (math/asinh x))
    (= name "acosh")
      (do
        (when (< x 1) (fail "domain"))
        (finite (math/acosh x)))
    (= name "atanh")
      (do
        (when (or (<= x -1) (>= x 1)) (fail "domain"))
        (finite (math/atanh x)))
    (= name "floor") (finite (math/floor x))
    (= name "ceil") (finite (math/ceil x))
    (= name "round") (finite (math/round x))
    (fail "syntax")))

# ---------------------------------------------------------------------------
# Tokenizer
# ---------------------------------------------------------------------------

(defn digit-byte? [c]
  (and (>= c 48) (<= c 57)))

(defn alpha-byte? [c]
  (or (and (>= c 65) (<= c 90))
      (and (>= c 97) (<= c 122))
      (= c 95)))

(defn space-byte? [c]
  (or (= c 32) (= c 9) (= c 10) (= c 13) (= c 12) (= c 11)))

(defn tokenize [src]
  (let [n (length src)
        out @[]]
    (var i 0)
    (while (< i n)
      (let [c (get src i)]
        (cond
          (space-byte? c) (++ i)

          (or (digit-byte? c)
              (and (= c 46)
                   (< (+ i 1) n)
                   (digit-byte? (get src (+ i 1)))))
            (let [start i]
              (while (and (< i n) (digit-byte? (get src i)))
                (++ i))
              (when (and (< i n) (= (get src i) 46))
                (++ i)
                (while (and (< i n) (digit-byte? (get src i)))
                  (++ i)))
              # An exponent starts only when e/E is followed by an optional
              # sign and at least one digit; otherwise `e` is the constant.
              (when (and (< i n)
                         (or (= (get src i) 101) (= (get src i) 69)))
                (let [j (if (and (< (+ i 1) n)
                                 (or (= (get src (+ i 1)) 43)
                                     (= (get src (+ i 1)) 45)))
                          (+ i 2)
                          (+ i 1))]
                  (when (and (< j n) (digit-byte? (get src j)))
                    (set i j)
                    (while (and (< i n) (digit-byte? (get src i)))
                      (++ i)))))
              (let [num (scan-number (string/slice src start i))]
                (if (nil? num)
                  (fail "syntax")
                  (array/push out [:num (finite (+ 0.0 num))]))))

          (alpha-byte? c)
            (let [start i]
              (while (and (< i n)
                          (let [d (get src i)]
                            (or (alpha-byte? d) (digit-byte? d))))
                (++ i))
              (array/push out [:ident (string/slice src start i)]))

          (case c
            43 (do (array/push out [:op "+"]) (++ i))
            45 (do (array/push out [:op "-"]) (++ i))
            42 (do (array/push out [:op "*"]) (++ i))
            47 (do (array/push out [:op "/"]) (++ i))
            94 (do (array/push out [:op "^"]) (++ i))
            40 (do (array/push out [:lparen "("]) (++ i))
            41 (do (array/push out [:rparen ")"]) (++ i))
            33 (do (array/push out [:bang "!"]) (++ i))
            37 (do (array/push out [:percent "%"]) (++ i))
            (fail "syntax")))))
    (array/push out [:eof nil])
    out))

# ---------------------------------------------------------------------------
# Recursive-descent parser
# ---------------------------------------------------------------------------

(defn peek [st]
  (get (get st :tokens) (get st :pos) [:eof nil]))

(defn advance [st]
  (let [tok (peek st)]
    (put st :pos (inc (get st :pos)))
    tok))

# Forward declarations for mutually recursive parser levels.
(var parse-unary nil)
(var parse-add nil)

(defn parse-primary [st]
  (let [[kind value] (peek st)]
    (cond
      (= kind :num)
        (do
          (advance st)
          value)

      (= kind :lparen)
        (do
          (advance st)
          (let [v (parse-add st)]
            (if (= (first (peek st)) :rparen)
              (do (advance st) v)
              (fail "syntax"))))

      (= kind :ident)
        (cond
          (= value "ans")
            (do
              (advance st)
              (finite (get st :ans)))

          (get constants value)
            (do
              (advance st)
              (get constants value))

          (get functions value)
            (do
              (advance st)
              (if (not= (first (peek st)) :lparen)
                (fail "syntax")
                (do
                  (advance st)
                  (let [arg (parse-add st)]
                    (if (not= (first (peek st)) :rparen)
                      (fail "syntax")
                      (do
                        (advance st)
                        (apply-function value arg (get st :deg))))))))

          (fail "syntax"))

      (fail "syntax"))))

(defn parse-postfix [st]
  (var value (parse-primary st))
  (while true
    (let [[kind _] (peek st)]
      (cond
        (= kind :bang)
          (do
            (advance st)
            (set value (checked-factorial value)))
        (= kind :percent)
          (do
            (advance st)
            (set value (checked-div value 100.0)))
        (break))))
  value)

(defn parse-power [st]
  (let [base (parse-postfix st)
        [kind value] (peek st)]
    (if (and (= kind :op) (= value "^"))
      (do
        (advance st)
        (let [exponent (parse-unary st)]
          (checked-pow base exponent)))
      base)))

(set parse-unary
  (fn parse-unary [st]
    (let [[kind value] (peek st)]
      (if (and (= kind :op) (or (= value "+") (= value "-")))
        (do
          (advance st)
          (let [v (parse-unary st)]
            (if (= value "-")
              (finite (- v))
              v)))
        (parse-power st)))))

(defn parse-mul [st]
  (var value (parse-unary st))
  (while true
    (let [[kind text] (peek st)]
      (cond
        (and (= kind :op) (or (= text "*") (= text "/")))
          (do
            (advance st)
            (let [rhs (parse-unary st)]
              (set value (if (= text "*")
                           (checked-mul value rhs)
                           (checked-div value rhs)))))

        (and (= kind :ident) (= text "mod"))
          (do
            (advance st)
            (let [rhs (parse-unary st)]
              (set value (checked-mod value rhs))))

        # Implicit multiplication: number/constant/closing paren followed by
        # a constant, function, or opening paren. Two numbers side by side
        # are left unconsumed and become a syntax error at the top level.
        (or (= kind :lparen)
            (and (= kind :ident) (not= text "mod")))
          (let [rhs (parse-unary st)]
            (set value (checked-mul value rhs)))

        (break))))
  value)

(set parse-add
  (fn parse-add [st]
    (var value (parse-mul st))
    (while true
      (let [[kind text] (peek st)]
        (cond
          (and (= kind :op) (or (= text "+") (= text "-")))
            (do
              (advance st)
              (let [rhs (parse-mul st)]
                (set value (if (= text "+")
                             (checked-add value rhs)
                             (checked-sub value rhs)))))
          (break))))
    value))

(defn evaluate [expr ans deg]
  (let [tokens (tokenize expr)
        st @{:tokens tokens :pos 0 :ans ans :deg deg}
        value (parse-add st)]
    (if (= (first (peek st)) :eof)
      (finite value)
      (fail "syntax"))))

# ---------------------------------------------------------------------------
# Formatting and CLI
# ---------------------------------------------------------------------------

(defn format-number [x]
  (if (= x 0)
    "0"
    (string/format "%.17g" x)))

(defn split-words [s]
  (let [s1 (string/replace-all "\t" " " s)
        s2 (string/replace-all "\r" " " s1)
        s3 (string/replace-all "\n" " " s2)]
    (filter |(not= $ "") (string/split " " s3))))

(defn catch-kind [e]
  (if (calc-error? e)
    [:err (get e :kind)]
    (error e)))

(defn run-single [expr ans deg]
  (let [result (try
                 [:ok (evaluate expr ans deg)]
                 ([e] (catch-kind e)))]
    (if (= (get result 0) :ok)
      (do
        (print (format-number (get result 1)))
        (flush)
        0)
      (do
        (file/write stderr (string "Error: " (get result 1) "\n"))
        (flush)
        1))))

(defn run-stdin [initial-deg initial-ans]
  (var deg initial-deg)
  (var ans initial-ans)
  (while true
    (let [line-buf (file/read stdin :line)]
      (if (nil? line-buf)
        (break)
        (let [line (string/trim (string line-buf))]
          (cond
            (= line "") (break)

            (string/has-prefix? "#" line)
              (let [words (split-words line)
                    directive (string/ascii-lower (get words 0 ""))]
                (cond
                  (= directive "#deg") (set deg true)
                  (= directive "#rad") (set deg false)
                  (= directive "#ans")
                    (when (> (length words) 1)
                      (let [v (scan-number (get words 1))]
                        (when v
                          (set ans (+ 0.0 v)))))))

            (let [result (try
                           [:ok (evaluate line ans deg)]
                           ([e] (catch-kind e)))]
              (if (= (get result 0) :ok)
                (let [v (get result 1)]
                  (print (format-number v))
                  (set ans v))
                (print (string "Error: " (get result 1))))
              (flush)))))))
  (flush)
  0)

(defn run-main [argv]
  (var deg false)
  (var ans 0.0)
  (let [positional @[]]
    (var i 0)
    (while (< i (length argv))
      (let [arg (get argv i)]
        (cond
          (= arg "--deg") (set deg true)
          (= arg "--rad") (set deg false)
          (= arg "--ans")
            (do
              (++ i)
              (when (>= i (length argv))
                (fail "syntax"))
              (let [v (scan-number (get argv i))]
                (when (nil? v)
                  (fail "syntax"))
                (set ans (+ 0.0 v))))
          (or (= arg "--help") (= arg "-h"))
            (do
              (print "Usage: calc.janet [--deg|--rad] [--ans N] <expr>")
              (flush)
              (os/exit 0))
          (array/push positional arg)))
      (++ i))
    (if (empty? positional)
      (run-stdin deg ans)
      (run-single (string/join positional " ") ans deg))))

(let [status (try
               (run-main (array/slice (dyn :args) 1))
               ([e] (catch-kind e)))]
  (if (= (get status 0) :err)
    (do
      (file/write stderr (string "Error: " (get status 1) "\n"))
      (flush)
      (os/exit 1))
    (when (not= status 0)
      (flush)
      (os/exit status))))
