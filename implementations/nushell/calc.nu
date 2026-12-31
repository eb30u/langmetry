def is-digit [character] {
  (($character >= "0") and ($character <= "9"))
}

def is-alpha-start [character] {
  ((($character >= "a") and ($character <= "z")) or (($character >= "A") and ($character <= "Z")) or ($character == "_"))
}

def is-ident-cont [character] {
  ((is-alpha-start $character) or (is-digit $character))
}

def is-ascii-whitespace [character] {
  ($character in [" " "\t" "\n" "\r" "\u{000b}" "\u{000c}"])
}

def chars-slice [chars, start_index, end_index] {
  ($chars | skip $start_index | take ($end_index - $start_index) | str join "")
}

def trim-ascii [text] {
  let chars = ($text | split chars)
  let char_count = ($chars | length)
  mut start_index = 0
  while (($start_index < $char_count) and (is-ascii-whitespace ($chars | get $start_index))) {
    $start_index = $start_index + 1
  }
  mut end_index = $char_count
  while (($end_index > $start_index) and (is-ascii-whitespace ($chars | get ($end_index - 1)))) {
    $end_index = $end_index - 1
  }
  if $start_index >= $end_index {
    ""
  } else {
    chars-slice $chars $start_index $end_index
  }
}

def normalize-number [text] {
  let original_chars = ($text | split chars)
  let original_count = ($original_chars | length)
  mut normalized = $text
  if (($original_count > 0) and (($original_chars | get 0) == ".")) {
    $normalized = "0" + $normalized
  }
  let chars = ($normalized | split chars)
  let char_count = ($chars | length)
  mut output = []
  mut index = 0
  while $index < $char_count {
    let character = ($chars | get $index)
    $output = ($output | append $character)
    if $character == "." {
      let next_character = if (($index + 1) < $char_count) {
        ($chars | get ($index + 1))
      } else {
        ""
      }
      if ($next_character == "") or ($next_character in ["e" "E"]) {
        $output = ($output | append "0")
      }
    }
    $index = $index + 1
  }
  ($output | str join "")
}

def is-finite [value] {
  let limit = 1.7976931348623157e308
  (($value == $value) and ($value <= $limit) and ($value >= (0.0 - $limit)))
}

def number-token-value [text] {
  let normalized = (normalize-number $text)
  let parsed = (try { ({ok: true, value: ($normalized | into float)}) } catch { ({ok: false, value: 0.0}) })
  if ($parsed.ok == false) {
    {ok: false, value: 0.0, error: "overflow"}
  } else if (is-finite $parsed.value) {
    {ok: true, value: $parsed.value, error: ""}
  } else {
    {ok: false, value: 0.0, error: "overflow"}
  }
}

def classify-ident [text] {
  if ($text in ["pi" "e" "tau" "phi" "ans"]) {
    "constant"
  } else if ($text in ["sqrt" "cbrt" "abs" "ln" "log" "log2" "exp" "sin" "cos" "tan" "asin" "acos" "atan" "sinh" "cosh" "tanh" "asinh" "acosh" "atanh" "floor" "ceil" "round"]) {
    "function"
  } else if $text == "mod" {
    "mod"
  } else {
    "unknown"
  }
}

def tokenize [source] {
  let chars = ($source | split chars)
  let char_count = ($chars | length)
  mut index = 0
  mut tokens = []
  mut failed = false
  while (($index < $char_count) and ($failed == false)) {
    let character = ($chars | get $index)
    if (is-ascii-whitespace $character) {
      $index = $index + 1
    } else if ((is-digit $character) or (($character == ".") and (($index + 1) < $char_count) and (is-digit ($chars | get ($index + 1))))) {
      let start_index = $index
      mut cursor = $index
      if $character == "." {
        $cursor = $cursor + 1
        while (($cursor < $char_count) and (is-digit ($chars | get $cursor))) {
          $cursor = $cursor + 1
        }
      } else {
        while (($cursor < $char_count) and (is-digit ($chars | get $cursor))) {
          $cursor = $cursor + 1
        }
        if (($cursor < $char_count) and (($chars | get $cursor) == ".")) {
          $cursor = $cursor + 1
          while (($cursor < $char_count) and (is-digit ($chars | get $cursor))) {
            $cursor = $cursor + 1
          }
        }
      }
      if (($cursor < $char_count) and ((($chars | get $cursor) == "e") or (($chars | get $cursor) == "E"))) {
        mut exponent_cursor = $cursor + 1
        if (($exponent_cursor < $char_count) and ((($chars | get $exponent_cursor) == "+") or (($chars | get $exponent_cursor) == "-"))) {
          $exponent_cursor = $exponent_cursor + 1
        }
        if (($exponent_cursor < $char_count) and (is-digit ($chars | get $exponent_cursor))) {
          $cursor = $exponent_cursor + 1
          while (($cursor < $char_count) and (is-digit ($chars | get $cursor))) {
            $cursor = $cursor + 1
          }
        }
      }
      let text = (chars-slice $chars $start_index $cursor)
      $tokens = ($tokens | append ({kind: "number", text: $text}))
      $index = $cursor
    } else if (is-alpha-start $character) {
      let start_index = $index
      mut cursor = $index + 1
      while (($cursor < $char_count) and (is-ident-cont ($chars | get $cursor))) {
        $cursor = $cursor + 1
      }
      let text = (chars-slice $chars $start_index $cursor)
      let token_kind = (classify-ident $text)
      if $token_kind == "unknown" {
        $failed = true
      } else {
        $tokens = ($tokens | append ({kind: $token_kind, text: $text}))
        $index = $cursor
      }
    } else if ($character in ["+" "-" "*" "/" "^" "!" "%" "(" ")"]) {
      let token_kind = if $character == "+" {
        "plus"
      } else if $character == "-" {
        "minus"
      } else if $character == "*" {
        "star"
      } else if $character == "/" {
        "slash"
      } else if $character == "^" {
        "caret"
      } else if $character == "!" {
        "bang"
      } else if $character == "%" {
        "percent"
      } else if $character == "(" {
        "lparen"
      } else {
        "rparen"
      }
      $tokens = ($tokens | append ({kind: $token_kind, text: $character}))
      $index = $index + 1
    } else {
      $failed = true
    }
  }
  if $failed {
    {ok: false, tokens: []}
  } else {
    $tokens = ($tokens | append ({kind: "eof", text: ""}))
    {ok: true, tokens: $tokens}
  }
}

def parse-expr [tokens, start_pos, min_bp] {
  let token = ($tokens | get $start_pos)
  mut left = if (($token.kind == "plus") or ($token.kind == "minus")) {
    let operator_name = if $token.kind == "minus" { "-" } else { "+" }
    let inner = (parse-expr $tokens ($start_pos + 1) 25)
    if $inner.ok {
      {ok: true, node: {type: "unary", op: $operator_name, expr: $inner.node}, pos: $inner.pos, error: ""}
    } else {
      $inner
    }
  } else if $token.kind == "number" {
    let number_result = (number-token-value $token.text)
    if $number_result.ok {
      {ok: true, node: {type: "number", value: $number_result.value}, pos: ($start_pos + 1), error: ""}
    } else {
      {ok: false, node: null, pos: $start_pos, error: $number_result.error}
    }
  } else if $token.kind == "constant" {
    {ok: true, node: {type: "constant", name: $token.text}, pos: ($start_pos + 1), error: ""}
  } else if $token.kind == "function" {
    let lparen_token = ($tokens | get ($start_pos + 1))
    if $lparen_token.kind == "lparen" {
      let arg_result = (parse-expr $tokens ($start_pos + 2) 0)
      if $arg_result.ok {
        let close_token = ($tokens | get $arg_result.pos)
        if $close_token.kind == "rparen" {
          {ok: true, node: {type: "call", name: $token.text, arg: $arg_result.node}, pos: ($arg_result.pos + 1), error: ""}
        } else {
          {ok: false, node: null, pos: $arg_result.pos, error: "syntax"}
        }
      } else {
        $arg_result
      }
    } else {
      {ok: false, node: null, pos: ($start_pos + 1), error: "syntax"}
    }
  } else if $token.kind == "lparen" {
    let inner = (parse-expr $tokens ($start_pos + 1) 0)
    if $inner.ok {
      let close_token = ($tokens | get $inner.pos)
      if $close_token.kind == "rparen" {
        {ok: true, node: $inner.node, pos: ($inner.pos + 1), error: ""}
      } else {
        {ok: false, node: null, pos: $inner.pos, error: "syntax"}
      }
    } else {
      $inner
    }
  } else {
    {ok: false, node: null, pos: $start_pos, error: "syntax"}
  }
  mut keep_going = $left.ok
  while $keep_going {
    let next_token = ($tokens | get $left.pos)
    if ((($next_token.kind == "bang") or ($next_token.kind == "percent")) and (40 > $min_bp)) {
      let operator_name = if $next_token.kind == "bang" { "!" } else { "%" }
      $left = {ok: true, node: {type: "postfix", op: $operator_name, expr: $left.node}, pos: ($left.pos + 1), error: ""}
    } else if (($next_token.kind == "caret") and (30 > $min_bp)) {
      let right = (parse-expr $tokens ($left.pos + 1) 29)
      if $right.ok {
        $left = {ok: true, node: {type: "binary", op: "^", left: $left.node, right: $right.node}, pos: $right.pos, error: ""}
      } else {
        $left = $right
        break
      }
    } else if (($next_token.kind in ["star" "slash" "mod" "constant" "function" "lparen"]) and (20 > $min_bp)) {
      let implicit = ($next_token.kind in ["constant" "function" "lparen"])
      let operator_name = if $implicit {
        "*"
      } else if $next_token.kind == "star" {
        "*"
      } else if $next_token.kind == "slash" {
        "/"
      } else {
        "mod"
      }
      let right_start = if $implicit { $left.pos } else { $left.pos + 1 }
      let right = (parse-expr $tokens $right_start 20)
      if $right.ok {
        $left = {ok: true, node: {type: "binary", op: $operator_name, left: $left.node, right: $right.node}, pos: $right.pos, error: ""}
      } else {
        $left = $right
        break
      }
    } else if (($next_token.kind in ["plus" "minus"]) and (10 > $min_bp)) {
      let operator_name = if $next_token.kind == "plus" { "+" } else { "-" }
      let right = (parse-expr $tokens ($left.pos + 1) 10)
      if $right.ok {
        $left = {ok: true, node: {type: "binary", op: $operator_name, left: $left.node, right: $right.node}, pos: $right.pos, error: ""}
      } else {
        $left = $right
        break
      }
    } else {
      break
    }
  }
  $left
}

def parse-whole-expression [source] {
  let token_result = (tokenize $source)
  if $token_result.ok {
    let parsed = (parse-expr $token_result.tokens 0 0)
    if $parsed.ok {
      let end_token = ($token_result.tokens | get $parsed.pos)
      if $end_token.kind == "eof" {
        $parsed
      } else {
        {ok: false, node: null, pos: $parsed.pos, error: "syntax"}
      }
    } else {
      $parsed
    }
  } else {
    {ok: false, node: null, pos: 0, error: "syntax"}
  }
}

def ok-value [result_value] {
  {ok: true, value: $result_value, error: ""}
}

def fail-value [error_name] {
  {ok: false, value: 0.0, error: $error_name}
}

def floor-value [input_value] {
  if (($input_value >= 4503599627370496.0) or ($input_value <= -4503599627370496.0)) {
    $input_value
  } else {
    ($input_value | math floor | into float)
  }
}

def ceil-value [input_value] {
  if (($input_value >= 4503599627370496.0) or ($input_value <= -4503599627370496.0)) {
    $input_value
  } else {
    ($input_value | math ceil | into float)
  }
}

def abs-value [input_value] {
  ($input_value | math abs | into float)
}

def round-value [input_value] {
  if $input_value >= 0.0 {
    let floored = (floor-value $input_value)
    if ($input_value - $floored) >= 0.5 {
      $floored + 1.0
    } else {
      $floored
    }
  } else {
    let ceiled = (ceil-value $input_value)
    if ($input_value - $ceiled) <= (0.0 - 0.5) {
      $ceiled - 1.0
    } else {
      $ceiled
    }
  }
}

def checked-number [result] {
  if $result.ok {
    if (is-finite $result.value) {
      ok-value $result.value
    } else {
      fail-value "overflow"
    }
  } else {
    fail-value "overflow"
  }
}

def checked-function [result] {
  if $result.ok {
    if (is-finite $result.value) {
      ok-value $result.value
    } else {
      fail-value "overflow"
    }
  } else {
    fail-value "domain"
  }
}

def exp-value [input_value] {
  if $input_value > 709.782712893384 {
    fail-value "overflow"
  } else if $input_value < -745.1332191019411 {
    ok-value 0.0
  } else {
    let result = (try { ({ok: true, value: ($input_value | math exp | into float)}) } catch { ({ok: false, value: 0.0}) })
    checked-number $result
  }
}

def ln-value [input_value] {
  if $input_value <= 0.0 {
    fail-value "domain"
  } else {
    let result = (try { ({ok: true, value: ($input_value | math ln | into float)}) } catch { ({ok: false, value: 0.0}) })
    checked-function $result
  }
}

def log10-value [input_value] {
  if $input_value <= 0.0 {
    fail-value "domain"
  } else {
    let result = (try { ({ok: true, value: ($input_value | math log 10 | into float)}) } catch { ({ok: false, value: 0.0}) })
    checked-function $result
  }
}

def log2-value [input_value] {
  if $input_value <= 0.0 {
    fail-value "domain"
  } else {
    let result = (try { ({ok: true, value: ($input_value | math log 2 | into float)}) } catch { ({ok: false, value: 0.0}) })
    checked-function $result
  }
}

def sqrt-value [input_value] {
  if $input_value < 0.0 {
    fail-value "domain"
  } else {
    let result = (try { ({ok: true, value: ($input_value | math sqrt | into float)}) } catch { ({ok: false, value: 0.0}) })
    checked-function $result
  }
}

def cbrt-value [input_value] {
  if $input_value == 0.0 {
    ok-value 0.0
  } else {
    let is_negative = ($input_value < 0.0)
    let magnitude = (abs-value $input_value)
    let initial = ($magnitude ** 0.3333333333333333)
    let cube_root = if (($magnitude > 1e-300) and ($magnitude < 1e300)) {
      mut current = $initial
      mut iteration = 0
      while $iteration < 5 {
        $current = (((2.0 * $current) + ($magnitude / ($current * $current))) / 3.0)
        $iteration = $iteration + 1
      }
      $current
    } else {
      $initial
    }
    let signed = if $is_negative { (0.0 - $cube_root) } else { $cube_root }
    if (is-finite $signed) {
      ok-value $signed
    } else {
      fail-value "overflow"
    }
  }
}

def atan-series [argument] {
  let square = $argument * $argument
  mut term = $argument
  mut total = $argument
  mut term_index = 1
  while $term_index < 30 {
    $term = (0.0 - $term) * $square
    $total = $total + ($term / (2.0 * $term_index + 1.0))
    $term_index = $term_index + 1
  }
  $total
}

def atan-unit [argument] {
  if $argument > 0.41421356237309503 {
    (3.141592653589793 / 4.0) + (atan-series (($argument - 1.0) / ($argument + 1.0)))
  } else {
    atan-series $argument
  }
}

def atan-positive [argument] {
  if $argument > 1.0 {
    (3.141592653589793 / 2.0) - (atan-unit (1.0 / $argument))
  } else {
    atan-unit $argument
  }
}

def atan-core [argument] {
  let magnitude = (abs-value $argument)
  let value = (atan-positive $magnitude)
  if $argument < 0.0 {
    0.0 - $value
  } else {
    $value
  }
}

def atan2-value [y_value, x_value] {
  if $x_value > 0.0 {
    (atan-core ($y_value / $x_value))
  } else if $x_value < 0.0 {
    if $y_value >= 0.0 {
      (atan-core ($y_value / $x_value)) + 3.141592653589793
    } else {
      (atan-core ($y_value / $x_value)) - 3.141592653589793
    }
  } else if $y_value > 0.0 {
    3.141592653589793 / 2.0
  } else if $y_value < 0.0 {
    0.0 - (3.141592653589793 / 2.0)
  } else {
    0.0
  }
}

def degree-quadrant [angle] {
  let ratio = $angle / 90.0
  let floored = (floor-value $ratio)
  if (($ratio == $floored) and ((abs-value $ratio) <= 1e12)) {
    let quadrant = $ratio - (4.0 * (floor-value ($ratio / 4.0)))
    {exact: true, quadrant: $quadrant}
  } else {
    {exact: false, quadrant: 0.0}
  }
}

def is-tan-singular-rad [angle] {
  let half_pi = 3.141592653589793 / 2.0
  let ratio = $angle / $half_pi
  let nearest = (round-value $ratio)
  let difference = (abs-value ($ratio - $nearest))
  if (((abs-value $nearest) <= 1e12) and ($difference < 1e-14)) {
    let parity = $nearest - (2.0 * (floor-value ($nearest / 2.0)))
    $parity == 1.0
  } else {
    false
  }
}

def sin-value [input_value, use_degrees] {
  if $use_degrees {
    let quadrant_info = (degree-quadrant $input_value)
    if $quadrant_info.exact {
      if $quadrant_info.quadrant == 1.0 {
        ok-value 1.0
      } else if $quadrant_info.quadrant == 3.0 {
        ok-value (0.0 - 1.0)
      } else {
        ok-value 0.0
      }
    } else {
      let radians = ($input_value * (3.141592653589793 / 180.0))
      let result = (try { ({ok: true, value: ($radians | math sin | into float)}) } catch { ({ok: false, value: 0.0}) })
      checked-function $result
    }
  } else {
    let result = (try { ({ok: true, value: ($input_value | math sin | into float)}) } catch { ({ok: false, value: 0.0}) })
    checked-function $result
  }
}

def cos-value [input_value, use_degrees] {
  if $use_degrees {
    let quadrant_info = (degree-quadrant $input_value)
    if $quadrant_info.exact {
      if $quadrant_info.quadrant == 0.0 {
        ok-value 1.0
      } else if $quadrant_info.quadrant == 2.0 {
        ok-value (0.0 - 1.0)
      } else {
        ok-value 0.0
      }
    } else {
      let radians = ($input_value * (3.141592653589793 / 180.0))
      let result = (try { ({ok: true, value: ($radians | math cos | into float)}) } catch { ({ok: false, value: 0.0}) })
      checked-function $result
    }
  } else {
    let result = (try { ({ok: true, value: ($input_value | math cos | into float)}) } catch { ({ok: false, value: 0.0}) })
    checked-function $result
  }
}

def tan-value [input_value, use_degrees] {
  if $use_degrees {
    let quadrant_info = (degree-quadrant $input_value)
    if $quadrant_info.exact {
      if ($quadrant_info.quadrant == 1.0) or ($quadrant_info.quadrant == 3.0) {
        fail-value "domain"
      } else {
        ok-value 0.0
      }
    } else {
      let radians = ($input_value * (3.141592653589793 / 180.0))
      let result = (try { ({ok: true, value: ($radians | math tan | into float)}) } catch { ({ok: false, value: 0.0}) })
      checked-function $result
    }
  } else if (is-tan-singular-rad $input_value) {
    fail-value "domain"
  } else {
    let result = (try { ({ok: true, value: ($input_value | math tan | into float)}) } catch { ({ok: false, value: 0.0}) })
    checked-function $result
  }
}

def asin-value [input_value, use_degrees] {
  if (($input_value < -1.0) or ($input_value > 1.0)) {
    fail-value "domain"
  } else if ($use_degrees and ($input_value == 1.0)) {
    ok-value 90.0
  } else if ($use_degrees and ($input_value == -1.0)) {
    ok-value (0.0 - 90.0)
  } else if ($use_degrees and ($input_value == 0.0)) {
    ok-value 0.0
  } else {
    let y_result = (try { ({ok: true, value: ((((1.0 - $input_value) * (1.0 + $input_value)) | math sqrt | into float))}) } catch { ({ok: false, value: 0.0}) })
    if $y_result.ok {
      let radians = (atan2-value $input_value $y_result.value)
      let output = if $use_degrees { $radians * (180.0 / 3.141592653589793) } else { $radians }
      if (is-finite $output) {
        ok-value $output
      } else {
        fail-value "overflow"
      }
    } else {
      fail-value "domain"
    }
  }
}

def acos-value [input_value, use_degrees] {
  if (($input_value < -1.0) or ($input_value > 1.0)) {
    fail-value "domain"
  } else if ($use_degrees and ($input_value == 1.0)) {
    ok-value 0.0
  } else if ($use_degrees and ($input_value == 0.0)) {
    ok-value 90.0
  } else if ($use_degrees and ($input_value == -1.0)) {
    ok-value 180.0
  } else {
    let y_result = (try { ({ok: true, value: ((((1.0 - $input_value) * (1.0 + $input_value)) | math sqrt | into float))}) } catch { ({ok: false, value: 0.0}) })
    if $y_result.ok {
      let radians = (atan2-value $y_result.value $input_value)
      let output = if $use_degrees { $radians * (180.0 / 3.141592653589793) } else { $radians }
      if (is-finite $output) {
        ok-value $output
      } else {
        fail-value "overflow"
      }
    } else {
      fail-value "domain"
    }
  }
}

def atan-value [input_value, use_degrees] {
  if ($use_degrees and ($input_value == 1.0)) {
    ok-value 45.0
  } else if ($use_degrees and ($input_value == -1.0)) {
    ok-value (0.0 - 45.0)
  } else if ($use_degrees and ($input_value == 0.0)) {
    ok-value 0.0
  } else {
    let radians = (atan-core $input_value)
    let output = if $use_degrees { $radians * (180.0 / 3.141592653589793) } else { $radians }
    if (is-finite $output) {
      ok-value $output
    } else {
      fail-value "overflow"
    }
  }
}

def sinh-value [input_value] {
  let magnitude = (abs-value $input_value)
  if $magnitude < 0.1 {
    let square = $magnitude * $magnitude
    let cube = $square * $magnitude
    let fifth = $cube * $square
    let seventh = $fifth * $square
    let ninth = $seventh * $square
    let positive = $magnitude + ($cube / 6.0) + ($fifth / 120.0) + ($seventh / 5040.0) + ($ninth / 362880.0)
    let signed = if $input_value < 0.0 { 0.0 - $positive } else { $positive }
    if (is-finite $signed) {
      ok-value $signed
    } else {
      fail-value "overflow"
    }
  } else if $magnitude > 710.4758600739439 {
    fail-value "overflow"
  } else {
    let upper_result = (try { ({ok: true, value: (($magnitude - 0.6931471805599453) | math exp | into float)}) } catch { ({ok: false, value: 0.0}) })
    if ($upper_result.ok == false) or ((is-finite $upper_result.value) == false) {
      fail-value "overflow"
    } else {
      let lower_value = if $magnitude > 20.0 {
        0.0
      } else {
        let lower_result = (try { ({ok: true, value: ((0.0 - $magnitude - 0.6931471805599453) | math exp | into float)}) } catch { ({ok: false, value: 0.0}) })
        if $lower_result.ok { $lower_result.value } else { 0.0 }
      }
      let positive = $upper_result.value - $lower_value
      let signed = if $input_value < 0.0 { 0.0 - $positive } else { $positive }
      if (is-finite $signed) {
        ok-value $signed
      } else {
        fail-value "overflow"
      }
    }
  }
}

def cosh-value [input_value] {
  let magnitude = (abs-value $input_value)
  if $magnitude < 0.1 {
    let square = $magnitude * $magnitude
    let fourth = $square * $square
    let sixth = $fourth * $square
    let eighth = $sixth * $square
    let tenth = $eighth * $square
    let positive = 1.0 + ($square / 2.0) + ($fourth / 24.0) + ($sixth / 720.0) + ($eighth / 40320.0) + ($tenth / 3628800.0)
    if (is-finite $positive) {
      ok-value $positive
    } else {
      fail-value "overflow"
    }
  } else if $magnitude > 710.4758600739439 {
    fail-value "overflow"
  } else {
    let upper_result = (try { ({ok: true, value: (($magnitude - 0.6931471805599453) | math exp | into float)}) } catch { ({ok: false, value: 0.0}) })
    if ($upper_result.ok == false) or ((is-finite $upper_result.value) == false) {
      fail-value "overflow"
    } else {
      let lower_value = if $magnitude > 20.0 {
        0.0
      } else {
        let lower_result = (try { ({ok: true, value: ((0.0 - $magnitude - 0.6931471805599453) | math exp | into float)}) } catch { ({ok: false, value: 0.0}) })
        if $lower_result.ok { $lower_result.value } else { 0.0 }
      }
      let positive = $upper_result.value + $lower_value
      if (is-finite $positive) {
        ok-value $positive
      } else {
        fail-value "overflow"
      }
    }
  }
}

def tanh-value [input_value] {
  let magnitude = (abs-value $input_value)
  let positive = if $magnitude < 0.01 {
    let square = $magnitude * $magnitude
    let cube = $square * $magnitude
    let fifth = $cube * $square
    let seventh = $fifth * $square
    $magnitude - ($cube / 3.0) + ((2.0 * $fifth) / 15.0) - ((17.0 * $seventh) / 315.0)
  } else if $magnitude > 20.0 {
    1.0
  } else {
    let exponential = ((0.0 - 2.0 * $magnitude) | math exp | into float)
    (1.0 - $exponential) / (1.0 + $exponential)
  }
  let signed = if $input_value < 0.0 { 0.0 - $positive } else { $positive }
  if (is-finite $signed) {
    ok-value $signed
  } else {
    fail-value "overflow"
  }
}

def asinh-value [input_value] {
  let magnitude = (abs-value $input_value)
  if $magnitude < 0.01 {
    let square = $magnitude * $magnitude
    let cube = $square * $magnitude
    let fifth = $cube * $square
    let seventh = $fifth * $square
    let positive = $magnitude - ($cube / 6.0) + ((3.0 * $fifth) / 40.0) - ((5.0 * $seventh) / 112.0)
    let signed = if $input_value < 0.0 { 0.0 - $positive } else { $positive }
    ok-value $signed
  } else if $magnitude > 1e150 {
    let log_result = (ln-value $magnitude)
    if $log_result.ok {
      let positive = $log_result.value + 0.6931471805599453
      if $input_value < 0.0 {
        ok-value (0.0 - $positive)
      } else {
        ok-value $positive
      }
    } else {
      $log_result
    }
  } else {
    let square_root_result = (try { ({ok: true, value: ((($magnitude * $magnitude) + 1.0) | math sqrt | into float)}) } catch { ({ok: false, value: 0.0}) })
    if $square_root_result.ok {
      let log_result = (ln-value ($magnitude + $square_root_result.value))
      if $log_result.ok {
        if $input_value < 0.0 {
          ok-value (0.0 - $log_result.value)
        } else {
          ok-value $log_result.value
        }
      } else {
        $log_result
      }
    } else {
      fail-value "overflow"
    }
  }
}

def acosh-value [input_value] {
  if $input_value < 1.0 {
    fail-value "domain"
  } else if $input_value == 1.0 {
    ok-value 0.0
  } else if $input_value > 1e150 {
    let log_result = (ln-value $input_value)
    if $log_result.ok {
      ok-value ($log_result.value + 0.6931471805599453)
    } else {
      $log_result
    }
  } else {
    let square_root_result = (try { ({ok: true, value: ((($input_value - 1.0) * ($input_value + 1.0)) | math sqrt | into float)}) } catch { ({ok: false, value: 0.0}) })
    if $square_root_result.ok {
      ln-value ($input_value + $square_root_result.value)
    } else {
      fail-value "overflow"
    }
  }
}

def atanh-value [input_value] {
  let magnitude = (abs-value $input_value)
  if $magnitude >= 1.0 {
    fail-value "domain"
  } else if $magnitude < 0.01 {
    let square = $magnitude * $magnitude
    let cube = $square * $magnitude
    let fifth = $cube * $square
    let seventh = $fifth * $square
    let positive = $magnitude + ($cube / 3.0) + ($fifth / 5.0) + ($seventh / 7.0)
    let signed = if $input_value < 0.0 { 0.0 - $positive } else { $positive }
    ok-value $signed
  } else {
    let ratio = (1.0 + $magnitude) / (1.0 - $magnitude)
    let log_result = (ln-value $ratio)
    if $log_result.ok {
      let positive = $log_result.value / 2.0
      if $input_value < 0.0 {
        ok-value (0.0 - $positive)
      } else {
        ok-value $positive
      }
    } else {
      $log_result
    }
  }
}

def factorial-result [input_value] {
  if (is-finite $input_value) == false {
    fail-value "overflow"
  } else {
    let floored = (floor-value $input_value)
    if (($input_value < 0.0) or ($floored != $input_value)) {
      fail-value "domain"
    } else if $input_value > 170.0 {
      fail-value "overflow"
    } else {
      mut accumulator = 1.0
      mut factor = 2.0
      while $factor <= $input_value {
        $accumulator = $accumulator * $factor
        $factor = $factor + 1.0
      }
      if (is-finite $accumulator) {
        ok-value $accumulator
      } else {
        fail-value "overflow"
      }
    }
  }
}

def power-result [base_value, exponent_value] {
  if $exponent_value == 0.0 {
    ok-value 1.0
  } else if (($base_value == 0.0) and ($exponent_value < 0.0)) {
    fail-value "domain"
  } else if $base_value < 0.0 {
    let floored_exponent = (floor-value $exponent_value)
    if $floored_exponent != $exponent_value {
      fail-value "domain"
    } else {
      let result = (try { ({ok: true, value: ($base_value ** $exponent_value)}) } catch { ({ok: false, value: 0.0}) })
      checked-number $result
    }
  } else {
    let result = (try { ({ok: true, value: ($base_value ** $exponent_value)}) } catch { ({ok: false, value: 0.0}) })
    checked-number $result
  }
}

def apply-binary [operator_name, left_value, right_value] {
  if $operator_name == "+" {
    let result = (try { ({ok: true, value: ($left_value + $right_value)}) } catch { ({ok: false, value: 0.0}) })
    checked-number $result
  } else if $operator_name == "-" {
    let result = (try { ({ok: true, value: ($left_value - $right_value)}) } catch { ({ok: false, value: 0.0}) })
    checked-number $result
  } else if $operator_name == "*" {
    let result = (try { ({ok: true, value: ($left_value * $right_value)}) } catch { ({ok: false, value: 0.0}) })
    checked-number $result
  } else if $operator_name == "/" {
    if $right_value == 0.0 {
      fail-value "division by zero"
    } else {
      let result = (try { ({ok: true, value: ($left_value / $right_value)}) } catch { ({ok: false, value: 0.0}) })
      checked-number $result
    }
  } else if $operator_name == "mod" {
    if $right_value == 0.0 {
      fail-value "division by zero"
    } else {
      let result = (try { ({ok: true, value: ($left_value mod $right_value)}) } catch { ({ok: false, value: 0.0}) })
      if $result.ok == false {
        fail-value "overflow"
      } else {
        let raw = $result.value
        let right_magnitude = (abs-value $right_value)
        let adjusted = if $raw == 0.0 {
          0.0
        } else if (($left_value > 0.0) and ($raw < 0.0)) {
          $raw + $right_magnitude
        } else if (($left_value < 0.0) and ($raw > 0.0)) {
          $raw - $right_magnitude
        } else {
          $raw
        }
        if (is-finite $adjusted) {
          ok-value $adjusted
        } else {
          fail-value "overflow"
        }
      }
    }
  } else if $operator_name == "^" {
    power-result $left_value $right_value
  } else {
    fail-value "syntax"
  }
}

def apply-function [function_name, input_value, use_degrees] {
  if $function_name == "abs" {
    if (is-finite $input_value) {
      ok-value (abs-value $input_value)
    } else {
      fail-value "overflow"
    }
  } else if $function_name == "sqrt" {
    sqrt-value $input_value
  } else if $function_name == "cbrt" {
    cbrt-value $input_value
  } else if $function_name == "ln" {
    ln-value $input_value
  } else if $function_name == "log" {
    log10-value $input_value
  } else if $function_name == "log2" {
    log2-value $input_value
  } else if $function_name == "exp" {
    exp-value $input_value
  } else if $function_name == "sin" {
    sin-value $input_value $use_degrees
  } else if $function_name == "cos" {
    cos-value $input_value $use_degrees
  } else if $function_name == "tan" {
    tan-value $input_value $use_degrees
  } else if $function_name == "asin" {
    asin-value $input_value $use_degrees
  } else if $function_name == "acos" {
    acos-value $input_value $use_degrees
  } else if $function_name == "atan" {
    atan-value $input_value $use_degrees
  } else if $function_name == "sinh" {
    sinh-value $input_value
  } else if $function_name == "cosh" {
    cosh-value $input_value
  } else if $function_name == "tanh" {
    tanh-value $input_value
  } else if $function_name == "asinh" {
    asinh-value $input_value
  } else if $function_name == "acosh" {
    acosh-value $input_value
  } else if $function_name == "atanh" {
    atanh-value $input_value
  } else if $function_name == "floor" {
    if (is-finite $input_value) {
      ok-value (floor-value $input_value)
    } else {
      fail-value "overflow"
    }
  } else if $function_name == "ceil" {
    if (is-finite $input_value) {
      ok-value (ceil-value $input_value)
    } else {
      fail-value "overflow"
    }
  } else if $function_name == "round" {
    if (is-finite $input_value) {
      ok-value (round-value $input_value)
    } else {
      fail-value "overflow"
    }
  } else {
    fail-value "syntax"
  }
}

def constant-value [name, current_ans] {
  if $name == "pi" {
    ok-value 3.141592653589793
  } else if $name == "e" {
    ok-value 2.718281828459045
  } else if $name == "tau" {
    ok-value 6.283185307179586
  } else if $name == "phi" {
    ok-value 1.618033988749895
  } else if $name == "ans" {
    if (is-finite $current_ans) {
      ok-value $current_ans
    } else {
      fail-value "overflow"
    }
  } else {
    fail-value "syntax"
  }
}

def eval-node [node, current_ans, use_degrees] {
  let kind = $node.type
  if $kind == "number" {
    if (is-finite $node.value) {
      ok-value $node.value
    } else {
      fail-value "overflow"
    }
  } else if $kind == "constant" {
    constant-value $node.name $current_ans
  } else if $kind == "unary" {
    let inner_result = (eval-node $node.expr $current_ans $use_degrees)
    if $inner_result.ok {
      let value = if $node.op == "-" { 0.0 - $inner_result.value } else { $inner_result.value }
      if (is-finite $value) {
        ok-value $value
      } else {
        fail-value "overflow"
      }
    } else {
      $inner_result
    }
  } else if $kind == "postfix" {
    let inner_result = (eval-node $node.expr $current_ans $use_degrees)
    if $inner_result.ok {
      if $node.op == "!" {
        factorial-result $inner_result.value
      } else {
        let value = $inner_result.value / 100.0
        if (is-finite $value) {
          ok-value $value
        } else {
          fail-value "overflow"
        }
      }
    } else {
      $inner_result
    }
  } else if $kind == "binary" {
    let left_result = (eval-node $node.left $current_ans $use_degrees)
    if $left_result.ok {
      let right_result = (eval-node $node.right $current_ans $use_degrees)
      if $right_result.ok {
        apply-binary $node.op $left_result.value $right_result.value
      } else {
        $right_result
      }
    } else {
      $left_result
    }
  } else if $kind == "call" {
    let arg_result = (eval-node $node.arg $current_ans $use_degrees)
    if $arg_result.ok {
      apply-function $node.name $arg_result.value $use_degrees
    } else {
      $arg_result
    }
  } else {
    fail-value "syntax"
  }
}

def evaluate-expression [source, current_ans, use_degrees] {
  let parsed = (parse-whole-expression $source)
  if $parsed.ok {
    eval-node $parsed.node $current_ans $use_degrees
  } else {
    fail-value $parsed.error
  }
}

def format-number [input_value] {
  if $input_value == 0.0 {
    "0"
  } else {
    $input_value | into string
  }
}

def parse-directive-number [text] {
  let trimmed = (trim-ascii $text)
  if $trimmed == "" {
    {ok: false, value: 0.0, error: "syntax"}
  } else {
    let token_result = (tokenize $trimmed)
    if $token_result.ok == false {
      {ok: false, value: 0.0, error: "syntax"}
    } else {
      let tokens = $token_result.tokens
      let first_token = ($tokens | get 0)
      if $first_token.kind == "number" {
        let second_token = ($tokens | get 1)
        if $second_token.kind == "eof" {
          number-token-value $first_token.text
        } else {
          {ok: false, value: 0.0, error: "syntax"}
        }
      } else if ($first_token.kind == "plus") or ($first_token.kind == "minus") {
        let second_token = ($tokens | get 1)
        if $second_token.kind == "number" {
          let third_token = ($tokens | get 2)
          if $third_token.kind == "eof" {
            let number_result = (number-token-value $second_token.text)
            if $number_result.ok {
              let value = if $first_token.kind == "minus" { 0.0 - $number_result.value } else { $number_result.value }
              if (is-finite $value) {
                {ok: true, value: $value, error: ""}
              } else {
                {ok: false, value: 0.0, error: "overflow"}
              }
            } else {
              $number_result
            }
          } else {
            {ok: false, value: 0.0, error: "syntax"}
          }
        } else {
          {ok: false, value: 0.0, error: "syntax"}
        }
      } else {
        {ok: false, value: 0.0, error: "syntax"}
      }
    }
  }
}

def run-stdin [initial_ans, initial_degrees] {
  let incoming = $in
  mut current_ans = $initial_ans
  mut use_degrees = $initial_degrees
  for line in ($incoming | lines) {
    let trimmed = (trim-ascii $line)
    if $trimmed == "" {
      break
    } else if $trimmed == "#deg" {
      $use_degrees = true
    } else if $trimmed == "#rad" {
      $use_degrees = false
    } else {
      let chars = ($trimmed | split chars)
      let char_count = ($chars | length)
      let ans_prefix = if $char_count >= 4 { (chars-slice $chars 0 4) == "#ans" } else { false }
      if $ans_prefix {
        if $char_count <= 4 {
          print "Error: syntax"
        } else if (is-ascii-whitespace ($chars | get 4)) == false {
          print "Error: syntax"
        } else {
          let remainder = (trim-ascii (chars-slice $chars 4 $char_count))
          let parsed_ans = (parse-directive-number $remainder)
          if $parsed_ans.ok {
            $current_ans = $parsed_ans.value
          } else {
            print ("Error: " + $parsed_ans.error)
          }
        }
      } else {
        let result = (evaluate-expression $trimmed $current_ans $use_degrees)
        if $result.ok {
          print (format-number $result.value)
          $current_ans = $result.value
        } else {
          print ("Error: " + $result.error)
        }
      }
    }
  }
}

def --wrapped main [...argv: string] {
  let received = $in
  mut expression: any = null
  mut degrees = false
  mut previous = 0.0
  mut number_next = false
  for arg in $argv {
    if $number_next {
      $previous = ($arg | into float)
      $number_next = false
    } else if $arg == "--ans" {
      $number_next = true
    } else if $arg == "--deg" {
      $degrees = true
    } else {
      $expression = $arg
    }
  }
  let deg = $degrees
  let initial_ans = ($previous | into float)
  if (is-finite $initial_ans) == false {
    print -e "Error: overflow"
    exit 1
  }
  if $expression == null {
    $received | run-stdin $initial_ans $deg
  } else {
    let result = (evaluate-expression $expression $initial_ans $deg)
    if $result.ok {
      print (format-number $result.value)
      exit 0
    } else {
      print -e ("Error: " + $result.error)
      exit 1
    }
  }
}


