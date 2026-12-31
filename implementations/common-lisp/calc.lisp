;;;; Polycalc engineering calculator -- Common Lisp (SBCL) implementation.
;;;; Hand-written tokenizer and recursive-descent parser, stdlib only.

(defpackage #:polycalc
  (:use #:cl)
  (:export #:main))

(in-package #:polycalc)

(define-condition calc-error (error)
  ((kind :initarg :kind :reader calc-error-kind)))

(defun fail (kind)
  (error 'calc-error :kind kind))

(defun finitep (x)
  (and (realp x)
       (handler-case
           (not (sb-kernel:float-infinity-or-nan-p (coerce x 'double-float)))
         (error () nil))))

(defun finite (x)
  (if (finitep x)
      (coerce x 'double-float)
      (fail "overflow")))

(defun to-d (x)
  (coerce x 'double-float))

;; ---------------------------------------------------------------------------
;; Tokenizer
;; ---------------------------------------------------------------------------

(defun ascii-digit-p (ch)
  (and ch (char>= ch #\0) (char<= ch #\9)))

(defun ascii-letter-p (ch)
  (and ch (or (and (char>= ch #\a) (char<= ch #\z))
              (and (char>= ch #\A) (char<= ch #\Z)))))

(defun ident-start-p (ch)
  (or (ascii-letter-p ch) (eql ch #\_)))

(defun ident-char-p (ch)
  (or (ident-start-p ch) (ascii-digit-p ch)))

(defun space-char-p (ch)
  (member (char-code ch) '(9 10 11 12 13 32)))

(defun tokenize (src)
  (let ((tokens '())
        (i 0)
        (n (length src)))
    (flet ((emit (kind &optional value)
             (push (list kind (or value "")) tokens)))
      (loop while (< i n) do
        (let ((ch (char src i)))
          (cond
            ((space-char-p ch)
             (incf i))
            ((or (ascii-digit-p ch)
                 (and (char= ch #\.) (< (1+ i) n)
                      (ascii-digit-p (char src (1+ i)))))
             (let ((start i))
               (loop while (and (< i n) (ascii-digit-p (char src i))) do (incf i))
               (when (and (< i n) (char= (char src i) #\.))
                 (incf i)
                 (loop while (and (< i n) (ascii-digit-p (char src i))) do (incf i)))
               ;; Exponent only when e/E + optional sign + at least one digit
               (when (and (< i n) (member (char src i) '(#\e #\E)))
                 (let ((j (1+ i)))
                   (when (and (< j n) (member (char src j) '(#\+ #\-)))
                     (incf j))
                   (when (and (< j n) (ascii-digit-p (char src j)))
                     (setf i (1+ j))
                     (loop while (and (< i n) (ascii-digit-p (char src i))) do (incf i)))))
               (emit :number (subseq src start i))))
            ((ident-start-p ch)
             (let ((start i))
               (loop while (and (< i n) (ident-char-p (char src i))) do (incf i))
               (emit :ident (subseq src start i))))
            ((member ch '(#\+ #\- #\* #\/ #\^))
             (emit :op (string ch))
             (incf i))
            ((char= ch #\()
             (emit :lparen "(")
             (incf i))
            ((char= ch #\))
             (emit :rparen ")")
             (incf i))
            ((char= ch #\!)
             (emit :bang "!")
             (incf i))
            ((char= ch #\%)
             (emit :percent "%")
             (incf i))
            (t (fail "syntax")))))
      (emit :eof "")
      (coerce (nreverse tokens) 'vector))))

;; ---------------------------------------------------------------------------
;; Numeric helpers
;; ---------------------------------------------------------------------------

(defparameter +constants+
  (list (cons "pi" (to-d pi))
        (cons "e" (exp 1.0d0))
        (cons "tau" (to-d (* 2.0d0 pi)))
        (cons "phi" (to-d (/ (+ 1.0d0 (sqrt 5.0d0)) 2.0d0)))))

(defparameter +functions+
  '("sqrt" "cbrt" "abs" "ln" "log" "log2" "exp"
    "sin" "cos" "tan" "asin" "acos" "atan"
    "sinh" "cosh" "tanh" "asinh" "acosh" "atanh"
    "floor" "ceil" "round"))

(defun parse-number-string (str)
  (let ((s (string-trim '(#\Space #\Tab #\Return #\Newline) str)))
    (when (zerop (length s)) (fail "syntax"))
    (let ((val (handler-case
                   (let ((*read-default-float-format* 'double-float))
                     (multiple-value-bind (obj pos) (read-from-string s nil nil)
                       (unless (and obj (numberp pos)
                                    (= pos (length s))
                                    (realp obj))
                         (fail "syntax"))
                       obj))
                 (calc-error (c) (error c))
                 (floating-point-overflow () (fail "overflow"))
                 (error () (fail "syntax")))))
      (finite val))))

(defun factorial (x)
  (unless (finitep x) (fail "overflow"))
  (when (or (< x 0.0d0) (/= x (ffloor x))) (fail "domain"))
  (when (> x 170.0d0) (fail "overflow"))
  (let ((n (truncate x))
        (acc 1.0d0))
    (dotimes (i n (finite acc))
      (setf acc (* acc (to-d (1+ i)))))))

(defun power (base exponent)
  (when (and (= base 0.0d0) (< exponent 0.0d0))
    (fail "domain"))
  (when (and (< base 0.0d0)
             (/= exponent (truncate exponent)))
    (fail "domain"))
  (let ((res (handler-case (expt base exponent)
               (floating-point-overflow () (fail "overflow"))
               (division-by-zero () (fail "domain"))
               (arithmetic-error () (fail "domain")))))
    (unless (realp res) (fail "domain"))
    (finite res)))

(defun fmod (a b)
  (when (= b 0.0d0) (fail "division by zero"))
  (let ((r (nth-value 1 (ftruncate a b))))
    (finite r)))

(defun round-away (x)
  (finite (if (>= x 0.0d0)
              (ffloor (+ x 0.5d0))
              (fceiling (- x 0.5d0)))))

(defun call-fn (name x deg)
  (let ((pi-d (to-d pi)))
    (labels ((checked (thunk)
               (handler-case
                   (finite (funcall thunk))
                 (calc-error (c) (error c))
                 (floating-point-overflow () (fail "overflow"))
                 (division-by-zero () (fail "division by zero"))
                 (floating-point-invalid-operation () (fail "domain"))
                 (arithmetic-error () (fail "domain")))))
      (cond
        ((string= name "sqrt")
         (when (< x 0.0d0) (fail "domain"))
         (checked (lambda () (sqrt x))))
        ((string= name "cbrt")
         (checked (lambda ()
                    (if (< x 0.0d0)
                        (- (expt (- x) (/ 1.0d0 3.0d0)))
                        (expt x (/ 1.0d0 3.0d0))))))
        ((string= name "abs")
         (checked (lambda () (abs x))))
        ((string= name "ln")
         (when (<= x 0.0d0) (fail "domain"))
         (checked (lambda () (log x))))
        ((string= name "log")
         (when (<= x 0.0d0) (fail "domain"))
         (checked (lambda () (log x 10.0d0))))
        ((string= name "log2")
         (when (<= x 0.0d0) (fail "domain"))
         (checked (lambda () (log x 2.0d0))))
        ((string= name "exp")
         (checked (lambda () (exp x))))
        ((string= name "sin")
         (checked (lambda () (sin (if deg (* x (/ pi-d 180.0d0)) x)))))
        ((string= name "cos")
         (checked (lambda () (cos (if deg (* x (/ pi-d 180.0d0)) x)))))
        ((string= name "tan")
         (checked (lambda () (tan (if deg (* x (/ pi-d 180.0d0)) x)))))
        ((string= name "asin")
         (when (or (< x -1.0d0) (> x 1.0d0)) (fail "domain"))
         (checked (lambda ()
                    (let ((r (asin x)))
                      (if deg (* r (/ 180.0d0 pi-d)) r)))))
        ((string= name "acos")
         (when (or (< x -1.0d0) (> x 1.0d0)) (fail "domain"))
         (checked (lambda ()
                    (let ((r (acos x)))
                      (if deg (* r (/ 180.0d0 pi-d)) r)))))
        ((string= name "atan")
         (checked (lambda ()
                    (let ((r (atan x)))
                      (if deg (* r (/ 180.0d0 pi-d)) r)))))
        ((string= name "sinh")
         (checked (lambda () (sinh x))))
        ((string= name "cosh")
         (checked (lambda () (cosh x))))
        ((string= name "tanh")
         (checked (lambda () (tanh x))))
        ((string= name "asinh")
         (checked (lambda () (asinh x))))
        ((string= name "acosh")
         (when (< x 1.0d0) (fail "domain"))
         (checked (lambda () (acosh x))))
        ((string= name "atanh")
         (when (or (<= x -1.0d0) (>= x 1.0d0)) (fail "domain"))
         (checked (lambda () (atanh x))))
        ((string= name "floor")
         (checked (lambda () (ffloor x))))
        ((string= name "ceil")
         (checked (lambda () (fceiling x))))
        ((string= name "round")
         (round-away x))
        (t (fail "syntax"))))))

;; ---------------------------------------------------------------------------
;; Recursive-descent parser
;; ---------------------------------------------------------------------------

(defstruct (parser (:constructor make-parser (tokens ans deg)))
  tokens
  (pos 0)
  ans
  deg)

(defun tok-kind (tok) (first tok))
(defun tok-val (tok) (second tok))

(defun p-peek (p)
  (let ((v (parser-tokens p))
        (i (parser-pos p)))
    (if (< i (length v)) (aref v i) (aref v (1- (length v))))))

(defun p-advance (p)
  (prog1 (p-peek p)
    (incf (parser-pos p))))

(defun p-op-p (p op)
  (let ((tok (p-peek p)))
    (and (eq (tok-kind tok) :op) (string= (tok-val tok) op))))

(defun parse-add (p)
  (let ((value (parse-mul p)))
    (loop while (let ((tok (p-peek p)))
                  (and (eq (tok-kind tok) :op)
                       (or (string= (tok-val tok) "+")
                           (string= (tok-val tok) "-"))))
          do (let* ((op (tok-val (p-advance p)))
                    (rhs (parse-mul p)))
               (setf value
                     (finite (if (string= op "+")
                                 (+ value rhs)
                                 (- value rhs))))))
    value))

(defun parse-mul (p)
  (let ((value (parse-unary p)))
    (loop
      (let ((tok (p-peek p)))
        (cond
          ((and (eq (tok-kind tok) :op)
                (or (string= (tok-val tok) "*")
                    (string= (tok-val tok) "/")))
           (let* ((op (tok-val (p-advance p)))
                  (rhs (parse-unary p)))
             (if (string= op "*")
                 (setf value (finite (* value rhs)))
                 (progn
                   (when (= rhs 0.0d0) (fail "division by zero"))
                   (setf value (finite (/ value rhs)))))))
          ((and (eq (tok-kind tok) :ident)
                (string= (tok-val tok) "mod"))
           (p-advance p)
           (let ((rhs (parse-unary p)))
             (setf value (fmod value rhs))))
          ((or (eq (tok-kind tok) :lparen)
               (and (eq (tok-kind tok) :ident)
                    (not (string= (tok-val tok) "mod"))))
           (let ((rhs (parse-unary p)))
             (setf value (finite (* value rhs)))))
          (t (return)))))
    value))

(defun parse-unary (p)
  (if (or (p-op-p p "+") (p-op-p p "-"))
      (let ((op (tok-val (p-advance p))))
        (let ((value (parse-unary p)))
          (if (string= op "-") (finite (- value)) value)))
      (parse-power p)))

(defun parse-power (p)
  (let ((base (parse-postfix p)))
    (if (p-op-p p "^")
        (progn
          (p-advance p)
          (let ((exponent (parse-unary p)))
            (power base exponent)))
        base)))

(defun parse-postfix (p)
  (let ((value (parse-primary p)))
    (loop
      (let ((k (tok-kind (p-peek p))))
        (cond
          ((eq k :bang)
           (p-advance p)
           (setf value (factorial value)))
          ((eq k :percent)
           (p-advance p)
           (setf value (finite (/ value 100.0d0))))
          (t (return)))))
    value))

(defun expect-and-advance (p kind)
  (unless (eq (tok-kind (p-peek p)) kind)
    (fail "syntax"))
  (p-advance p))

(defun parse-primary (p)
  (let ((tok (p-peek p)))
    (case (tok-kind tok)
      (:number
       (p-advance p)
       (parse-number-string (tok-val tok)))
      (:lparen
       (p-advance p)
       (let ((value (parse-add p)))
         (expect-and-advance p :rparen)
         value))
      (:ident
       (let ((name (tok-val tok)))
         (cond
           ((string= name "ans")
            (p-advance p)
            (finite (parser-ans p)))
           ((assoc name +constants+ :test #'string=)
            (p-advance p)
            (cdr (assoc name +constants+ :test #'string=)))
           ((member name +functions+ :test #'string=)
            (p-advance p)
            (expect-and-advance p :lparen)
            (let ((arg (parse-add p)))
              (expect-and-advance p :rparen)
              (call-fn name arg (parser-deg p))))
           (t
            (fail "syntax")))))
      (t
       (fail "syntax")))))

(defun evaluate (expr ans deg)
  (sb-int:with-float-traps-masked (:overflow :invalid :divide-by-zero)
    (let ((tokens (tokenize expr)))
      (when (eq (tok-kind (aref tokens 0)) :eof)
        (fail "syntax"))
      (let ((p (make-parser tokens ans deg))
            (value nil))
        (setf value (parse-add p))
        (unless (eq (tok-kind (p-peek p)) :eof)
          (fail "syntax"))
        (finite value)))))

(defun safe-evaluate (expr ans deg)
  (handler-case
      (values (evaluate expr ans deg) nil)
    (calc-error (c) (values nil (calc-error-kind c)))
    (division-by-zero () (values nil "division by zero"))
    (floating-point-overflow () (values nil "overflow"))
    (floating-point-invalid-operation () (values nil "domain"))
    (arithmetic-error () (values nil "overflow"))
    (error () (values nil "syntax"))))

;; ---------------------------------------------------------------------------
;; Formatting & CLI
;; ---------------------------------------------------------------------------

(defun format-number (value)
  (if (= value 0.0d0)
      "0"
      (string-trim " "
                   (substitute #\e #\d
                               (string-downcase (format nil "~,16E" value))))))

(defun split-whitespace (str)
  (let ((parts '()) (i 0) (n (length str)))
    (loop while (< i n) do
      (loop while (and (< i n) (member (char str i) '(#\Space #\Tab #\Return #\Newline)))
            do (incf i))
      (when (< i n)
        (let ((start i))
          (loop while (and (< i n)
                           (not (member (char str i) '(#\Space #\Tab #\Return #\Newline))))
                do (incf i))
          (push (subseq str start i) parts))))
    (nreverse parts)))

(defun run-stdin (deg ans)
  (loop
    (let ((raw (read-line *standard-input* nil nil)))
      (when (null raw) (return))
      (let ((line (string-trim '(#\Space #\Tab #\Return #\Newline) raw)))
        (when (zerop (length line)) (return))
        (if (char= (char line 0) #\#)
            (let ((parts (split-whitespace line)))
              (when parts
                (let ((directive (string-downcase (first parts))))
                  (cond
                    ((string= directive "#deg") (setf deg t))
                    ((string= directive "#rad") (setf deg nil))
                    ((and (string= directive "#ans") (>= (length parts) 2))
                     (let ((v (handler-case (parse-number-string (second parts))
                                (error () nil))))
                       (when v (setf ans v))))))))
            (multiple-value-bind (result err) (safe-evaluate line ans deg)
              (if err
                  (format *standard-output* "Error: ~A~%" err)
                  (progn
                    (format *standard-output* "~A~%" (format-number result))
                    (setf ans result)))
              (force-output *standard-output*))))))
  0)

(defun join-strings (strings sep)
  (with-output-to-string (out)
    (loop for s in strings
          for first-p = t then nil
          do (unless first-p (write-string sep out))
             (write-string s out))))

(defun main (argv)
  (let ((deg nil)
        (ans 0.0d0)
        (positional '())
        (i 0)
        (n (length argv)))
    (loop while (< i n) do
      (let ((arg (elt argv i)))
        (cond
          ((string= arg "--deg") (setf deg t))
          ((string= arg "--rad") (setf deg nil))
          ((string= arg "--ans")
           (when (>= (1+ i) n) (fail "syntax"))
           (incf i)
           (setf ans (parse-number-string (elt argv i))))
          ((or (string= arg "--help") (string= arg "-h"))
           (format t "Usage: calc.lisp [--deg|--rad] [--ans N] <expr>~%")
           (return-from main 0))
          (t (push arg positional))))
      (incf i))
    (setq positional (nreverse positional))
    (if (null positional)
        (run-stdin deg ans)
        (multiple-value-bind (result err)
            (safe-evaluate (join-strings positional " ") ans deg)
          (if err
              (progn
                (format *error-output* "Error: ~A~%" err)
                (force-output *error-output*)
                1)
              (progn
                (format *standard-output* "~A~%" (format-number result))
                (force-output *standard-output*)
                0))))))

(let ((code (handler-case (main (rest sb-ext:*posix-argv*))
              (calc-error (c)
                (format *error-output* "Error: ~A~%" (calc-error-kind c))
                (force-output *error-output*)
                1)
              (error ()
                (format *error-output* "Error: syntax~%")
                (force-output *error-output*)
                1))))
  (sb-ext:exit :code code :abort t))
