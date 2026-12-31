;; Polycalc expression evaluator for Fennel (Lua 5.4 standard library only).
;;
;; Compile with the vendored Fennel compiler (fennel.lua) to calc.lua, then run:
;;   lua calc.lua [--deg|--rad] [--ans <number>] <expression>
;;   lua calc.lua [--deg|--rad] [--ans <number>]        (stdin mode)
;;
;; The implementation is an independent hand-written tokenizer, recursive
;; descent parser, and tree-walking evaluator. Data flows through pure
;; functions; only the CLI state and stdin loop are mutable.

(local DEG_TO_RAD (/ math.pi 180))
(local RAD_TO_DEG (/ 180 math.pi))
(local LN2 (math.log 2))

(local USAGE "Usage: lua calc.lua [--deg|--rad] [--ans <number>] [expression]")

(local constants
  {:pi math.pi
   :e (math.exp 1)
   :tau (* 2 math.pi)
   :phi (/ (+ 1 (math.sqrt 5)) 2)})

(local constant-names
  {:pi true
   :e true
   :tau true
   :phi true
   :ans true})

(local function-names
  {:sqrt true
   :cbrt true
   :abs true
   :ln true
   :log true
   :log2 true
   :exp true
   :sin true
   :cos true
   :tan true
   :asin true
   :acos true
   :atan true
   :sinh true
   :cosh true
   :tanh true
   :asinh true
   :acosh true
   :atanh true
   :floor true
   :ceil true
   :round true})

;; ---------------------------------------------------------------------------
;; Errors and numeric helpers
;; ---------------------------------------------------------------------------

(fn raise-error [kind]
  (error {:kind kind} 0))

(fn syntax-error []
  (raise-error :syntax))

(fn is-finite [value]
  (and (= value value)
       (not= value math.huge)
       (not= value (- math.huge))))

(fn check-finite [value]
  (if (not (is-finite value))
      (raise-error :overflow)
      (= value 0)
      0.0
      (+ value 0.0)))

(fn error-kind [err]
  (if (and (= (type err) :table) (= (type err.kind) :string))
      err.kind
      :syntax))

;; ---------------------------------------------------------------------------
;; Tokenizer
;; ---------------------------------------------------------------------------

(fn is-digit [byte]
  (and byte (>= byte 48) (<= byte 57)))

(fn is-alpha [byte]
  (and byte
       (or (and (>= byte 65) (<= byte 90))
           (and (>= byte 97) (<= byte 122))
           (= byte 95))))

(fn is-alphanumeric [byte]
  (or (is-digit byte) (is-alpha byte)))

(fn is-whitespace [byte]
  (or (= byte 32) (= byte 9) (= byte 10)
      (= byte 13) (= byte 11) (= byte 12)))

(fn scan-digits [source i len]
  (if (and (<= i len) (is-digit (string.byte source i)))
      (scan-digits source (+ i 1) len)
      i))

(fn scan-identifier [source i len]
  (if (and (<= i len) (is-alphanumeric (string.byte source i)))
      (scan-identifier source (+ i 1) len)
      i))

(fn tokenize [source]
  (let [tokens []
        len (length source)
        add (fn [tok] (table.insert tokens tok))]
    (fn loop [i]
      (when (<= i len)
        (let [byte (string.byte source i)]
          (if (is-whitespace byte)
              (loop (+ i 1))

              (or (is-digit byte) (= byte 46))
              (let [start i
                    i1 (scan-digits source i len)
                    has-int (> i1 i)
                    dot? (and (<= i1 len) (= (string.byte source i1) 46))
                    i2 (if dot? (scan-digits source (+ i1 1) len) i1)
                    has-frac (and dot? (> i2 (+ i1 1)))
                    has-digits (or has-int has-frac)]
                (when (not has-digits) (syntax-error))
                ;; An exponent starts only when e/E is followed by an optional
                ;; sign and at least one digit. Otherwise the number ends before
                ;; e/E, which is then read as the constant e.
                (let [marker (and (<= i2 len) (string.byte source i2))
                      i3 (if (or (= marker 101) (= marker 69))
                             (let [j0 (+ i2 1)
                                   sign-byte (and (<= j0 len) (string.byte source j0))
                                   j1 (if (or (= sign-byte 43) (= sign-byte 45))
                                          (+ j0 1)
                                          j0)]
                               (if (and (<= j1 len) (is-digit (string.byte source j1)))
                                   (scan-digits source j1 len)
                                   i2))
                             i2)
                      raw (string.sub source start (- i3 1))
                      text1 (if (= (string.sub raw 1 1) ".")
                                (.. "0" raw)
                                raw)
                      text2 (string.gsub text1 "%.([eE])" ".0%1")
                      text3 (if (= (string.sub text2 -1) ".")
                                (.. text2 "0")
                                text2)
                      value (tonumber text3)]
                  (when (not value) (syntax-error))
                  (when (not (is-finite value)) (raise-error :overflow))
                  (add {:kind :number :value (+ value 0.0)})
                  (loop i3)))

              (is-alpha byte)
              (let [start i
                    j (scan-identifier source i len)
                    name (string.sub source start (- j 1))]
                (if (= name "mod")
                    (add {:kind :op :value "mod"})
                    (. function-names name)
                    (add {:kind :ident :value name :category :function})
                    (. constant-names name)
                    (add {:kind :ident :value name :category :constant})
                    (syntax-error))
                (loop j))

              (or (= byte 43) (= byte 45) (= byte 42) (= byte 47) (= byte 94))
              (do
                (add {:kind :op :value (string.char byte)})
                (loop (+ i 1)))

              (= byte 40)
              (do (add {:kind :lparen}) (loop (+ i 1)))

              (= byte 41)
              (do (add {:kind :rparen}) (loop (+ i 1)))

              (= byte 33)
              (do (add {:kind :bang}) (loop (+ i 1)))

              (= byte 37)
              (do (add {:kind :percent}) (loop (+ i 1)))

              (syntax-error)))))
    (loop 1)
    (add {:kind :eof})
    tokens))

;; ---------------------------------------------------------------------------
;; Parser (recursive descent; each function returns node and next position)
;; ---------------------------------------------------------------------------

(var parse-add nil)
(var parse-mul nil)
(var parse-unary nil)
(var parse-power nil)
(var parse-postfix nil)
(var parse-primary nil)

(set parse-primary
  (fn [tokens pos]
    (let [tok (. tokens pos)]
      (if (= tok.kind :number)
          (values {:kind :number :value tok.value} (+ pos 1))

          (= tok.kind :ident)
          (if (= tok.category :function)
              (let [lparen (. tokens (+ pos 1))]
                (when (not= lparen.kind :lparen) (syntax-error))
                (let [(arg pos2) (parse-add tokens (+ pos 2))
                      rparen (. tokens pos2)]
                  (when (not= rparen.kind :rparen) (syntax-error))
                  (values {:kind :call :name tok.value :arg arg} (+ pos2 1))))
              (values {:kind :constant :name tok.value} (+ pos 1)))

          (= tok.kind :lparen)
          (let [(expr pos2) (parse-add tokens (+ pos 1))
                rparen (. tokens pos2)]
            (when (not= rparen.kind :rparen) (syntax-error))
            (values expr (+ pos2 1)))

          (syntax-error)))))

(set parse-postfix
  (fn [tokens pos]
    (let [(node pos2) (parse-primary tokens pos)]
      (fn loop [node pos]
        (let [tok (. tokens pos)]
          (if (= tok.kind :bang)
              (loop {:kind :postfix :op "!" :operand node} (+ pos 1))
              (= tok.kind :percent)
              (loop {:kind :postfix :op "%" :operand node} (+ pos 1))
              (values node pos))))
      (loop node pos2))))

(set parse-power
  (fn [tokens pos]
    (let [(base pos2) (parse-postfix tokens pos)
          tok (. tokens pos2)]
      (if (and (= tok.kind :op) (= tok.value "^"))
          (let [(exponent pos3) (parse-unary tokens (+ pos2 1))]
            (values {:kind :binary :op "^" :left base :right exponent} pos3))
          (values base pos2)))))

(set parse-unary
  (fn [tokens pos]
    (let [tok (. tokens pos)]
      (if (and (= tok.kind :op)
               (or (= tok.value "+") (= tok.value "-")))
          (let [(operand pos2) (parse-unary tokens (+ pos 1))]
            (values {:kind :unary :op tok.value :operand operand} pos2))
          (parse-power tokens pos)))))

(set parse-mul
  (fn [tokens pos]
    (let [(left pos2) (parse-unary tokens pos)]
      (fn loop [left pos]
        (let [tok (. tokens pos)]
          (if (and (= tok.kind :op)
                   (or (= tok.value "*") (= tok.value "/") (= tok.value "mod")))
              (let [(right pos2) (parse-unary tokens (+ pos 1))]
                (loop {:kind :binary :op tok.value :left left :right right} pos2))

              ;; Implicit multiplication: a number/constant/closing paren
              ;; followed by a constant, function, or opening parenthesis.
              (or (= tok.kind :lparen) (= tok.kind :ident))
              (let [(right pos2) (parse-unary tokens pos)]
                (loop {:kind :binary :op "*" :left left :right right} pos2))

              (values left pos))))
      (loop left pos2))))

(set parse-add
  (fn [tokens pos]
    (let [(left pos2) (parse-mul tokens pos)]
      (fn loop [left pos]
        (let [tok (. tokens pos)]
          (if (and (= tok.kind :op)
                   (or (= tok.value "+") (= tok.value "-")))
              (let [(right pos2) (parse-mul tokens (+ pos 1))]
                (loop {:kind :binary :op tok.value :left left :right right} pos2))
              (values left pos))))
      (loop left pos2))))

(fn parse [tokens]
  (let [(node pos) (parse-add tokens 1)
        tok (. tokens pos)]
    (when (not= tok.kind :eof) (syntax-error))
    node))

;; ---------------------------------------------------------------------------
;; Functions and operators
;; ---------------------------------------------------------------------------

(fn cbrt [value]
  (if (= value 0)
      0.0
      (let [negative? (< value 0)
            magnitude (math.abs value)
            root0 (^ magnitude (/ 1 3))
            cube (* (* root0 root0) root0)
            root (- root0 (/ (- cube magnitude) (* 3 (* root0 root0))))]
        (if negative? (- root) root))))

(fn sinh [value]
  (if (= value 0)
      0.0
      (< (math.abs value) 1e-5)
      (+ value (/ (* (* value value) value) 6))
      (/ (- (math.exp value) (math.exp (- value))) 2)))

(fn cosh [value]
  (if (= value 0)
      1.0
      (< (math.abs value) 1e-5)
      (+ 1 (/ (* value value) 2))
      (/ (+ (math.exp value) (math.exp (- value))) 2)))

(fn tanh [value]
  (if (= value 0)
      0.0
      (> (math.abs value) 20)
      (if (> value 0) 1.0 -1.0)
      (< (math.abs value) 1e-5)
      (- value (/ (* (* value value) value) 3))
      (let [e2x (math.exp (* 2 value))]
        (/ (- e2x 1) (+ e2x 1)))))

(fn asinh [value]
  (if (= value 0)
      0.0
      (< (math.abs value) 1e-5)
      (- value (/ (* (* value value) value) 6))
      (> (math.abs value) 1e150)
      (let [sign (if (< value 0) -1 1)]
        (* sign (+ (math.log (math.abs value)) LN2)))
      (let [sign (if (< value 0) -1 1)
            magnitude (math.abs value)]
        (* sign (math.log (+ magnitude (math.sqrt (+ (* magnitude magnitude) 1))))))))

(fn acosh [value]
  (if (< value 1)
      (raise-error :domain)
      (= value 1)
      0.0
      (> value 1e150)
      (+ (math.log value) LN2)
      (let [raw (- (* value value) 1)
            radicand (if (< raw 0) 0 raw)]
        (math.log (+ value (math.sqrt radicand))))))

(fn atanh [value]
  (if (or (<= value -1) (>= value 1))
      (raise-error :domain)
      (= value 0)
      0.0
      (< (math.abs value) 1e-5)
      (+ value (/ (* (* value value) value) 3))
      (* 0.5 (math.log (/ (+ 1 value) (- 1 value))))))

(fn factorial [value]
  (when (or (< value 0) (not= value (math.floor value)))
    (raise-error :domain))
  (when (> value 170)
    (raise-error :overflow))
  (let [limit (math.tointeger value)]
    (var result 1.0)
    (for [i 2 limit]
      (set result (* result i)))
    (check-finite result)))

(fn apply-binary [operator left right]
  (if (= operator "+")
      (check-finite (+ left right))
      (= operator "-")
      (check-finite (- left right))
      (= operator "*")
      (check-finite (* left right))

      (= operator "/")
      (do
        (when (= right 0) (raise-error "division by zero"))
        (check-finite (/ left right)))

      (= operator "mod")
      (do
        (when (= right 0) (raise-error "division by zero"))
        (check-finite (math.fmod left right)))

      (= operator "^")
      (if (and (= left 0) (= right 0))
          1.0
          (and (= left 0) (< right 0))
          (raise-error :domain)
          (and (< left 0) (not= right (math.floor right)))
          (raise-error :domain)
          (check-finite (^ left right)))

      (syntax-error)))

(fn apply-unary [operator value]
  (if (= operator "-")
      (check-finite (- value))
      (check-finite value)))

(fn to-radians [value state]
  (if (= state.angle "deg") (* value DEG_TO_RAD) value))

(fn from-radians [value state]
  (if (= state.angle "deg") (* value RAD_TO_DEG) value))

(fn apply-function [name value state]
  (let [result
        (if (= name "sqrt")
            (do
              (when (< value 0) (raise-error :domain))
              (math.sqrt value))

            (= name "cbrt") (cbrt value)
            (= name "abs") (math.abs value)

            (= name "ln")
            (do
              (when (<= value 0) (raise-error :domain))
              (math.log value))

            (= name "log")
            (do
              (when (<= value 0) (raise-error :domain))
              (math.log value 10))

            (= name "log2")
            (do
              (when (<= value 0) (raise-error :domain))
              (math.log value 2))

            (= name "exp") (math.exp value)
            (= name "sin") (math.sin (to-radians value state))
            (= name "cos") (math.cos (to-radians value state))
            (= name "tan") (math.tan (to-radians value state))

            (= name "asin")
            (do
              (when (or (< value -1) (> value 1)) (raise-error :domain))
              (from-radians (math.asin value) state))

            (= name "acos")
            (do
              (when (or (< value -1) (> value 1)) (raise-error :domain))
              (from-radians (math.acos value) state))

            (= name "atan") (from-radians (math.atan value) state)
            (= name "sinh") (sinh value)
            (= name "cosh") (cosh value)
            (= name "tanh") (tanh value)
            (= name "asinh") (asinh value)
            (= name "acosh") (acosh value)
            (= name "atanh") (atanh value)
            (= name "floor") (math.floor value)
            (= name "ceil") (math.ceil value)

            (= name "round")
            (let [sign (if (< value 0) -1 1)
                  magnitude (math.abs value)
                  whole (math.floor magnitude)
                  rounded (if (>= (- magnitude whole) 0.5) (+ whole 1) whole)]
              (* sign rounded))

            (syntax-error))]
    (check-finite result)))

;; ---------------------------------------------------------------------------
;; Evaluator
;; ---------------------------------------------------------------------------

(fn evaluate-node [node state]
  (let [kind node.kind]
    (if (= kind :number)
        node.value

        (= kind :constant)
        (let [name node.name]
          (if (= name "ans")
              (+ state.ans 0.0)
              (. constants name)))

        (= kind :unary)
        (apply-unary node.op (evaluate-node node.operand state))

        (= kind :binary)
        (let [left (evaluate-node node.left state)
              right (evaluate-node node.right state)]
          (apply-binary node.op left right))

        (= kind :postfix)
        (let [value (evaluate-node node.operand state)]
          (if (= node.op "!")
              (factorial value)
              (check-finite (/ value 100))))

        (= kind :call)
        (apply-function node.name (evaluate-node node.arg state) state)

        (syntax-error))))

(fn evaluate-expression [expression angle-mode ans]
  (let [tokens (tokenize expression)
        ast (parse tokens)
        state {:angle angle-mode :ans ans}]
    (evaluate-node ast state)))

;; ---------------------------------------------------------------------------
;; Formatting and CLI
;; ---------------------------------------------------------------------------

(fn format-number [value]
  (if (= value 0)
      "0"
      (string.format "%.17g" value)))

(fn trim [text]
  (let [left (string.gsub text "^%s+" "")
        right (string.gsub left "%s+$" "")]
    right))

(fn parse-ans-value [text]
  (let [value (tonumber text)]
    (when (not value) (syntax-error))
    (when (not (is-finite value)) (raise-error :overflow))
    (if (= value 0) 0.0 (+ value 0.0))))

(fn handle-directive [line state]
  (let [(command rest) (string.match line "^#(%S+)%s*(.*)$")]
    (when command
      (let [cmd (string.lower command)]
        (if (= cmd "deg")
            (set state.angle "deg")
            (= cmd "rad")
            (set state.angle "rad")
            (= cmd "ans")
            (let [value (tonumber rest)]
              (when (and value (is-finite value))
                (set state.ans (if (= value 0) 0.0 (+ value 0.0)))))
            nil)))))

(fn run-stdin [state]
  (: io.stdout :setvbuf "line")
  (fn loop []
    (let [raw (io.read "*l")]
      (when raw
        (let [line (string.gsub raw "\r$" "")
              trimmed (trim line)]
          (if (= trimmed "")
              nil
              (do
                (if (= (string.sub trimmed 1 1) "#")
                    (handle-directive trimmed state)
                    (let [(ok result) (pcall evaluate-expression trimmed state.angle state.ans)]
                      (if ok
                          (do
                            (: io.stdout :write (.. (format-number result) "\n"))
                            (set state.ans result))
                          (: io.stdout :write (.. "Error: " (error-kind result) "\n")))))
                (loop)))))))
  (loop)
  0)

(fn fail-single-shot [err]
  (: io.stderr :write (.. "Error: " (error-kind err) "\n"))
  (: io.stderr :flush)
  1)

(fn main []
  (var angle-mode "rad")
  (var ans 0.0)
  (var expression nil)
  (var show-help false)
  (let [args (or _G.arg [])]
    (var i 1)
    (while (<= i (length args))
      (let [argument (. args i)]
        (if (= argument "--deg")
            (set angle-mode "deg")
            (= argument "--rad")
            (set angle-mode "rad")
            (= argument "--help")
            (set show-help true)

            (= argument "--ans")
            (do
              (set i (+ i 1))
              (let [value (. args i)]
                (when (= value nil)
                  (os.exit (fail-single-shot {:kind :syntax})))
                (let [(ok parsed) (pcall parse-ans-value value)]
                  (if ok
                      (set ans parsed)
                      (os.exit (fail-single-shot parsed))))))

            (and (>= (length argument) 6)
                 (= (string.sub argument 1 6) "--ans="))
            (let [(ok parsed) (pcall parse-ans-value (string.sub argument 7))]
              (if ok
                  (set ans parsed)
                  (os.exit (fail-single-shot parsed))))

            (do
              (when (not= expression nil)
                (os.exit (fail-single-shot {:kind :syntax})))
              (set expression argument))))
      (set i (+ i 1))))
  (if show-help
      (do
        (: io.stdout :write (.. USAGE "\n"))
        (: io.stdout :flush)
        0)
      (= expression nil)
      (let [state {:angle angle-mode :ans ans}
            code (run-stdin state)]
        (: io.stdout :flush)
        code)
      (let [(ok result) (pcall evaluate-expression expression angle-mode ans)]
        (if ok
            (do
              (: io.stdout :write (.. (format-number result) "\n"))
              (: io.stdout :flush)
              0)
            (fail-single-shot result)))))

(os.exit (main))
