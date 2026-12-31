(module
  ;; Polycalc independent implementation in WebAssembly text format (WAT).
  ;; Hand-written tokenizer, recursive-descent parser and evaluator over
  ;; linear memory. Host imports only provide scalar libm functions,
  ;; decimal-string-to-f64 conversion, and output line I/O.

  (import "math" "pow"   (func $m_pow (param f64 f64) (result f64)))
  (import "math" "sin"   (func $m_sin (param f64) (result f64)))
  (import "math" "cos"   (func $m_cos (param f64) (result f64)))
  (import "math" "tan"   (func $m_tan (param f64) (result f64)))
  (import "math" "asin"  (func $m_asin (param f64) (result f64)))
  (import "math" "acos"  (func $m_acos (param f64) (result f64)))
  (import "math" "atan"  (func $m_atan (param f64) (result f64)))
  (import "math" "sinh"  (func $m_sinh (param f64) (result f64)))
  (import "math" "cosh"  (func $m_cosh (param f64) (result f64)))
  (import "math" "tanh"  (func $m_tanh (param f64) (result f64)))
  (import "math" "asinh" (func $m_asinh (param f64) (result f64)))
  (import "math" "acosh" (func $m_acosh (param f64) (result f64)))
  (import "math" "atanh" (func $m_atanh (param f64) (result f64)))
  (import "math" "exp"   (func $m_exp (param f64) (result f64)))
  (import "math" "ln"    (func $m_log (param f64) (result f64)))
  (import "math" "log10" (func $m_log10 (param f64) (result f64)))
  (import "math" "log2"  (func $m_log2 (param f64) (result f64)))
  (import "math" "cbrt"  (func $m_cbrt (param f64) (result f64)))

  (import "h" "parse_f64" (func $parse_f64 (param i32 i32) (result f64)))
  (import "h" "num_line"  (func $num_line (param f64)))
  (import "h" "put"       (func $put (param i32 i32 i32)))

  (memory (export "mem") 32)

  (global $LINE_BUF i32 (i32.const 65536))
  (global $IN_BUF (export "in_buf_addr") i32 (i32.const 131072))
  (global $EXPR_BUF i32 (i32.const 262144))
  (global $TK_KIND i32 (i32.const 327680))
  (global $TK_NUM i32 (i32.const 360448))
  (global $TK_START i32 (i32.const 425984))
  (global $TK_LEN i32 (i32.const 458752))
  (global $ARG_START i32 (i32.const 491520))
  (global $ARG_LEN i32 (i32.const 492544))

  (global $PI f64 (f64.const 3.14159265358979323846))
  (global $E f64 (f64.const 2.71828182845904523536))
  (global $TAU f64 (f64.const 6.28318530717958647692))
  (global $PHI f64 (f64.const 1.61803398874989484820))
  (global $DBLMAX f64 (f64.const 1.7976931348623157e+308))

  (global $src_base (mut i32) (i32.const 65536))
  (global $errc (mut i32) (i32.const 0))
  (global $tp (mut i32) (i32.const 0))
  (global $tk_n (mut i32) (i32.const 0))
  (global $deg (mut i32) (i32.const 0))
  (global $ans (mut f64) (f64.const 0.0))
  (global $pr_ok (mut i32) (i32.const 0))
  (global $pr_val (mut f64) (f64.const 0.0))
  (global $ev_ok (mut i32) (i32.const 0))

  (data (i32.const 16384) "Error: division by zero\n")
  (data (i32.const 16416) "Error: domain\n")
  (data (i32.const 16432) "Error: overflow\n")
  (data (i32.const 16448) "Error: syntax\n")
  (data (i32.const 16464) "ans")
  (data (i32.const 16480) "pi")
  (data (i32.const 16496) "e")
  (data (i32.const 16512) "tau")
  (data (i32.const 16528) "phi")
  (data (i32.const 16544) "mod")
  (data (i32.const 16560) "#deg")
  (data (i32.const 16576) "#rad")
  (data (i32.const 16592) "#ans")
  (data (i32.const 16608) "sqrt")
  (data (i32.const 16624) "cbrt")
  (data (i32.const 16640) "abs")
  (data (i32.const 16656) "ln")
  (data (i32.const 16672) "log")
  (data (i32.const 16688) "log2")
  (data (i32.const 16704) "exp")
  (data (i32.const 16720) "sin")
  (data (i32.const 16736) "cos")
  (data (i32.const 16752) "tan")
  (data (i32.const 16768) "asin")
  (data (i32.const 16784) "acos")
  (data (i32.const 16800) "atan")
  (data (i32.const 16816) "sinh")
  (data (i32.const 16832) "cosh")
  (data (i32.const 16848) "tanh")
  (data (i32.const 16864) "asinh")
  (data (i32.const 16880) "acosh")
  (data (i32.const 16896) "atanh")
  (data (i32.const 16912) "floor")
  (data (i32.const 16928) "ceil")
  (data (i32.const 16944) "round")
  (data (i32.const 16960) "--deg")
  (data (i32.const 16976) "--rad")
  (data (i32.const 16992) "--ans")
  (data (i32.const 17008) "--help")
  (data (i32.const 17024) "-h")
  (data (i32.const 17040) "Usage: calc [--deg|--rad] [--ans N] <expr>\n")

(func $fail (param $code i32)
  (if
    (i32.eq (global.get $errc) (i32.const 0))
    (then (global.set $errc (local.get $code)))
  )
)

(func $chk (param $x f64) (result f64)
  (if
    (i32.or
      (f64.ne (local.get $x) (local.get $x))
      (i32.or
        (f64.gt (local.get $x) (global.get $DBLMAX))
        (f64.lt (local.get $x) (f64.neg (global.get $DBLMAX)))
      )
    )
    (then (call $fail (i32.const 4)) (return (f64.const 0)))
  )
  (local.get $x)
)

(func $is_sp (param $c i32) (result i32)
  (i32.or
    (i32.or
      (i32.eq (local.get $c) (i32.const 32))
      (i32.eq (local.get $c) (i32.const 9))
    )
    (i32.or
      (i32.or
        (i32.eq (local.get $c) (i32.const 10))
        (i32.eq (local.get $c) (i32.const 13))
      )
      (i32.or
        (i32.eq (local.get $c) (i32.const 11))
        (i32.eq (local.get $c) (i32.const 12))
      )
    )
  )
)

(func $is_dig (param $c i32) (result i32)
  (i32.and
    (i32.ge_u (local.get $c) (i32.const 48))
    (i32.le_u (local.get $c) (i32.const 57))
  )
)

(func $is_alp (param $c i32) (result i32)
  (i32.or
    (i32.or
      (i32.and
        (i32.ge_u (local.get $c) (i32.const 97))
        (i32.le_u (local.get $c) (i32.const 122))
      )
      (i32.and
        (i32.ge_u (local.get $c) (i32.const 65))
        (i32.le_u (local.get $c) (i32.const 90))
      )
    )
    (i32.eq (local.get $c) (i32.const 95))
  )
)

(func $is_alnum (param $c i32) (result i32)
  (i32.or (call $is_alp (local.get $c)) (call $is_dig (local.get $c)))
)

(func $bytes_eq (param $p1 i32) (param $l1 i32) (param $p2 i32) (param $l2 i32) (result i32)
  (local $i i32)
  (if (i32.ne (local.get $l1) (local.get $l2)) (then (return (i32.const 0))))
  (local.set $i (i32.const 0))
  (block $done
    (loop $lp
      (br_if $done (i32.ge_s (local.get $i) (local.get $l1)))
      (if
        (i32.ne
          (i32.load8_u (i32.add (local.get $p1) (local.get $i)))
          (i32.load8_u (i32.add (local.get $p2) (local.get $i)))
        )
        (then (return (i32.const 0)))
      )
      (local.set $i (i32.add (local.get $i) (i32.const 1)))
      (br $lp)
    )
  )
  (i32.const 1)
)

(func $tok_eq (param $idx i32) (param $addr i32) (param $len i32) (result i32)
  (call $bytes_eq
    (i32.add
      (global.get $src_base)
      (i32.load
        (i32.add (global.get $TK_START) (i32.mul (local.get $idx) (i32.const 4)))
      )
    )
    (i32.load
      (i32.add (global.get $TK_LEN) (i32.mul (local.get $idx) (i32.const 4)))
    )
    (local.get $addr)
    (local.get $len)
  )
)

(func $emit_err (param $code i32) (param $stream i32)
  (block $done
    (if
      (i32.eq (local.get $code) (i32.const 2))
      (then
        (call $put (i32.const 16384) (i32.const 24) (local.get $stream))
        (br $done)
      )
    )
    (if
      (i32.eq (local.get $code) (i32.const 3))
      (then
        (call $put (i32.const 16416) (i32.const 14) (local.get $stream))
        (br $done)
      )
    )
    (if
      (i32.eq (local.get $code) (i32.const 4))
      (then
        (call $put (i32.const 16432) (i32.const 16) (local.get $stream))
        (br $done)
      )
    )
    (call $put (i32.const 16448) (i32.const 14) (local.get $stream))
  )
)

(func $set_line (param $ptr i32) (param $len i32)
  (local $i i32)
  (local.set $i (i32.const 0))
  (block $done
    (loop $lp
      (br_if $done (i32.ge_s (local.get $i) (local.get $len)))
      (i32.store8
        (i32.add (global.get $LINE_BUF) (local.get $i))
        (i32.load8_u (i32.add (local.get $ptr) (local.get $i)))
      )
      (local.set $i (i32.add (local.get $i) (i32.const 1)))
      (br $lp)
    )
  )
  (global.set $src_base (global.get $LINE_BUF))
)

(func $push_tok (param $kind i32) (param $start i32) (param $tlen i32) (param $val f64)
  (local $k i32)
  (if
    (i32.ge_s (global.get $tk_n) (i32.const 8192))
    (then (call $fail (i32.const 1)) (return))
  )
  (local.set $k (global.get $tk_n))
  (i32.store
    (i32.add (global.get $TK_KIND) (i32.mul (local.get $k) (i32.const 4)))
    (local.get $kind)
  )
  (i32.store
    (i32.add (global.get $TK_START) (i32.mul (local.get $k) (i32.const 4)))
    (local.get $start)
  )
  (i32.store
    (i32.add (global.get $TK_LEN) (i32.mul (local.get $k) (i32.const 4)))
    (local.get $tlen)
  )
  (f64.store
    (i32.add (global.get $TK_NUM) (i32.mul (local.get $k) (i32.const 8)))
    (local.get $val)
  )
  (global.set $tk_n (i32.add (local.get $k) (i32.const 1)))
)

(func $lb (param $off i32) (result i32)
  (i32.load8_u (i32.add (global.get $src_base) (local.get $off)))
)

(func $tokenize (param $n i32)
  (local $i i32)
  (local $j i32)
  (local $start i32)
  (local $c i32)
  (local $k i32)
  (global.set $tk_n (i32.const 0))
  (global.set $errc (i32.const 0))
  (local.set $i (i32.const 0))
  (block $exit
    (loop $lp
      (br_if $exit (i32.ge_s (local.get $i) (local.get $n)))
      (br_if $exit (i32.ne (global.get $errc) (i32.const 0)))
      (local.set $c (call $lb (local.get $i)))
      (if
        (call $is_sp (local.get $c))
        (then (local.set $i (i32.add (local.get $i) (i32.const 1))) (br $lp))
      )
      (if
        (i32.or
          (call $is_dig (local.get $c))
          (i32.and
            (i32.eq (local.get $c) (i32.const 46))
            (i32.and
              (i32.lt_s (i32.add (local.get $i) (i32.const 1)) (local.get $n))
              (call $is_dig (call $lb (i32.add (local.get $i) (i32.const 1))))
            )
          )
        )
        (then
          (local.set $start (local.get $i))
          (block $d1
            (loop $dl1
              (br_if $d1 (i32.ge_s (local.get $i) (local.get $n)))
              (br_if $d1 (i32.eqz (call $is_dig (call $lb (local.get $i)))))
              (local.set $i (i32.add (local.get $i) (i32.const 1)))
              (br $dl1)
            )
          )
          (if
            (i32.and
              (i32.lt_s (local.get $i) (local.get $n))
              (i32.eq (call $lb (local.get $i)) (i32.const 46))
            )
            (then
              (local.set $i (i32.add (local.get $i) (i32.const 1)))
              (block $d2
                (loop $dl2
                  (br_if $d2 (i32.ge_s (local.get $i) (local.get $n)))
                  (br_if $d2 (i32.eqz (call $is_dig (call $lb (local.get $i)))))
                  (local.set $i (i32.add (local.get $i) (i32.const 1)))
                  (br $dl2)
                )
              )
            )
          )
          (if
            (i32.and
              (i32.lt_s (local.get $i) (local.get $n))
              (i32.or
                (i32.eq (call $lb (local.get $i)) (i32.const 101))
                (i32.eq (call $lb (local.get $i)) (i32.const 69))
              )
            )
            (then
              (local.set $j (i32.add (local.get $i) (i32.const 1)))
              (if
                (i32.and
                  (i32.lt_s (local.get $j) (local.get $n))
                  (i32.or
                    (i32.eq (call $lb (local.get $j)) (i32.const 43))
                    (i32.eq (call $lb (local.get $j)) (i32.const 45))
                  )
                )
                (then (local.set $j (i32.add (local.get $j) (i32.const 1))))
              )
              (if
                (i32.and
                  (i32.lt_s (local.get $j) (local.get $n))
                  (call $is_dig (call $lb (local.get $j)))
                )
                (then
                  (local.set $i (local.get $j))
                  (block $d3
                    (loop $dl3
                      (br_if $d3 (i32.ge_s (local.get $i) (local.get $n)))
                      (br_if $d3 (i32.eqz (call $is_dig (call $lb (local.get $i)))))
                      (local.set $i (i32.add (local.get $i) (i32.const 1)))
                      (br $dl3)
                    )
                  )
                )
              )
            )
          )
          (call $push_tok
            (i32.const 1)
            (local.get $start)
            (i32.sub (local.get $i) (local.get $start))
            (call $parse_f64
              (i32.add (global.get $src_base) (local.get $start))
              (i32.sub (local.get $i) (local.get $start))
            )
          )
          (br $lp)
        )
      )
      (if
        (call $is_alp (local.get $c))
        (then
          (local.set $start (local.get $i))
          (block $d4
            (loop $dl4
              (br_if $d4 (i32.ge_s (local.get $i) (local.get $n)))
              (br_if $d4 (i32.eqz (call $is_alnum (call $lb (local.get $i)))))
              (local.set $i (i32.add (local.get $i) (i32.const 1)))
              (br $dl4)
            )
          )
          (call $push_tok
            (i32.const 2)
            (local.get $start)
            (i32.sub (local.get $i) (local.get $start))
            (f64.const 0)
          )
          (br $lp)
        )
      )
      (if
        (i32.or
          (i32.eq (local.get $c) (i32.const 43))
          (i32.or
            (i32.eq (local.get $c) (i32.const 45))
            (i32.or
              (i32.eq (local.get $c) (i32.const 42))
              (i32.or
                (i32.eq (local.get $c) (i32.const 47))
                (i32.eq (local.get $c) (i32.const 94))
              )
            )
          )
        )
        (then
          (call $push_tok (i32.const 3) (local.get $i) (i32.const 1) (f64.const 0))
          (local.set $i (i32.add (local.get $i) (i32.const 1)))
          (br $lp)
        )
      )
      (if
        (i32.or
          (i32.eq (local.get $c) (i32.const 40))
          (i32.or
            (i32.eq (local.get $c) (i32.const 41))
            (i32.or
              (i32.eq (local.get $c) (i32.const 33))
              (i32.eq (local.get $c) (i32.const 37))
            )
          )
        )
        (then
          (local.set $k (i32.const 4))
          (if
            (i32.eq (local.get $c) (i32.const 41))
            (then (local.set $k (i32.const 5)))
          )
          (if
            (i32.eq (local.get $c) (i32.const 33))
            (then (local.set $k (i32.const 6)))
          )
          (if
            (i32.eq (local.get $c) (i32.const 37))
            (then (local.set $k (i32.const 7)))
          )
          (call $push_tok (local.get $k) (local.get $i) (i32.const 1) (f64.const 0))
          (local.set $i (i32.add (local.get $i) (i32.const 1)))
          (br $lp)
        )
      )
      (call $fail (i32.const 1))
      (br $lp)
    )
  )
  (call $push_tok (i32.const 0) (local.get $n) (i32.const 0) (f64.const 0))
)

(func $tok_byte (param $idx i32) (result i32)
  (i32.load8_u
    (i32.add
      (global.get $src_base)
      (i32.load
        (i32.add (global.get $TK_START) (i32.mul (local.get $idx) (i32.const 4)))
      )
    )
  )
)

(func $func_id (param $idx i32) (result i32)
  (if
    (call $tok_eq (local.get $idx) (i32.const 16608) (i32.const 4))
    (then (return (i32.const 1)))
  )
  (if
    (call $tok_eq (local.get $idx) (i32.const 16624) (i32.const 4))
    (then (return (i32.const 2)))
  )
  (if
    (call $tok_eq (local.get $idx) (i32.const 16640) (i32.const 3))
    (then (return (i32.const 3)))
  )
  (if
    (call $tok_eq (local.get $idx) (i32.const 16656) (i32.const 2))
    (then (return (i32.const 4)))
  )
  (if
    (call $tok_eq (local.get $idx) (i32.const 16672) (i32.const 3))
    (then (return (i32.const 5)))
  )
  (if
    (call $tok_eq (local.get $idx) (i32.const 16688) (i32.const 4))
    (then (return (i32.const 6)))
  )
  (if
    (call $tok_eq (local.get $idx) (i32.const 16704) (i32.const 3))
    (then (return (i32.const 7)))
  )
  (if
    (call $tok_eq (local.get $idx) (i32.const 16720) (i32.const 3))
    (then (return (i32.const 8)))
  )
  (if
    (call $tok_eq (local.get $idx) (i32.const 16736) (i32.const 3))
    (then (return (i32.const 9)))
  )
  (if
    (call $tok_eq (local.get $idx) (i32.const 16752) (i32.const 3))
    (then (return (i32.const 10)))
  )
  (if
    (call $tok_eq (local.get $idx) (i32.const 16768) (i32.const 4))
    (then (return (i32.const 11)))
  )
  (if
    (call $tok_eq (local.get $idx) (i32.const 16784) (i32.const 4))
    (then (return (i32.const 12)))
  )
  (if
    (call $tok_eq (local.get $idx) (i32.const 16800) (i32.const 4))
    (then (return (i32.const 13)))
  )
  (if
    (call $tok_eq (local.get $idx) (i32.const 16816) (i32.const 4))
    (then (return (i32.const 14)))
  )
  (if
    (call $tok_eq (local.get $idx) (i32.const 16832) (i32.const 4))
    (then (return (i32.const 15)))
  )
  (if
    (call $tok_eq (local.get $idx) (i32.const 16848) (i32.const 4))
    (then (return (i32.const 16)))
  )
  (if
    (call $tok_eq (local.get $idx) (i32.const 16864) (i32.const 5))
    (then (return (i32.const 17)))
  )
  (if
    (call $tok_eq (local.get $idx) (i32.const 16880) (i32.const 5))
    (then (return (i32.const 18)))
  )
  (if
    (call $tok_eq (local.get $idx) (i32.const 16896) (i32.const 5))
    (then (return (i32.const 19)))
  )
  (if
    (call $tok_eq (local.get $idx) (i32.const 16912) (i32.const 5))
    (then (return (i32.const 20)))
  )
  (if
    (call $tok_eq (local.get $idx) (i32.const 16928) (i32.const 4))
    (then (return (i32.const 21)))
  )
  (if
    (call $tok_eq (local.get $idx) (i32.const 16944) (i32.const 5))
    (then (return (i32.const 22)))
  )
  (i32.const 0)
)

(func $factorial (param $x f64) (result f64)
  (local $i i32)
  (local $n i32)
  (local $r f64)
  (if
    (i32.or
      (f64.lt (local.get $x) (f64.const 0))
      (f64.ne (local.get $x) (f64.floor (local.get $x)))
    )
    (then (call $fail (i32.const 3)) (return (f64.const 0)))
  )
  (if
    (f64.gt (local.get $x) (f64.const 170))
    (then (call $fail (i32.const 4)) (return (f64.const 0)))
  )
  (local.set $n (i32.trunc_sat_f64_s (local.get $x)))
  (local.set $r (f64.const 1))
  (local.set $i (i32.const 2))
  (block $done
    (loop $lp
      (br_if $done (i32.gt_s (local.get $i) (local.get $n)))
      (local.set $r (f64.mul (local.get $r) (f64.convert_i32_s (local.get $i))))
      (local.set $i (i32.add (local.get $i) (i32.const 1)))
      (br $lp)
    )
  )
  (call $chk (local.get $r))
)

(func $power (param $a f64) (param $b f64) (result f64)
  (local $m f64)
  (if (f64.eq (local.get $b) (f64.const 0)) (then (return (f64.const 1))))
  (if
    (f64.eq (local.get $a) (f64.const 0))
    (then
      (if
        (f64.lt (local.get $b) (f64.const 0))
        (then (call $fail (i32.const 3)) (return (f64.const 0)))
      )
      (return (f64.const 0))
    )
  )
  (if
    (f64.lt (local.get $a) (f64.const 0))
    (then
      (if
        (f64.ne (local.get $b) (f64.floor (local.get $b)))
        (then (call $fail (i32.const 3)) (return (f64.const 0)))
      )
      (local.set $m
        (call $chk (call $m_pow (f64.neg (local.get $a)) (local.get $b)))
      )
      (if
        (f64.ne
          (f64.mul (f64.floor (f64.div (local.get $b) (f64.const 2))) (f64.const 2))
          (local.get $b)
        )
        (then (return (call $chk (f64.neg (local.get $m)))))
      )
      (return (local.get $m))
    )
  )
  (call $chk (call $m_pow (local.get $a) (local.get $b)))
)

(func $fmod (param $a f64) (param $b f64) (result f64)
  (local $r f64)
  (local $d f64)
  (local $d2 f64)
  (if
    (f64.eq (local.get $b) (f64.const 0))
    (then (call $fail (i32.const 2)) (return (f64.const 0)))
  )
  (local.set $r (f64.abs (local.get $a)))
  (local.set $d (f64.abs (local.get $b)))
  (if
    (f64.lt (local.get $r) (local.get $d))
    (then (return (call $chk (local.get $a))))
  )
  (local.set $d2 (local.get $d))
  (block $s1
    (loop $l1
      (br_if $s1 (f64.gt (local.get $d2) (f64.div (local.get $r) (f64.const 2))))
      (local.set $d2 (f64.mul (local.get $d2) (f64.const 2)))
      (br $l1)
    )
  )
  (block $s2
    (loop $l2
      (br_if $s2 (f64.lt (local.get $d2) (local.get $d)))
      (if
        (f64.ge (local.get $r) (local.get $d2))
        (then (local.set $r (f64.sub (local.get $r) (local.get $d2))))
      )
      (local.set $d2 (f64.div (local.get $d2) (f64.const 2)))
      (br $l2)
    )
  )
  (if
    (f64.lt (local.get $a) (f64.const 0))
    (then (local.set $r (f64.neg (local.get $r))))
  )
  (call $chk (local.get $r))
)

(func $call_func (param $fid i32) (param $x f64) (result f64)
  (local $rad f64)
  (local $r f64)
  (if (i32.ne (global.get $errc) (i32.const 0)) (then (return (f64.const 0))))
  (local.set $r (f64.const 0))
  (block $done
    (if
      (i32.eq (local.get $fid) (i32.const 1))
      (then
        (if
          (f64.lt (local.get $x) (f64.const 0))
          (then (call $fail (i32.const 3)))
          (else (local.set $r (f64.sqrt (local.get $x))))
        )
        (br $done)
      )
    )
    (if
      (i32.eq (local.get $fid) (i32.const 2))
      (then (local.set $r (call $m_cbrt (local.get $x))) (br $done))
    )
    (if
      (i32.eq (local.get $fid) (i32.const 3))
      (then (local.set $r (f64.abs (local.get $x))) (br $done))
    )
    (if
      (i32.eq (local.get $fid) (i32.const 4))
      (then
        (if
          (f64.le (local.get $x) (f64.const 0))
          (then (call $fail (i32.const 3)))
          (else (local.set $r (call $m_log (local.get $x))))
        )
        (br $done)
      )
    )
    (if
      (i32.eq (local.get $fid) (i32.const 5))
      (then
        (if
          (f64.le (local.get $x) (f64.const 0))
          (then (call $fail (i32.const 3)))
          (else (local.set $r (call $m_log10 (local.get $x))))
        )
        (br $done)
      )
    )
    (if
      (i32.eq (local.get $fid) (i32.const 6))
      (then
        (if
          (f64.le (local.get $x) (f64.const 0))
          (then (call $fail (i32.const 3)))
          (else (local.set $r (call $m_log2 (local.get $x))))
        )
        (br $done)
      )
    )
    (if
      (i32.eq (local.get $fid) (i32.const 7))
      (then (local.set $r (call $m_exp (local.get $x))) (br $done))
    )
    (local.set $rad (local.get $x))
    (if
      (global.get $deg)
      (then
        (local.set $rad
          (f64.div (f64.mul (local.get $x) (global.get $PI)) (f64.const 180))
        )
      )
    )
    (if
      (i32.eq (local.get $fid) (i32.const 8))
      (then (local.set $r (call $m_sin (local.get $rad))) (br $done))
    )
    (if
      (i32.eq (local.get $fid) (i32.const 9))
      (then (local.set $r (call $m_cos (local.get $rad))) (br $done))
    )
    (if
      (i32.eq (local.get $fid) (i32.const 10))
      (then (local.set $r (call $m_tan (local.get $rad))) (br $done))
    )
    (if
      (i32.eq (local.get $fid) (i32.const 11))
      (then
        (if
          (i32.or
            (f64.lt (local.get $x) (f64.const -1))
            (f64.gt (local.get $x) (f64.const 1))
          )
          (then (call $fail (i32.const 3)))
          (else
            (local.set $r (call $m_asin (local.get $x)))
            (if
              (global.get $deg)
              (then
                (local.set $r
                  (f64.div (f64.mul (local.get $r) (f64.const 180)) (global.get $PI))
                )
              )
            )
          )
        )
        (br $done)
      )
    )
    (if
      (i32.eq (local.get $fid) (i32.const 12))
      (then
        (if
          (i32.or
            (f64.lt (local.get $x) (f64.const -1))
            (f64.gt (local.get $x) (f64.const 1))
          )
          (then (call $fail (i32.const 3)))
          (else
            (local.set $r (call $m_acos (local.get $x)))
            (if
              (global.get $deg)
              (then
                (local.set $r
                  (f64.div (f64.mul (local.get $r) (f64.const 180)) (global.get $PI))
                )
              )
            )
          )
        )
        (br $done)
      )
    )
    (if
      (i32.eq (local.get $fid) (i32.const 13))
      (then
        (local.set $r (call $m_atan (local.get $x)))
        (if
          (global.get $deg)
          (then
            (local.set $r
              (f64.div (f64.mul (local.get $r) (f64.const 180)) (global.get $PI))
            )
          )
        )
        (br $done)
      )
    )
    (if
      (i32.eq (local.get $fid) (i32.const 14))
      (then (local.set $r (call $m_sinh (local.get $x))) (br $done))
    )
    (if
      (i32.eq (local.get $fid) (i32.const 15))
      (then (local.set $r (call $m_cosh (local.get $x))) (br $done))
    )
    (if
      (i32.eq (local.get $fid) (i32.const 16))
      (then (local.set $r (call $m_tanh (local.get $x))) (br $done))
    )
    (if
      (i32.eq (local.get $fid) (i32.const 17))
      (then (local.set $r (call $m_asinh (local.get $x))) (br $done))
    )
    (if
      (i32.eq (local.get $fid) (i32.const 18))
      (then
        (if
          (f64.lt (local.get $x) (f64.const 1))
          (then (call $fail (i32.const 3)))
          (else (local.set $r (call $m_acosh (local.get $x))))
        )
        (br $done)
      )
    )
    (if
      (i32.eq (local.get $fid) (i32.const 19))
      (then
        (if
          (i32.or
            (f64.le (local.get $x) (f64.const -1))
            (f64.ge (local.get $x) (f64.const 1))
          )
          (then (call $fail (i32.const 3)))
          (else (local.set $r (call $m_atanh (local.get $x))))
        )
        (br $done)
      )
    )
    (if
      (i32.eq (local.get $fid) (i32.const 20))
      (then (local.set $r (f64.floor (local.get $x))) (br $done))
    )
    (if
      (i32.eq (local.get $fid) (i32.const 21))
      (then (local.set $r (f64.ceil (local.get $x))) (br $done))
    )
    (if
      (i32.eq (local.get $fid) (i32.const 22))
      (then
        (local.set $r
          (select
            (f64.floor (f64.add (local.get $x) (f64.const 0.5)))
            (f64.ceil (f64.sub (local.get $x) (f64.const 0.5)))
            (f64.ge (local.get $x) (f64.const 0))
          )
        )
        (br $done)
      )
    )
    (call $fail (i32.const 1))
  )
  (if (i32.ne (global.get $errc) (i32.const 0)) (then (return (f64.const 0))))
  (call $chk (local.get $r))
)

(func $parse_primary (result f64)
  (local $v f64)
  (local $fid i32)
  (if (i32.ne (global.get $errc) (i32.const 0)) (then (return (f64.const 0))))
  (if
    (i32.eq
      (i32.load
        (i32.add (global.get $TK_KIND) (i32.mul (global.get $tp) (i32.const 4)))
      )
      (i32.const 1)
    )
    (then
      (local.set $v
        (f64.load
          (i32.add (global.get $TK_NUM) (i32.mul (global.get $tp) (i32.const 8)))
        )
      )
      (global.set $tp (i32.add (global.get $tp) (i32.const 1)))
      (return (call $chk (local.get $v)))
    )
  )
  (if
    (i32.eq
      (i32.load
        (i32.add (global.get $TK_KIND) (i32.mul (global.get $tp) (i32.const 4)))
      )
      (i32.const 4)
    )
    (then
      (global.set $tp (i32.add (global.get $tp) (i32.const 1)))
      (local.set $v (call $parse_add))
      (if (i32.ne (global.get $errc) (i32.const 0)) (then (return (f64.const 0))))
      (if
        (i32.ne
          (i32.load
            (i32.add (global.get $TK_KIND) (i32.mul (global.get $tp) (i32.const 4)))
          )
          (i32.const 5)
        )
        (then (call $fail (i32.const 1)) (return (f64.const 0)))
      )
      (global.set $tp (i32.add (global.get $tp) (i32.const 1)))
      (return (local.get $v))
    )
  )
  (if
    (i32.eq
      (i32.load
        (i32.add (global.get $TK_KIND) (i32.mul (global.get $tp) (i32.const 4)))
      )
      (i32.const 2)
    )
    (then
      (if
        (call $tok_eq (global.get $tp) (i32.const 16464) (i32.const 3))
        (then
          (global.set $tp (i32.add (global.get $tp) (i32.const 1)))
          (return (call $chk (global.get $ans)))
        )
      )
      (if
        (call $tok_eq (global.get $tp) (i32.const 16480) (i32.const 2))
        (then
          (global.set $tp (i32.add (global.get $tp) (i32.const 1)))
          (return (global.get $PI))
        )
      )
      (if
        (call $tok_eq (global.get $tp) (i32.const 16496) (i32.const 1))
        (then
          (global.set $tp (i32.add (global.get $tp) (i32.const 1)))
          (return (global.get $E))
        )
      )
      (if
        (call $tok_eq (global.get $tp) (i32.const 16512) (i32.const 3))
        (then
          (global.set $tp (i32.add (global.get $tp) (i32.const 1)))
          (return (global.get $TAU))
        )
      )
      (if
        (call $tok_eq (global.get $tp) (i32.const 16528) (i32.const 3))
        (then
          (global.set $tp (i32.add (global.get $tp) (i32.const 1)))
          (return (global.get $PHI))
        )
      )
      (local.set $fid (call $func_id (global.get $tp)))
      (if
        (i32.eq (local.get $fid) (i32.const 0))
        (then (call $fail (i32.const 1)) (return (f64.const 0)))
      )
      (global.set $tp (i32.add (global.get $tp) (i32.const 1)))
      (if
        (i32.ne
          (i32.load
            (i32.add (global.get $TK_KIND) (i32.mul (global.get $tp) (i32.const 4)))
          )
          (i32.const 4)
        )
        (then (call $fail (i32.const 1)) (return (f64.const 0)))
      )
      (global.set $tp (i32.add (global.get $tp) (i32.const 1)))
      (local.set $v (call $parse_add))
      (if (i32.ne (global.get $errc) (i32.const 0)) (then (return (f64.const 0))))
      (if
        (i32.ne
          (i32.load
            (i32.add (global.get $TK_KIND) (i32.mul (global.get $tp) (i32.const 4)))
          )
          (i32.const 5)
        )
        (then (call $fail (i32.const 1)) (return (f64.const 0)))
      )
      (global.set $tp (i32.add (global.get $tp) (i32.const 1)))
      (return (call $call_func (local.get $fid) (local.get $v)))
    )
  )
  (call $fail (i32.const 1))
  (f64.const 0)
)

(func $parse_postfix (result f64)
  (local $v f64)
  (local $tk i32)
  (local.set $v (call $parse_primary))
  (block $done
    (loop $lp
      (br_if $done (i32.ne (global.get $errc) (i32.const 0)))
      (local.set $tk
        (i32.load
          (i32.add (global.get $TK_KIND) (i32.mul (global.get $tp) (i32.const 4)))
        )
      )
      (br_if $done
        (i32.and
          (i32.ne (local.get $tk) (i32.const 6))
          (i32.ne (local.get $tk) (i32.const 7))
        )
      )
      (if
        (i32.eq (local.get $tk) (i32.const 6))
        (then (local.set $v (call $factorial (local.get $v))))
        (else (local.set $v (call $chk (f64.div (local.get $v) (f64.const 100)))))
      )
      (global.set $tp (i32.add (global.get $tp) (i32.const 1)))
      (br $lp)
    )
  )
  (local.get $v)
)

(func $parse_power (result f64)
  (local $b f64)
  (local.set $b (call $parse_postfix))
  (if (i32.ne (global.get $errc) (i32.const 0)) (then (return (f64.const 0))))
  (if
    (i32.and
      (i32.eq
        (i32.load
          (i32.add (global.get $TK_KIND) (i32.mul (global.get $tp) (i32.const 4)))
        )
        (i32.const 3)
      )
      (i32.eq (call $tok_byte (global.get $tp)) (i32.const 94))
    )
    (then
      (global.set $tp (i32.add (global.get $tp) (i32.const 1)))
      (local.set $b (call $power (local.get $b) (call $parse_unary)))
    )
  )
  (local.get $b)
)

(func $parse_unary (result f64)
  (local $v f64)
  (local $c i32)
  (if (i32.ne (global.get $errc) (i32.const 0)) (then (return (f64.const 0))))
  (if
    (i32.and
      (i32.eq
        (i32.load
          (i32.add (global.get $TK_KIND) (i32.mul (global.get $tp) (i32.const 4)))
        )
        (i32.const 3)
      )
      (i32.or
        (i32.eq (call $tok_byte (global.get $tp)) (i32.const 43))
        (i32.eq (call $tok_byte (global.get $tp)) (i32.const 45))
      )
    )
    (then
      (local.set $c (call $tok_byte (global.get $tp)))
      (global.set $tp (i32.add (global.get $tp) (i32.const 1)))
      (local.set $v (call $parse_unary))
      (if
        (i32.eq (local.get $c) (i32.const 45))
        (then (return (call $chk (f64.neg (local.get $v)))))
      )
      (return (local.get $v))
    )
  )
  (call $parse_power)
)

(func $parse_mul (result f64)
  (local $v f64)
  (local $rhs f64)
  (local $op i32)
  (local $k i32)
  (local $cb i32)
  (local.set $v (call $parse_unary))
  (block $done
    (loop $lp
      (br_if $done (i32.ne (global.get $errc) (i32.const 0)))
      (local.set $k
        (i32.load
          (i32.add (global.get $TK_KIND) (i32.mul (global.get $tp) (i32.const 4)))
        )
      )
      (local.set $op (i32.const 0))
      (if
        (i32.eq (local.get $k) (i32.const 3))
        (then
          (local.set $cb (call $tok_byte (global.get $tp)))
          (if
            (i32.or
              (i32.eq (local.get $cb) (i32.const 42))
              (i32.eq (local.get $cb) (i32.const 47))
            )
            (then
              (local.set $op
                (select (i32.const 1) (i32.const 2) (i32.eq (local.get $cb) (i32.const 42)))
              )
              (global.set $tp (i32.add (global.get $tp) (i32.const 1)))
            )
          )
        )
      )
      (if
        (i32.and
          (i32.eq (local.get $op) (i32.const 0))
          (i32.eq (local.get $k) (i32.const 2))
        )
        (then
          (if
            (call $tok_eq (global.get $tp) (i32.const 16544) (i32.const 3))
            (then
              (local.set $op (i32.const 3))
              (global.set $tp (i32.add (global.get $tp) (i32.const 1)))
            )
            (else (local.set $op (i32.const 4)))
          )
        )
      )
      (if
        (i32.eq (local.get $op) (i32.const 0))
        (then
          (if
            (i32.eq (local.get $k) (i32.const 4))
            (then (local.set $op (i32.const 4)))
          )
        )
      )
      (br_if $done (i32.eq (local.get $op) (i32.const 0)))
      (local.set $rhs (call $parse_unary))
      (if
        (i32.eq (global.get $errc) (i32.const 0))
        (then
          (block $sw
            (if
              (i32.or
                (i32.eq (local.get $op) (i32.const 1))
                (i32.eq (local.get $op) (i32.const 4))
              )
              (then
                (local.set $v (call $chk (f64.mul (local.get $v) (local.get $rhs))))
                (br $sw)
              )
            )
            (if
              (i32.eq (local.get $op) (i32.const 2))
              (then
                (if
                  (f64.eq (local.get $rhs) (f64.const 0))
                  (then (call $fail (i32.const 2)))
                  (else (local.set $v (call $chk (f64.div (local.get $v) (local.get $rhs)))))
                )
                (br $sw)
              )
            )
            (if
              (i32.eq (local.get $op) (i32.const 3))
              (then (local.set $v (call $fmod (local.get $v) (local.get $rhs))) (br $sw))
            )
          )
        )
      )
      (br $lp)
    )
  )
  (local.get $v)
)

(func $parse_add (result f64)
  (local $v f64)
  (local $rhs f64)
  (local $c i32)
  (local.set $v (call $parse_mul))
  (block $done
    (loop $lp
      (br_if $done (i32.ne (global.get $errc) (i32.const 0)))
      (br_if $done
        (i32.ne
          (i32.load
            (i32.add (global.get $TK_KIND) (i32.mul (global.get $tp) (i32.const 4)))
          )
          (i32.const 3)
        )
      )
      (local.set $c (call $tok_byte (global.get $tp)))
      (br_if $done
        (i32.and
          (i32.ne (local.get $c) (i32.const 43))
          (i32.ne (local.get $c) (i32.const 45))
        )
      )
      (global.set $tp (i32.add (global.get $tp) (i32.const 1)))
      (local.set $rhs (call $parse_mul))
      (if
        (i32.eq (global.get $errc) (i32.const 0))
        (then
          (local.set $v
            (call $chk
              (select
                (f64.add (local.get $v) (local.get $rhs))
                (f64.sub (local.get $v) (local.get $rhs))
                (i32.eq (local.get $c) (i32.const 43))
              )
            )
          )
        )
      )
      (br $lp)
    )
  )
  (local.get $v)
)

(func $eval_slice (param $ptr i32) (param $len i32) (result f64)
  (local $v f64)
  (global.set $ev_ok (i32.const 0))
  (global.set $errc (i32.const 0))
  (call $set_line (local.get $ptr) (local.get $len))
  (call $tokenize (local.get $len))
  (global.set $tp (i32.const 0))
  (local.set $v (f64.const 0))
  (if
    (i32.eq (global.get $errc) (i32.const 0))
    (then
      (if
        (i32.eq
          (i32.load
            (i32.add (global.get $TK_KIND) (i32.mul (i32.const 0) (i32.const 4)))
          )
          (i32.const 0)
        )
        (then (call $fail (i32.const 1)))
        (else
          (local.set $v (call $parse_add))
          (if
            (i32.and
              (i32.eq (global.get $errc) (i32.const 0))
              (i32.ne
                (i32.load
                  (i32.add (global.get $TK_KIND) (i32.mul (global.get $tp) (i32.const 4)))
                )
                (i32.const 0)
              )
            )
            (then (call $fail (i32.const 1)))
          )
          (if
            (i32.eq (global.get $errc) (i32.const 0))
            (then (global.set $ev_ok (i32.const 1)))
          )
        )
      )
    )
  )
  (local.get $v)
)

(func $num_out (param $v f64)
  (if
    (f64.eq (local.get $v) (f64.const 0))
    (then (local.set $v (f64.const 0)))
  )
  (call $num_line (local.get $v))
)

(func $parse_real_arg (param $ptr i32) (param $len i32)
  (local $i i32)
  (local $nd i32)
  (local $je i32)
  (global.set $pr_ok (i32.const 0))
  (local.set $i (i32.const 0))
  (block $t1
    (loop $tl1
      (br_if $t1 (i32.ge_s (local.get $i) (local.get $len)))
      (br_if $t1
        (i32.eqz
          (call $is_sp (i32.load8_u (i32.add (local.get $ptr) (local.get $i))))
        )
      )
      (local.set $i (i32.add (local.get $i) (i32.const 1)))
      (br $tl1)
    )
  )
  (if
    (i32.lt_s (local.get $i) (local.get $len))
    (then
      (if
        (i32.or
          (i32.eq
            (i32.load8_u (i32.add (local.get $ptr) (local.get $i)))
            (i32.const 43)
          )
          (i32.eq
            (i32.load8_u (i32.add (local.get $ptr) (local.get $i)))
            (i32.const 45)
          )
        )
        (then (local.set $i (i32.add (local.get $i) (i32.const 1))))
      )
    )
  )
  (local.set $nd (i32.const 0))
  (block $d1
    (loop $dl1
      (br_if $d1 (i32.ge_s (local.get $i) (local.get $len)))
      (br_if $d1
        (i32.eqz
          (call $is_dig (i32.load8_u (i32.add (local.get $ptr) (local.get $i))))
        )
      )
      (local.set $nd (i32.add (local.get $nd) (i32.const 1)))
      (local.set $i (i32.add (local.get $i) (i32.const 1)))
      (br $dl1)
    )
  )
  (if
    (i32.and
      (i32.lt_s (local.get $i) (local.get $len))
      (i32.eq
        (i32.load8_u (i32.add (local.get $ptr) (local.get $i)))
        (i32.const 46)
      )
    )
    (then
      (local.set $i (i32.add (local.get $i) (i32.const 1)))
      (block $d2
        (loop $dl2
          (br_if $d2 (i32.ge_s (local.get $i) (local.get $len)))
          (br_if $d2
            (i32.eqz
              (call $is_dig (i32.load8_u (i32.add (local.get $ptr) (local.get $i))))
            )
          )
          (local.set $nd (i32.add (local.get $nd) (i32.const 1)))
          (local.set $i (i32.add (local.get $i) (i32.const 1)))
          (br $dl2)
        )
      )
    )
  )
  (if (i32.eq (local.get $nd) (i32.const 0)) (then (return)))
  (if
    (i32.and
      (i32.lt_s (local.get $i) (local.get $len))
      (i32.or
        (i32.eq
          (i32.load8_u (i32.add (local.get $ptr) (local.get $i)))
          (i32.const 101)
        )
        (i32.eq
          (i32.load8_u (i32.add (local.get $ptr) (local.get $i)))
          (i32.const 69)
        )
      )
    )
    (then
      (local.set $i (i32.add (local.get $i) (i32.const 1)))
      (if
        (i32.and
          (i32.lt_s (local.get $i) (local.get $len))
          (i32.or
            (i32.eq
              (i32.load8_u (i32.add (local.get $ptr) (local.get $i)))
              (i32.const 43)
            )
            (i32.eq
              (i32.load8_u (i32.add (local.get $ptr) (local.get $i)))
              (i32.const 45)
            )
          )
        )
        (then (local.set $i (i32.add (local.get $i) (i32.const 1))))
      )
      (local.set $je (local.get $i))
      (block $d3
        (loop $dl3
          (br_if $d3 (i32.ge_s (local.get $i) (local.get $len)))
          (br_if $d3
            (i32.eqz
              (call $is_dig (i32.load8_u (i32.add (local.get $ptr) (local.get $i))))
            )
          )
          (local.set $i (i32.add (local.get $i) (i32.const 1)))
          (br $dl3)
        )
      )
      (if (i32.eq (local.get $i) (local.get $je)) (then (return)))
    )
  )
  (block $t2
    (loop $tl2
      (br_if $t2 (i32.ge_s (local.get $i) (local.get $len)))
      (br_if $t2
        (i32.eqz
          (call $is_sp (i32.load8_u (i32.add (local.get $ptr) (local.get $i))))
        )
      )
      (local.set $i (i32.add (local.get $i) (i32.const 1)))
      (br $tl2)
    )
  )
  (if (i32.lt_s (local.get $i) (local.get $len)) (then (return)))
  (global.set $pr_ok (i32.const 1))
  (global.set $pr_val (call $parse_f64 (local.get $ptr) (local.get $len)))
)

(func $word_lc_eq (param $ptr i32) (param $wlen i32) (param $addr i32) (param $alen i32) (result i32)
  (local $j i32)
  (local $ch i32)
  (if
    (i32.ne (local.get $wlen) (local.get $alen))
    (then (return (i32.const 0)))
  )
  (local.set $j (i32.const 0))
  (block $done
    (loop $lp
      (br_if $done (i32.ge_s (local.get $j) (local.get $wlen)))
      (local.set $ch (i32.load8_u (i32.add (local.get $ptr) (local.get $j))))
      (if
        (i32.and
          (i32.ge_u (local.get $ch) (i32.const 65))
          (i32.le_u (local.get $ch) (i32.const 90))
        )
        (then (local.set $ch (i32.add (local.get $ch) (i32.const 32))))
      )
      (if
        (i32.ne
          (local.get $ch)
          (i32.load8_u (i32.add (local.get $addr) (local.get $j)))
        )
        (then (return (i32.const 0)))
      )
      (local.set $j (i32.add (local.get $j) (i32.const 1)))
      (br $lp)
    )
  )
  (i32.const 1)
)

(func $directive (param $ptr i32) (param $len i32)
  (local $i i32)
  (local $vs i32)
  (local $ve i32)
  (local $n i32)
  (local $wlen i32)
  (local.set $n (local.get $len))
  (local.set $i (i32.const 0))
  (block $a1
    (loop $a1l
      (br_if $a1 (i32.ge_s (local.get $i) (local.get $n)))
      (br_if $a1
        (i32.eqz
          (call $is_sp (i32.load8_u (i32.add (local.get $ptr) (local.get $i))))
        )
      )
      (local.set $i (i32.add (local.get $i) (i32.const 1)))
      (br $a1l)
    )
  )
  (local.set $ptr (i32.add (local.get $ptr) (local.get $i)))
  (local.set $n (i32.sub (local.get $n) (local.get $i)))
  (local.set $wlen (i32.const 0))
  (block $w1
    (loop $w1l
      (br_if $w1 (i32.ge_s (local.get $wlen) (local.get $n)))
      (br_if $w1
        (call $is_sp (i32.load8_u (i32.add (local.get $ptr) (local.get $wlen))))
      )
      (local.set $wlen (i32.add (local.get $wlen) (i32.const 1)))
      (br $w1l)
    )
  )
  (if
    (call $word_lc_eq
      (local.get $ptr)
      (local.get $wlen)
      (i32.const 16560)
      (i32.const 4)
    )
    (then (global.set $deg (i32.const 1)) (return))
  )
  (if
    (call $word_lc_eq
      (local.get $ptr)
      (local.get $wlen)
      (i32.const 16576)
      (i32.const 4)
    )
    (then (global.set $deg (i32.const 0)) (return))
  )
  (if
    (call $word_lc_eq
      (local.get $ptr)
      (local.get $wlen)
      (i32.const 16592)
      (i32.const 4)
    )
    (then
      (local.set $vs (local.get $wlen))
      (block $s1
        (loop $s1l
          (br_if $s1 (i32.ge_s (local.get $vs) (local.get $n)))
          (br_if $s1
            (i32.eqz
              (call $is_sp (i32.load8_u (i32.add (local.get $ptr) (local.get $vs))))
            )
          )
          (local.set $vs (i32.add (local.get $vs) (i32.const 1)))
          (br $s1l)
        )
      )
      (local.set $ve (local.get $vs))
      (block $e1
        (loop $e1l
          (br_if $e1 (i32.ge_s (local.get $ve) (local.get $n)))
          (br_if $e1
            (call $is_sp (i32.load8_u (i32.add (local.get $ptr) (local.get $ve))))
          )
          (local.set $ve (i32.add (local.get $ve) (i32.const 1)))
          (br $e1l)
        )
      )
      (if
        (i32.lt_s (local.get $vs) (local.get $ve))
        (then
          (call $parse_real_arg
            (i32.add (local.get $ptr) (local.get $vs))
            (i32.sub (local.get $ve) (local.get $vs))
          )
          (if (global.get $pr_ok) (then (global.set $ans (global.get $pr_val))))
        )
      )
    )
  )
)

(func $run_stdin_inner (param $nbytes i32)
  (local $pos i32)
  (local $end i32)
  (local $ta i32)
  (local $tb i32)
  (local $done i32)
  (local $v f64)
  (local.set $pos (i32.const 0))
  (local.set $done (i32.const 0))
  (block $outer
    (loop $oline
      (br_if $outer
        (i32.or (local.get $done) (i32.ge_s (local.get $pos) (local.get $nbytes)))
      )
      (local.set $end (local.get $pos))
      (block $le
        (loop $lle
          (br_if $le (i32.ge_s (local.get $end) (local.get $nbytes)))
          (br_if $le
            (i32.eq
              (i32.load8_u (i32.add (global.get $IN_BUF) (local.get $end)))
              (i32.const 10)
            )
          )
          (local.set $end (i32.add (local.get $end) (i32.const 1)))
          (br $lle)
        )
      )
      (local.set $ta (local.get $pos))
      (local.set $tb (local.get $end))
      (block $t1
        (loop $t1l
          (br_if $t1 (i32.ge_s (local.get $ta) (local.get $tb)))
          (br_if $t1
            (i32.eqz
              (call $is_sp (i32.load8_u (i32.add (global.get $IN_BUF) (local.get $ta))))
            )
          )
          (local.set $ta (i32.add (local.get $ta) (i32.const 1)))
          (br $t1l)
        )
      )
      (block $t2
        (loop $t2l
          (br_if $t2 (i32.le_s (local.get $tb) (local.get $ta)))
          (br_if $t2
            (i32.eqz
              (call $is_sp
                (i32.load8_u
                  (i32.add (global.get $IN_BUF) (i32.sub (local.get $tb) (i32.const 1)))
                )
              )
            )
          )
          (local.set $tb (i32.sub (local.get $tb) (i32.const 1)))
          (br $t2l)
        )
      )
      (if
        (i32.ge_s (local.get $ta) (local.get $tb))
        (then (local.set $done (i32.const 1)))
        (else
          (if
            (i32.eq
              (i32.load8_u (i32.add (global.get $IN_BUF) (local.get $ta)))
              (i32.const 35)
            )
            (then
              (call $directive
                (i32.add (global.get $IN_BUF) (local.get $ta))
                (i32.sub (local.get $tb) (local.get $ta))
              )
            )
            (else
              (local.set $v
                (call $eval_slice
                  (i32.add (global.get $IN_BUF) (local.get $ta))
                  (i32.sub (local.get $tb) (local.get $ta))
                )
              )
              (if
                (global.get $ev_ok)
                (then (global.set $ans (local.get $v)) (call $num_out (local.get $v)))
                (else (call $emit_err (global.get $errc) (i32.const 0)))
              )
            )
          )
        )
      )
      (local.set $pos (i32.add (local.get $end) (i32.const 1)))
      (br $oline)
    )
  )
)

(func $arg_eq (param $idx i32) (param $addr i32) (param $alen i32) (result i32)
  (call $bytes_eq
    (i32.load
      (i32.add (global.get $ARG_START) (i32.mul (local.get $idx) (i32.const 4)))
    )
    (i32.load
      (i32.add (global.get $ARG_LEN) (i32.mul (local.get $idx) (i32.const 4)))
    )
    (local.get $addr)
    (local.get $alen)
  )
)

(func (export "run_stdin") (param $nbytes i32)
  (global.set $deg (i32.const 0))
  (global.set $ans (f64.const 0))
  (call $run_stdin_inner (local.get $nbytes))
)

(func (export "run_cli") (param $nbytes i32) (result i32)
  (local $pos i32)
  (local $end i32)
  (local $i i32)
  (local $nargs i32)
  (local $expr_len i32)
  (local $seen i32)
  (local $av f64)
  (global.set $deg (i32.const 0))
  (global.set $ans (f64.const 0))
  (local.set $nargs (i32.const 0))
  (local.set $pos (i32.const 0))
  (block $split_done
    (loop $sp
      (br_if $split_done (i32.gt_s (local.get $pos) (local.get $nbytes)))
      (local.set $end (local.get $pos))
      (block $fl
        (loop $fll
          (br_if $fl (i32.ge_s (local.get $end) (local.get $nbytes)))
          (br_if $fl
            (i32.eq
              (i32.load8_u (i32.add (global.get $IN_BUF) (local.get $end)))
              (i32.const 10)
            )
          )
          (local.set $end (i32.add (local.get $end) (i32.const 1)))
          (br $fll)
        )
      )
      (if
        (i32.ge_s (local.get $nargs) (i32.const 256))
        (then (return (i32.const 1)))
      )
      (i32.store
        (i32.add (global.get $ARG_START) (i32.mul (local.get $nargs) (i32.const 4)))
        (i32.add (global.get $IN_BUF) (local.get $pos))
      )
      (i32.store
        (i32.add (global.get $ARG_LEN) (i32.mul (local.get $nargs) (i32.const 4)))
        (i32.sub (local.get $end) (local.get $pos))
      )
      (local.set $nargs (i32.add (local.get $nargs) (i32.const 1)))
      (local.set $pos (i32.add (local.get $end) (i32.const 1)))
      (br $sp)
    )
  )
  (local.set $seen (i32.const 0))
  (local.set $expr_len (i32.const 0))
  (local.set $i (i32.const 0))
  (block $flags_done
    (loop $fl
      (br_if $flags_done (i32.ge_s (local.get $i) (local.get $nargs)))
      (block $nextarg
        (if
          (call $arg_eq (local.get $i) (i32.const 16960) (i32.const 5))
          (then (global.set $deg (i32.const 1)) (br $nextarg))
        )
        (if
          (call $arg_eq (local.get $i) (i32.const 16976) (i32.const 5))
          (then (global.set $deg (i32.const 0)) (br $nextarg))
        )
        (if
          (call $arg_eq (local.get $i) (i32.const 16992) (i32.const 5))
          (then
            (if
              (i32.ge_s (i32.add (local.get $i) (i32.const 1)) (local.get $nargs))
              (then (call $emit_err (i32.const 1) (i32.const 1)) (return (i32.const 1)))
            )
            (local.set $i (i32.add (local.get $i) (i32.const 1)))
            (call $parse_real_arg
              (i32.load
                (i32.add (global.get $ARG_START) (i32.mul (local.get $i) (i32.const 4)))
              )
              (i32.load
                (i32.add (global.get $ARG_LEN) (i32.mul (local.get $i) (i32.const 4)))
              )
            )
            (if
              (i32.eqz (global.get $pr_ok))
              (then (call $emit_err (i32.const 1) (i32.const 1)) (return (i32.const 1)))
            )
            (global.set $ans (global.get $pr_val))
            (br $nextarg)
          )
        )
        (if
          (i32.or
            (call $arg_eq (local.get $i) (i32.const 17008) (i32.const 6))
            (call $arg_eq (local.get $i) (i32.const 17024) (i32.const 2))
          )
          (then
            (call $put (i32.const 17040) (i32.const 43) (i32.const 0))
            (return (i32.const 0))
          )
        )
        (if
          (local.get $seen)
          (then
            (i32.store8
              (i32.add (global.get $EXPR_BUF) (local.get $expr_len))
              (i32.const 32)
            )
            (local.set $expr_len (i32.add (local.get $expr_len) (i32.const 1)))
          )
        )
        (local.set $pos (i32.const 0))
        (local.set $end
          (i32.load
            (i32.add (global.get $ARG_LEN) (i32.mul (local.get $i) (i32.const 4)))
          )
        )
        (block $cpl
          (loop $cpll
            (br_if $cpl (i32.ge_s (local.get $pos) (local.get $end)))
            (i32.store8
              (i32.add (global.get $EXPR_BUF) (local.get $expr_len))
              (i32.load8_u
                (i32.add
                  (i32.load
                    (i32.add (global.get $ARG_START) (i32.mul (local.get $i) (i32.const 4)))
                  )
                  (local.get $pos)
                )
              )
            )
            (local.set $expr_len (i32.add (local.get $expr_len) (i32.const 1)))
            (local.set $pos (i32.add (local.get $pos) (i32.const 1)))
            (br $cpll)
          )
        )
        (local.set $seen (i32.const 1))
      )
      (local.set $i (i32.add (local.get $i) (i32.const 1)))
      (br $fl)
    )
  )
  (if
    (i32.eqz (local.get $seen))
    (then (call $run_stdin_inner (i32.const 0)) (return (i32.const 0)))
  )
  (local.set $av
    (call $eval_slice (global.get $EXPR_BUF) (local.get $expr_len))
  )
  (if
    (i32.eqz (global.get $ev_ok))
    (then
      (call $emit_err (global.get $errc) (i32.const 1))
      (return (i32.const 1))
    )
  )
  (call $num_out (local.get $av))
  (i32.const 0)
)
)
