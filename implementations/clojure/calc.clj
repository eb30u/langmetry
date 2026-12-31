;;; Polycalc — engineering calculator
;;; Clojure implementation targeting Babashka (bb), standard library only.
;;;
;;; Pipeline: tokenize -> recursive-descent parse/evaluate -> format.
;;; Parser state is an immutable map threaded through pure functions; errors
;;; are thrown as ExceptionInfo carrying {:kind <error-kind>}.

(require '[clojure.string :as str])

;; ---------------------------------------------------------------------------
;; Errors
;; ---------------------------------------------------------------------------

(defn- fail
  "Abort evaluation with a Polycalc error kind."
  [kind]
  (throw (ex-info kind {:kind kind})))

(defn- error-kind [e]
  (or (:kind (ex-data e)) "syntax"))

;; ---------------------------------------------------------------------------
;; Tokenizer
;; ---------------------------------------------------------------------------

(defn- ascii-digit? [c]
  (and (some? c) (<= (int \0) (int c) (int \9))))

(defn- ident-start? [c]
  (or (Character/isLetter c) (= c \_)))

(defn- ident-part? [c]
  (or (Character/isLetterOrDigit c) (= c \_)))

(defn- skip-digits [^String s n i]
  (loop [i i]
    (if (and (< i n) (ascii-digit? (.charAt s i)))
      (recur (inc i))
      i)))

(defn- scan-number
  "Return the end index of a number literal starting at `start`.

  The exponent marker e/E only starts an exponent when followed by an
  optional sign and at least one digit; otherwise the number ends before
  the e (which then tokenizes as the constant e)."
  [^String src n start]
  (let [j (skip-digits src n start)
        ;; Optional fractional part (also accepts a trailing dot, e.g. \"5.\").
        j (if (and (< j n) (= \. (.charAt src j)))
            (skip-digits src n (inc j))
            j)]
    (if (and (< j n) (let [c (.charAt src j)] (or (= c \e) (= c \E))))
      (let [k (inc j)
            k (if (and (< k n)
                       (let [c (.charAt src k)] (or (= c \+) (= c \-))))
                (inc k)
                k)]
        (if (and (< k n) (ascii-digit? (.charAt src k)))
          (skip-digits src n k)
          j))
      j)))

(defn tokenize
  "Turn a source string into a vector of tokens ending with [:eof]."
  [^String src]
  (let [n (.length src)]
    (loop [i 0 tokens []]
      (if (>= i n)
        (conj tokens [:eof])
        (let [ch (.charAt src i)]
          (cond
            (Character/isWhitespace ch)
            (recur (inc i) tokens)

            (or (ascii-digit? ch)
                (and (= ch \.)
                     (< (inc i) n)
                     (ascii-digit? (.charAt src (inc i)))))
            (let [j (scan-number src n i)
                  text (subs src i j)]
              (recur j (conj tokens [:number (Double/parseDouble text)])))

            (ident-start? ch)
            (let [j (loop [k (inc i)]
                      (if (and (< k n) (ident-part? (.charAt src k)))
                        (recur (inc k))
                        k))]
              (recur j (conj tokens [:ident (subs src i j)])))

            (#{\+ \- \* \/ \^} ch)
            (recur (inc i) (conj tokens [:op (str ch)]))

            (= ch \() (recur (inc i) (conj tokens [:lparen]))
            (= ch \)) (recur (inc i) (conj tokens [:rparen]))
            (= ch \!) (recur (inc i) (conj tokens [:bang]))
            (= ch \%) (recur (inc i) (conj tokens [:percent]))
            :else (fail "syntax")))))))

;; ---------------------------------------------------------------------------
;; Constants, math helpers, and numeric operations
;; ---------------------------------------------------------------------------

(def constants
  {"pi" Math/PI
   "e" Math/E
   "tau" (* 2.0 Math/PI)
   "phi" (/ (+ 1.0 (Math/sqrt 5.0)) 2.0)})

(def function-names
  #{"sqrt" "cbrt" "abs" "ln" "log" "log2" "exp"
    "sin" "cos" "tan" "asin" "acos" "atan"
    "sinh" "cosh" "tanh" "asinh" "acosh" "atanh"
    "floor" "ceil" "round"})

(defn- asinh* [x]
  (if (< x 0.0)
    (- (asinh* (- x)))
    (cond
      (zero? x) 0.0
      (> x 1.0e150) (+ (Math/log x) (Math/log 2.0))
      :else
      (let [x2 (* x x)]
        ;; log(x + sqrt(x^2 + 1)) via log1p for accuracy near zero.
        (Math/log1p (+ x (/ x2 (+ 1.0 (Math/sqrt (+ 1.0 x2))))))))))

(defn- acosh* [x]
  (cond
    (< x 1.0) (fail "domain")
    (= x 1.0) 0.0
    (> x 1.0e150) (+ (Math/log x) (Math/log 2.0))
    :else
    ;; 2 * ln(sqrt((x + 1) / 2) + sqrt((x - 1) / 2)) is stable near 1.
    (* 2.0 (Math/log (+ (Math/sqrt (/ (+ x 1.0) 2.0))
                        (Math/sqrt (/ (- x 1.0) 2.0)))))))

(defn- atanh* [x]
  (cond
    (or (<= x -1.0) (>= x 1.0)) (fail "domain")
    (zero? x) 0.0
    :else (* 0.5 (- (Math/log1p x) (Math/log1p (- x))))))

(defn- round-half-away [x]
  (if (>= x 0.0)
    (Math/floor (+ x 0.5))
    (- (Math/floor (+ (- x) 0.5)))))

(defn- call-function [name x deg]
  (case name
    "sqrt" (if (< x 0.0) (fail "domain") (Math/sqrt x))
    "cbrt" (Math/cbrt x)
    "abs" (Math/abs x)
    "ln" (if (<= x 0.0) (fail "domain") (Math/log x))
    "log" (if (<= x 0.0) (fail "domain") (Math/log10 x))
    "log2" (if (<= x 0.0) (fail "domain") (/ (Math/log x) (Math/log 2.0)))
    "exp" (Math/exp x)
    "sin" (Math/sin (if deg (Math/toRadians x) x))
    "cos" (Math/cos (if deg (Math/toRadians x) x))
    "tan" (Math/tan (if deg (Math/toRadians x) x))
    "asin" (if (or (< x -1.0) (> x 1.0))
             (fail "domain")
             (let [r (Math/asin x)] (if deg (Math/toDegrees r) r)))
    "acos" (if (or (< x -1.0) (> x 1.0))
             (fail "domain")
             (let [r (Math/acos x)] (if deg (Math/toDegrees r) r)))
    "atan" (let [r (Math/atan x)] (if deg (Math/toDegrees r) r))
    "sinh" (Math/sinh x)
    "cosh" (Math/cosh x)
    "tanh" (Math/tanh x)
    "asinh" (asinh* x)
    "acosh" (acosh* x)
    "atanh" (atanh* x)
    "floor" (Math/floor x)
    "ceil" (Math/ceil x)
    "round" (round-half-away x)
    (fail "syntax")))

(defn- power [base exponent]
  (cond
    ;; Includes 0^0 = 1 per spec.
    (zero? exponent) 1.0
    (zero? base) (if (< exponent 0.0) (fail "domain") 0.0)
    (< base 0.0)
    (if (not= exponent (Math/floor exponent))
      (fail "domain")
      (let [mag (Math/pow (- base) exponent)
            odd? (not (zero? (rem exponent 2.0)))]
        (if odd? (- mag) mag)))
    :else (Math/pow base exponent)))

(defn- factorial [x]
  (cond
    (or (< x 0.0) (not= x (Math/floor x))) (fail "domain")
    (> x 170.0) (fail "overflow")
    :else
    (loop [i 2.0 acc 1.0]
      (if (> i x)
        acc
        (recur (inc i) (* acc i))))))

;; ---------------------------------------------------------------------------
;; Recursive-descent parser / evaluator
;; ---------------------------------------------------------------------------
;;
;; Precedence (lowest to highest):
;;   add/sub  <  mul/div/mod/implicit  <  unary  <  power (right assoc)
;;            <  postfix (! %)  <  primary

(declare parse-add parse-unary)

(defn- peek-token [state]
  (nth (:tokens state) (:pos state)))

(defn- bump [state]
  (update state :pos inc))

(defn- parse-primary [state]
  (let [[kind value] (peek-token state)]
    (case kind
      :number [value (bump state)]

      :lparen
      (let [[v s] (parse-add (bump state))]
        (if (= :rparen (first (peek-token s)))
          [v (bump s)]
          (fail "syntax")))

      :ident
      (cond
        (= value "ans") [(:ans state) (bump state)]
        (contains? constants value) [(constants value) (bump state)]
        (contains? function-names value)
        (let [s (bump state)]
          (if (= :lparen (first (peek-token s)))
            (let [[arg s'] (parse-add (bump s))]
              (if (= :rparen (first (peek-token s')))
                [(call-function value arg (:deg state)) (bump s')]
                (fail "syntax")))
            (fail "syntax")))
        :else (fail "syntax"))

      (fail "syntax"))))

(defn- parse-postfix [state]
  (let [[v s] (parse-primary state)]
    (loop [v v s s]
      (let [[kind] (peek-token s)]
        (cond
          (= kind :bang) (recur (factorial v) (bump s))
          (= kind :percent) (recur (/ v 100.0) (bump s))
          :else [v s])))))

(defn- parse-power [state]
  (let [[base s] (parse-postfix state)
        [kind op] (peek-token s)]
    (if (and (= kind :op) (= op "^"))
      (let [[exponent s'] (parse-unary (bump s))]
        [(power base exponent) s'])
      [base s])))

(defn- parse-unary [state]
  (let [[kind op] (peek-token state)]
    (cond
      (and (= kind :op) (= op "+")) (parse-unary (bump state))
      (and (= kind :op) (= op "-")) (let [[v s] (parse-unary (bump state))]
                                      [(- v) s])
      :else (parse-power state))))

(defn- parse-mul [state]
  (let [[v s] (parse-unary state)]
    (loop [v v s s]
      (let [[kind op] (peek-token s)]
        (cond
          (and (= kind :op) (= op "*"))
          (let [[rhs s'] (parse-unary (bump s))]
            (recur (* v rhs) s'))

          (and (= kind :op) (= op "/"))
          (let [[rhs s'] (parse-unary (bump s))]
            (when (zero? rhs) (fail "division by zero"))
            (recur (/ v rhs) s'))

          (and (= kind :ident) (= op "mod"))
          (let [[rhs s'] (parse-unary (bump s))]
            (when (zero? rhs) (fail "division by zero"))
            ;; rem on doubles has fmod semantics (sign of the dividend).
            (recur (rem v rhs) s'))

          ;; Implicit multiplication: number/constant/close-paren followed by
          ;; a constant, function call, or opening parenthesis.
          (or (= kind :lparen)
              (and (= kind :ident) (not= op "mod")))
          (let [[rhs s'] (parse-unary s)]
            (recur (* v rhs) s'))

          :else [v s])))))

(defn- parse-add [state]
  (let [[v s] (parse-mul state)]
    (loop [v v s s]
      (let [[kind op] (peek-token s)]
        (cond
          (and (= kind :op) (= op "+"))
          (let [[rhs s'] (parse-mul (bump s))]
            (recur (+ v rhs) s'))

          (and (= kind :op) (= op "-"))
          (let [[rhs s'] (parse-mul (bump s))]
            (recur (- v rhs) s'))

          :else [v s])))))

(defn parse-expression [tokens ans deg]
  (let [state {:tokens tokens
               :pos 0
               :ans (double ans)
               :deg (boolean deg)}]
    (when (= :eof (first (peek-token state)))
      (fail "syntax"))
    (let [[value state'] (parse-add state)]
      (if (= :eof (first (peek-token state')))
        value
        (fail "syntax")))))

(defn evaluate
  "Evaluate `expr` with the given angle mode and previous answer.
  Returns a finite double, or throws ExceptionInfo with an error kind."
  [expr ans deg]
  (let [result (parse-expression (tokenize expr) ans deg)]
    (cond
      (not (Double/isFinite result)) (fail "overflow")
      (zero? result) 0.0            ; normalize negative zero
      :else result)))

(defn- safe-evaluate [expr ans deg]
  (try
    [:ok (evaluate expr ans deg)]
    (catch clojure.lang.ExceptionInfo e
      [:error (error-kind e)])
    (catch Exception _
      [:error "syntax"])))

;; ---------------------------------------------------------------------------
;; CLI
;; ---------------------------------------------------------------------------

(defn- parse-cli [args]
  (loop [remaining args
         deg false
         ans 0.0
         expr nil]
    (if (empty? remaining)
      {:deg deg :ans ans :expr expr}
      (let [arg (first remaining)
            more (rest remaining)]
        (cond
          (= arg "--deg") (recur more true ans expr)
          (= arg "--rad") (recur more false ans expr)

          (= arg "--ans")
          (if (empty? more)
            (fail "syntax")
            (let [v (try
                      (Double/parseDouble (first more))
                      (catch NumberFormatException _ (fail "syntax")))]
              (when-not (Double/isFinite v) (fail "overflow"))
              (recur (rest more) deg v expr)))

          (some? expr) (fail "syntax")
          :else (recur more deg ans arg))))))

(defn- run-stdin [deg ans]
  (loop [deg deg ans ans]
    (let [line (read-line)]
      (if (or (nil? line) (str/blank? line))
        (do (flush) (System/exit 0))
        (let [text (str/trim line)]
          (if (str/starts-with? text "#")
            (cond
              (= text "#deg") (recur true ans)
              (= text "#rad") (recur false ans)
              (str/starts-with? text "#ans")
              (let [v (try
                        (Double/parseDouble (str/trim (subs text 4)))
                        (catch Exception _ nil))]
                (recur deg (if (and (some? v) (Double/isFinite v))
                             (double v)
                             ans)))
              :else (recur deg ans))
            (let [[status value] (safe-evaluate text ans deg)]
              (if (= status :ok)
                (do (println (str value))
                    (flush)
                    (recur deg value))
                (do (println (str "Error: " value))
                    (flush)
                    (recur deg ans))))))))))

(defn main [args]
  (if (some #{"--help" "-h"} args)
    (do (println "Usage: bb calc.clj [--deg|--rad] [--ans N] [expression]")
        (flush)
        (System/exit 0))
    (try
      (let [{:keys [deg ans expr]} (parse-cli args)]
        (if (nil? expr)
          (run-stdin deg ans)
          (let [[status value] (safe-evaluate expr ans deg)]
            (if (= status :ok)
              (do (println (str value))
                  (flush)
                  (System/exit 0))
              (do (binding [*out* *err*]
                    (println (str "Error: " value))
                    (flush))
                  (System/exit 1))))))
      (catch clojure.lang.ExceptionInfo e
        (binding [*out* *err*]
          (println (str "Error: " (error-kind e)))
          (flush))
        (System/exit 1)))))

(main *command-line-args*)
