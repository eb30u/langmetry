;; Polycalc calculator implemented in Hy (Lisp on Python 3.14).
;; Hand-written tokenizer and recursive-descent parser; stdlib math only.

(import sys math)

(setv CONSTANTS
      {"pi" math.pi
       "e" math.e
       "tau" math.tau
       "phi" (/ (+ 1.0 (math.sqrt 5.0)) 2.0)})

(setv FUNCTIONS
      #{"sqrt" "cbrt" "abs" "ln" "log" "log2" "exp"
        "sin" "cos" "tan" "asin" "acos" "atan"
        "sinh" "cosh" "tanh" "asinh" "acosh" "atanh"
        "floor" "ceil" "round"})


(defclass CalcError [Exception]
  (defn __init__ [self kind]
    (setv self.kind kind)
    (.__init__ (super) kind)))


(defn fail [kind]
  (raise (CalcError kind)))


(defn finite [x]
  (if (math.isfinite x)
      x
      (do (fail "overflow"))))


;; ---------------------------------------------------------------------------
;; Tokenizer: token is a 2-element list [kind value]
;; ---------------------------------------------------------------------------

(defn is-digit [ch]
  (and (<= "0" ch) (<= ch "9")))


(defn tokenize [src]
  (setv tokens []
        i 0
        n (len src))
  (while (< i n)
    (setv ch (get src i))
    (cond
      (in ch " \t\r\n\f\v")
      (setv i (+ i 1))

      (or (is-digit ch)
          (and (= ch ".") (< (+ i 1) n) (is-digit (get src (+ i 1)))))
      (do
        (setv start i)
        (while (and (< i n) (is-digit (get src i)))
          (setv i (+ i 1)))
        (when (and (< i n) (= (get src i) "."))
          (setv i (+ i 1))
          (while (and (< i n) (is-digit (get src i)))
            (setv i (+ i 1))))
        ;; Exponent only when e/E is followed by optional sign and a digit
        (when (and (< i n) (in (get src i) "eE"))
          (setv j (+ i 1))
          (when (and (< j n) (in (get src j) "+-"))
            (setv j (+ j 1)))
          (when (and (< j n) (is-digit (get src j)))
            (setv i (+ j 1))
            (while (and (< i n) (is-digit (get src i)))
              (setv i (+ i 1)))))
        (.append tokens ["NUMBER" (cut src start i)]))

      (or (.isalpha ch) (= ch "_"))
      (do
        (setv start i)
        (while (and (< i n) (or (.isalnum (get src i)) (= (get src i) "_")))
          (setv i (+ i 1)))
        (.append tokens ["IDENT" (cut src start i)]))

      (in ch "+-*/^")
      (do
        (.append tokens ["OP" ch])
        (setv i (+ i 1)))

      (= ch "(")
      (do
        (.append tokens ["LPAREN" ch])
        (setv i (+ i 1)))

      (= ch ")")
      (do
        (.append tokens ["RPAREN" ch])
        (setv i (+ i 1)))

      (= ch "!")
      (do
        (.append tokens ["BANG" ch])
        (setv i (+ i 1)))

      (= ch "%")
      (do
        (.append tokens ["PERCENT" ch])
        (setv i (+ i 1)))

      True (fail "syntax")))
  (.append tokens ["EOF" ""])
  tokens)


;; ---------------------------------------------------------------------------
;; Math helpers
;; ---------------------------------------------------------------------------

(defn calc-factorial [x]
  (when (not (math.isfinite x))
    (fail "overflow"))
  (when (or (< x 0) (!= x (math.floor x)))
    (fail "domain"))
  (when (> x 170)
    (fail "overflow"))
  (finite (float (math.factorial (int x)))))


(defn calc-power [base exponent]
  (when (and (= base 0.0) (< exponent 0))
    (fail "domain"))
  (when (and (< base 0) (not (.is_integer (float exponent))))
    (fail "domain"))
  (setv result
        (try
          (math.pow base exponent)
          (except [ValueError] (fail "domain"))
          (except [ZeroDivisionError] (fail "division by zero"))
          (except [OverflowError] (fail "overflow"))))
  (when (isinstance result complex)
    (fail "domain"))
  (finite result))


(defn calc-call [name x deg]
  (try
    (cond
      (= name "sqrt")
      (do
        (when (< x 0) (fail "domain"))
        (finite (math.sqrt x)))

      (= name "cbrt")
      (finite (math.cbrt x))

      (= name "abs")
      (finite (abs x))

      (= name "ln")
      (do
        (when (<= x 0) (fail "domain"))
        (finite (math.log x)))

      (= name "log")
      (do
        (when (<= x 0) (fail "domain"))
        (finite (math.log10 x)))

      (= name "log2")
      (do
        (when (<= x 0) (fail "domain"))
        (finite (math.log2 x)))

      (= name "exp")
      (finite (math.exp x))

      (in name #{"sin" "cos" "tan"})
      (finite ((getattr math name) (if deg (math.radians x) x)))

      (in name #{"asin" "acos" "atan"})
      (do
        (when (and (in name #{"asin" "acos"}) (or (< x -1) (> x 1)))
          (fail "domain"))
        (setv result ((getattr math name) x))
        (when deg
          (setv result (math.degrees result)))
        (finite result))

      (= name "sinh") (finite (math.sinh x))
      (= name "cosh") (finite (math.cosh x))
      (= name "tanh") (finite (math.tanh x))
      (= name "asinh") (finite (math.asinh x))

      (= name "acosh")
      (do
        (when (< x 1) (fail "domain"))
        (finite (math.acosh x)))

      (= name "atanh")
      (do
        (when (or (<= x -1) (>= x 1)) (fail "domain"))
        (finite (math.atanh x)))

      (= name "floor") (finite (float (math.floor x)))
      (= name "ceil") (finite (float (math.ceil x)))

      (= name "round")
      (finite (float (if (>= x 0)
                        (math.floor (+ x 0.5))
                        (math.ceil (- x 0.5)))))

      True (fail "syntax"))
    (except [e CalcError] (raise e))
    (except [OverflowError] (fail "overflow"))
    (except [ValueError] (fail "domain"))
    (except [ZeroDivisionError] (fail "division by zero"))))


;; ---------------------------------------------------------------------------
;; Recursive-descent parser
;; Parser state is a dict with keys: tokens, pos, ans, deg
;; ---------------------------------------------------------------------------

(defn peek [st]
  (get (get st "tokens") (get st "pos")))


(defn advance [st]
  (setv tok (peek st))
  (setv (get st "pos") (+ (get st "pos") 1))
  tok)


(defn match-op [tok value]
  (and (= (get tok 0) "OP") (= (get tok 1) value)))


(defn parse-expr [st]
  (setv value (parse-add st))
  (when (!= (get (peek st) 0) "EOF")
    (fail "syntax"))
  (finite value))


(defn parse-add [st]
  (setv value (parse-mul st))
  (while (and (= (get (peek st) 0) "OP")
              (in (get (peek st) 1) "+-"))
    (setv op (get (advance st) 1)
          rhs (parse-mul st))
    (setv value
          (if (= op "+")
              (finite (+ value rhs))
              (finite (- value rhs)))))
  value)


(defn parse-mul [st]
  (setv value (parse-unary st))
  (while True
    (setv tok (peek st)
          kind (get tok 0)
          val (get tok 1))
    (cond
      (and (= kind "OP") (in val "*/"))
      (do
        (advance st)
        (setv rhs (parse-unary st))
        (if (= val "*")
            (setv value (finite (* value rhs)))
            (do
              (when (= rhs 0.0) (fail "division by zero"))
              (setv value (finite (/ value rhs))))))

      (and (= kind "IDENT") (= val "mod"))
      (do
        (advance st)
        (setv rhs (parse-unary st))
        (when (= rhs 0.0) (fail "division by zero"))
        (setv value
              (try
                (finite (math.fmod value rhs))
                (except [ValueError] (fail "domain"))
                (except [OverflowError] (fail "overflow")))))

      (or (= kind "LPAREN")
          (and (= kind "IDENT") (!= val "mod")))
      (do
        (setv rhs (parse-unary st))
        (setv value (finite (* value rhs))))

      True (break)))
  value)


(defn parse-unary [st]
  (setv tok (peek st))
  (if (and (= (get tok 0) "OP") (in (get tok 1) "+-"))
      (do
        (advance st)
        (setv value (parse-unary st))
        (finite (if (= (get tok 1) "-") (- value) value)))
      (parse-power st)))


(defn parse-power [st]
  (setv base (parse-postfix st))
  (if (match-op (peek st) "^")
      (do
        (advance st)
        (setv exponent (parse-unary st))
        (calc-power base exponent))
      base))


(defn parse-postfix [st]
  (setv value (parse-primary st))
  (while True
    (setv kind (get (peek st) 0))
    (cond
      (= kind "BANG")
      (do (advance st) (setv value (calc-factorial value)))

      (= kind "PERCENT")
      (do (advance st) (setv value (finite (/ value 100.0))))

      True (break)))
  value)


(defn expect-rparen [st]
  (when (!= (get (peek st) 0) "RPAREN")
    (fail "syntax"))
  (advance st))


(defn parse-primary [st]
  (setv tok (advance st)
        kind (get tok 0)
        val (get tok 1))
  (cond
    (= kind "NUMBER")
    (setv result
          (try
            (finite (float val))
            (except [ValueError] (fail "syntax"))
            (except [OverflowError] (fail "overflow"))))

    (= kind "LPAREN")
    (do
      (setv result (parse-add st))
      (expect-rparen st))

    (= kind "IDENT")
    (cond
      (= val "ans")
      (setv result (finite (get st "ans")))

      (in val #{"pi" "e" "tau" "phi"})
      (setv result (get CONSTANTS val))

      (in val FUNCTIONS)
      (do
        (when (!= (get (peek st) 0) "LPAREN")
          (fail "syntax"))
        (advance st)
        (setv arg (parse-add st))
        (expect-rparen st)
        (setv result (calc-call val arg (get st "deg"))))

      True (fail "syntax"))

    True (fail "syntax"))
  result)


(defn evaluate [expr ans deg]
  (setv tokens (tokenize expr))
  (when (= (get (get tokens 0) 0) "EOF")
    (fail "syntax"))
  (setv st {"tokens" tokens "pos" 0 "ans" ans "deg" deg})
  (parse-expr st))


;; ---------------------------------------------------------------------------
;; CLI and stdin mode
;; ---------------------------------------------------------------------------

(defn format-number [value]
  (cond
    (= value 0) "0"
    (and (.is_integer (float value)) (< (abs value) 1e16))
    (str (int value))
    True (str (float value))))


(defn run-stdin [deg ans]
  (for [raw sys.stdin]
    (setv line (.strip raw))
    (when (= line "")
      (break))
    (if (.startswith line "#")
        (do
          (setv parts (.split line)
                directive (.lower (get parts 0)))
          (cond
            (= directive "#deg") (setv deg True)
            (= directive "#rad") (setv deg False)
            (and (= directive "#ans") (>= (len parts) 2))
            (try
              (setv ans (float (get parts 1)))
              (except [ValueError] None)))
          None)
        (do
          (try
            (setv result (evaluate line ans deg))
            (.write sys.stdout (+ (format-number result) "\n"))
            (.flush sys.stdout)
            (setv ans result)
            (except [e CalcError]
              (.write sys.stdout (+ "Error: " e.kind "\n"))
              (.flush sys.stdout))))))
  0)


(defn main [argv]
  (setv deg False
        ans 0.0
        positional [])
  (try
    (do
      (setv i 0
            n (len argv))
      (while (< i n)
        (setv arg (get argv i))
        (cond
          (= arg "--deg") (setv deg True)
          (= arg "--rad") (setv deg False)
          (= arg "--ans")
          (do
            (when (>= (+ i 1) n)
              (fail "syntax"))
            (setv i (+ i 1))
            (setv ans
                  (try
                    (float (get argv i))
                    (except [ValueError] (fail "syntax")))))
          (in arg #{"--help" "-h"})
          (do
            (print "Usage: calc.hy [--deg|--rad] [--ans N] <expr>")
            (sys.exit 0))
          True (.append positional arg))
        (setv i (+ i 1))))
  (except [e CalcError]
    (.write sys.stderr (+ "Error: " e.kind "\n"))
    (sys.exit 1)))

  (if (not positional)
      (sys.exit (run-stdin deg ans))
      (try
        (setv result (evaluate (.join " " positional) ans deg))
        (.write sys.stdout (+ (format-number result) "\n"))
        (sys.exit 0)
        (except [e CalcError]
          (.write sys.stderr (+ "Error: " e.kind "\n"))
          (sys.exit 1)))))


(when (= __name__ "__main__")
  (main (cut sys.argv 1 None)))
