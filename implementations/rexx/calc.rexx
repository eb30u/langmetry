/* calc.rexx - independent scientific calculator for Regina REXX */

NUMERIC DIGITS 40

ANGLE_MODE = 'RAD'
ANS_VAL = 0
CLI_FATAL = 0
CLI_ERROR_CODE = ''
HAVE_EXPR = 0
CLI_EXPR = ''
CV_STATUS = ''
CV_VALUE = 0
EVAL_KIND = ''
EVAL_ERROR = ''
EVAL_VALUE = 0
p = 1
eval_error = ''
tok_error = ''
TOK_N = 0
TOK_TYPE.1 = ''
TOK_VAL.1 = ''
dummy = 0

argc = ARG()
i = 1
do while i <= argc
  av = ARG(i)
  if av == '--deg' then do
    ANGLE_MODE = 'DEG'
  end
  else if av == '--ans' then do
    if i >= argc then do
      CLI_FATAL = 1
      CLI_ERROR_CODE = 'syntax'
      leave
    end
    i = i + 1
    av2 = ARG(i)
    tmp = TRIM_ASCII(av2)
    dummy = CONVERT_NUMBER_STR(tmp)
    if CV_STATUS \== 'OK' then do
      CLI_FATAL = 1
      CLI_ERROR_CODE = CV_STATUS
      leave
    end
    ANS_VAL = CV_VALUE
  end
  else do
    if HAVE_EXPR then do
      CLI_FATAL = 1
      CLI_ERROR_CODE = 'syntax'
      leave
    end
    HAVE_EXPR = 1
    CLI_EXPR = av
  end
  i = i + 1
end

if CLI_FATAL then do
  msg = ERROR_MESSAGE(CLI_ERROR_CODE)
  dummy = WRITE_ERR(msg)
  EXIT 1
end

if HAVE_EXPR then do
  dummy = EVAL_TEXT(CLI_EXPR)
  if EVAL_KIND == 'DIRECTIVE' then EXIT 0
  if EVAL_ERROR \== '' then do
    msg = ERROR_MESSAGE(EVAL_ERROR)
    dummy = WRITE_ERR(msg)
    EXIT 1
  end
  out = FORMAT_NUMBER(EVAL_VALUE)
  dummy = WRITE_OUT(out)
  EXIT 0
end

do forever
  line = LINEIN()
  if line == '' then EXIT 0
  tline = TRIM_ASCII(line)
  if tline == '' then EXIT 0
  dummy = EVAL_TEXT(line)
  if EVAL_KIND == 'DIRECTIVE' then ITERATE
  if EVAL_ERROR \== '' then do
    out = ERROR_MESSAGE(EVAL_ERROR)
    dummy = WRITE_OUT(out)
  end
  else do
    out = FORMAT_NUMBER(EVAL_VALUE)
    dummy = WRITE_OUT(out)
  end
end
EXIT 0

ERROR_MESSAGE:
  PROCEDURE
  code = ARG(1)
  if code == 'syntax' then RETURN 'Error: syntax'
  if code == 'divzero' then RETURN 'Error: division by zero'
  if code == 'domain' then RETURN 'Error: domain'
  if code == 'overflow' then RETURN 'Error: overflow'
  RETURN 'Error: syntax'

WRITE_OUT:
  PROCEDURE
  line = ARG(1)
  SAY line
  RETURN ''

WRITE_ERR:
  PROCEDURE
  line = ARG(1)
  dummy = LINEOUT('/dev/stderr', line)
  RETURN ''

IS_WS:
  PROCEDURE
  c = ARG(1)
  if c == ' ' | c == '09'x | c == '0A'x | c == '0D'x | c == '0C'x | c == '0B'x then RETURN 1
  RETURN 0

IS_DIGIT:
  PROCEDURE
  c = ARG(1)
  if POS(c, '0123456789') > 0 then RETURN 1
  RETURN 0

IS_ALPHA:
  PROCEDURE
  c = ARG(1)
  if POS(c, 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ') > 0 then RETURN 1
  RETURN 0

LOWER_ASCII:
  PROCEDURE
  s = ARG(1)
  RETURN TRANSLATE(s, 'abcdefghijklmnopqrstuvwxyz', 'ABCDEFGHIJKLMNOPQRSTUVWXYZ')

TRIM_ASCII:
  PROCEDURE
  s = ARG(1)
  n = LENGTH(s)
  l = 1
  do while l <= n
    if IS_WS(SUBSTR(s, l, 1)) == 0 then LEAVE
    l = l + 1
  end
  r = n
  do while r >= l
    if IS_WS(SUBSTR(s, r, 1)) == 0 then LEAVE
    r = r - 1
  end
  if r < l then RETURN ''
  RETURN SUBSTR(s, l, r - l + 1)

STRIP_LEADING_ZEROS:
  PROCEDURE
  s = ARG(1)
  n = LENGTH(s)
  i = 1
  do while i <= n
    if SUBSTR(s, i, 1) \== '0' then LEAVE
    i = i + 1
  end
  if i > n then RETURN ''
  RETURN SUBSTR(s, i)

FINITE:
  PROCEDURE
  v = ARG(1)
  if ABS(v) > 1.797693134862315708145274237317043567981E308 then RETURN 0
  RETURN 1

ROUND_INT_NEAR:
  PROCEDURE
  x = ARG(1)
  if x >= 0 then RETURN TRUNC(x + 0.5)
  RETURN 0 - TRUNC((0 - x) + 0.5)

IS_INTEGER:
  PROCEDURE
  x = ARG(1)
  t = ROUND_INT_NEAR(x)
  if x = t then RETURN 1
  if t = 0 then RETURN 0
  if ABS(x - t) <= 1e-13 then RETURN 1
  RETURN 0

SAFE_SQRT:
  PROCEDURE
  x = ARG(1)
  if x = 0 then RETURN 0
  scale = 0
  do while x < 1e-300
    x = x * 1e300
    scale = scale - 150
  end
  do while x > 1e300
    x = x / 1e300
    scale = scale + 150
  end
  v = SQRT(x)
  if scale > 0 then RETURN v * (10 ** scale)
  if scale < 0 then RETURN v / (10 ** (0 - scale))
  RETURN v

SAFE_LN:
  PROCEDURE
  x = ARG(1)
  adj = 0
  do while x < 1e-300
    x = x * 1e300
    adj = adj - 300
  end
  do while x > 1e300
    x = x / 1e300
    adj = adj + 300
  end
  RETURN LOG(x) + adj * 2.302585092994045684017991454684364207601

MY_ATAN:
  PROCEDURE
  x = ARG(1)
  if x = 0 then RETURN 0
  neg = 0
  if x < 0 then do
    neg = 1
    x = 0 - x
  end
  factor = 1
  do while x > 0.4142135623730950488016887242096980785697
    x = x / (1 + SAFE_SQRT(x * x + 1))
    factor = factor * 2
  end
  y2 = x * x
  term = x
  sum = x
  k = 1
  do forever
    term = 0 - term * y2
    add = term / (2 * k + 1)
    if ABS(add) < 1e-42 then LEAVE
    sum = sum + add
    k = k + 1
  end
  v = sum * factor
  if neg == 1 then v = 0 - v
  RETURN v

MY_ASIN:
  PROCEDURE
  x = ARG(1)
  pi2 = 1.570796326794896619231321691639751442099
  if x = 1 then RETURN pi2
  if x = -1 then RETURN 0 - pi2
  den = SAFE_SQRT(1 - x * x)
  RETURN MY_ATAN(x / den)

MY_ACOS:
  PROCEDURE
  x = ARG(1)
  pi2 = 1.570796326794896619231321691639751442099
  RETURN pi2 - MY_ASIN(x)

CONVERT_NUMBER_STR:
  PROCEDURE EXPOSE CV_STATUS CV_VALUE
  s = ARG(1)
  CV_STATUS = 'OK'
  CV_VALUE = 0
  n = LENGTH(s)
  if n == 0 then do
    CV_STATUS = 'syntax'
    RETURN ''
  end
  neg = 0
  c1 = SUBSTR(s, 1, 1)
  if c1 == '+' | c1 == '-' then do
    if c1 == '-' then neg = 1
    s = SUBSTR(s, 2)
    n = LENGTH(s)
    if n == 0 then do
      CV_STATUS = 'syntax'
      RETURN ''
    end
  end
  i = 1
  intpart = ''
  fracpart = ''
  expstr = ''
  hasexp = 0
  expsign = 1
  do while i <= n
    if IS_DIGIT(SUBSTR(s, i, 1)) == 0 then LEAVE
    intpart = intpart || SUBSTR(s, i, 1)
    i = i + 1
  end
  if i <= n then do
    if SUBSTR(s, i, 1) == '.' then do
      i = i + 1
      do while i <= n
        if IS_DIGIT(SUBSTR(s, i, 1)) == 0 then LEAVE
        fracpart = fracpart || SUBSTR(s, i, 1)
        i = i + 1
      end
    end
  end
  if intpart == '' & fracpart == '' then do
    CV_STATUS = 'syntax'
    RETURN ''
  end
  if i <= n then do
    if SUBSTR(s, i, 1) == 'e' | SUBSTR(s, i, 1) == 'E' then do
      hasexp = 1
      i = i + 1
      if i <= n then do
        if SUBSTR(s, i, 1) == '+' | SUBSTR(s, i, 1) == '-' then do
          if SUBSTR(s, i, 1) == '-' then expsign = -1
          i = i + 1
        end
      end
      do while i <= n
        if IS_DIGIT(SUBSTR(s, i, 1)) == 0 then LEAVE
        expstr = expstr || SUBSTR(s, i, 1)
        i = i + 1
      end
      if expstr == '' then do
        CV_STATUS = 'syntax'
        RETURN ''
      end
    end
  end
  if i <= n then do
    CV_STATUS = 'syntax'
    RETURN ''
  end
  exp_digits = STRIP_LEADING_ZEROS(expstr)
  exp_val = 0
  if exp_digits \== '' then do
    if LENGTH(exp_digits) > 6 then do
      alltmp = intpart || fracpart
      if STRIP_LEADING_ZEROS(alltmp) == '' then do
        CV_STATUS = 'OK'
        CV_VALUE = 0
        RETURN ''
      end
      if expsign > 0 then do
        CV_STATUS = 'overflow'
        RETURN ''
      end
      CV_STATUS = 'OK'
      CV_VALUE = 0
      RETURN ''
    end
    exp_val = exp_digits + 0
    if expsign < 0 then exp_val = 0 - exp_val
  end
  all = intpart || fracpart
  alen = LENGTH(all)
  k = 1
  do while k <= alen
    if SUBSTR(all, k, 1) \== '0' then LEAVE
    k = k + 1
  end
  if k > alen then do
    CV_STATUS = 'OK'
    CV_VALUE = 0
    RETURN ''
  end
  sci_exp = LENGTH(intpart) - k + exp_val
  if sci_exp > 308 then do
    CV_STATUS = 'overflow'
    RETURN ''
  end
  if sci_exp < -100000 then do
    CV_STATUS = 'OK'
    CV_VALUE = 0
    RETURN ''
  end
  norm = intpart
  if norm == '' then norm = '0'
  if fracpart \== '' then norm = norm || '.' || fracpart
  if hasexp == 1 then norm = norm || 'e' || exp_val
  if neg == 1 then norm = '-' || norm
  v = norm + 0
  if FINITE(v) == 0 then do
    CV_STATUS = 'overflow'
    RETURN ''
  end
  CV_VALUE = v
  CV_STATUS = 'OK'
  RETURN ''
ADD_TOKEN:
  PROCEDURE EXPOSE TOK_N TOK_TYPE. TOK_VAL.
  t = ARG(1)
  v = ARG(2)
  TOK_N = TOK_N + 1
  idx = TOK_N
  TOK_TYPE.idx = t
  TOK_VAL.idx = v
  RETURN ''

TOKENIZE:
  PROCEDURE EXPOSE TOK_N TOK_TYPE. TOK_VAL. tok_error CV_STATUS CV_VALUE
  s = ARG(1)
  TOK_N = 0
  tok_error = ''
  n = LENGTH(s)
  i = 1
  do while i <= n
    c = SUBSTR(s, i, 1)
    if IS_WS(c) == 1 then do
      i = i + 1
    end
    else if IS_DIGIT(c) == 1 | c == '.' then do
      if c == '.' then do
        if i >= n then do
          tok_error = 'syntax'
          RETURN ''
        end
        if IS_DIGIT(SUBSTR(s, i + 1, 1)) == 0 then do
          tok_error = 'syntax'
          RETURN ''
        end
      end
      start = i
      if c == '.' then do
        i = i + 1
        do while i <= n
          if IS_DIGIT(SUBSTR(s, i, 1)) == 0 then LEAVE
          i = i + 1
        end
      end
      else do
        do while i <= n
          if IS_DIGIT(SUBSTR(s, i, 1)) == 0 then LEAVE
          i = i + 1
        end
        if i <= n then do
          if SUBSTR(s, i, 1) == '.' then do
            i = i + 1
            do while i <= n
              if IS_DIGIT(SUBSTR(s, i, 1)) == 0 then LEAVE
              i = i + 1
            end
          end
        end
      end
      if i <= n then do
        if SUBSTR(s, i, 1) == 'e' | SUBSTR(s, i, 1) == 'E' then do
          j = i + 1
          if j <= n then do
            if SUBSTR(s, j, 1) == '+' | SUBSTR(s, j, 1) == '-' then j = j + 1
          end
          if j <= n then do
            if IS_DIGIT(SUBSTR(s, j, 1)) == 1 then do
              i = j
              do while i <= n
                if IS_DIGIT(SUBSTR(s, i, 1)) == 0 then LEAVE
                i = i + 1
              end
            end
          end
        end
      end
      lit = SUBSTR(s, start, i - start)
      dummy = CONVERT_NUMBER_STR(lit)
      if CV_STATUS \== 'OK' then do
        tok_error = CV_STATUS
        RETURN ''
      end
      dummy = ADD_TOKEN('NUM', CV_VALUE)
    end
    else if IS_ALPHA(c) == 1 then do
      start = i
      do while i <= n
        if (IS_ALPHA(SUBSTR(s, i, 1)) == 1) | (IS_DIGIT(SUBSTR(s, i, 1)) == 1) then do
          i = i + 1
        end
        else do
          LEAVE
        end
      end
      lit = LOWER_ASCII(SUBSTR(s, start, i - start))
      if lit == 'mod' then do
        dummy = ADD_TOKEN('OP', 'MOD')
      end
      else do
        dummy = ADD_TOKEN('IDENT', lit)
      end
    end
    else if c == '+' | c == '-' | c == '*' | c == '/' | c == '^' | c == '!' | c == '%' | c == '(' | c == ')' then do
      dummy = ADD_TOKEN('OP', c)
      i = i + 1
    end
    else do
      tok_error = 'syntax'
      RETURN ''
    end
  end
  dummy = ADD_TOKEN('END', '')
  RETURN ''

EVAL_TEXT:
  PROCEDURE EXPOSE ANGLE_MODE ANS_VAL EVAL_KIND EVAL_ERROR EVAL_VALUE p eval_error tok_error TOK_N TOK_TYPE. TOK_VAL. CV_STATUS CV_VALUE
  s = TRIM_ASCII(ARG(1))
  EVAL_KIND = ''
  EVAL_ERROR = ''
  EVAL_VALUE = 0
  if s == '' then do
    EVAL_KIND = 'ERROR'
    EVAL_ERROR = 'syntax'
    RETURN ''
  end
  low = LOWER_ASCII(s)
  if low == '#deg' then do
    ANGLE_MODE = 'DEG'
    EVAL_KIND = 'DIRECTIVE'
    RETURN ''
  end
  if low == '#rad' then do
    ANGLE_MODE = 'RAD'
    EVAL_KIND = 'DIRECTIVE'
    RETURN ''
  end
  if SUBSTR(low, 1, 1) == '#' then do
    if LENGTH(low) >= 4 then do
      if SUBSTR(low, 1, 4) == '#ans' then do
        if LENGTH(s) == 4 then do
          EVAL_KIND = 'ERROR'
          EVAL_ERROR = 'syntax'
          RETURN ''
        end
        nxt = SUBSTR(s, 5, 1)
        if IS_WS(nxt) == 0 then do
          EVAL_KIND = 'ERROR'
          EVAL_ERROR = 'syntax'
          RETURN ''
        end
        rest = TRIM_ASCII(SUBSTR(s, 5))
        if rest == '' then do
          EVAL_KIND = 'ERROR'
          EVAL_ERROR = 'syntax'
          RETURN ''
        end
        dummy = CONVERT_NUMBER_STR(rest)
        if CV_STATUS \== 'OK' then do
          EVAL_KIND = 'ERROR'
          EVAL_ERROR = CV_STATUS
          RETURN ''
        end
        ANS_VAL = CV_VALUE
        EVAL_KIND = 'DIRECTIVE'
        RETURN ''
      end
    end
    EVAL_KIND = 'ERROR'
    EVAL_ERROR = 'syntax'
    RETURN ''
  end
  dummy = TOKENIZE(s)
  if tok_error \== '' then do
    EVAL_KIND = 'ERROR'
    EVAL_ERROR = tok_error
    RETURN ''
  end
  p = 1
  eval_error = ''
  v = PARSE_EXPR()
  if eval_error == '' then do
    if TOK_TYPE.p \== 'END' then eval_error = 'syntax'
  end
  if eval_error \== '' then do
    EVAL_KIND = 'ERROR'
    EVAL_ERROR = eval_error
    RETURN ''
  end
  if FINITE(v) == 0 then do
    EVAL_KIND = 'ERROR'
    EVAL_ERROR = 'overflow'
    RETURN ''
  end
  ANS_VAL = v
  EVAL_VALUE = v
  EVAL_KIND = 'VALUE'
  EVAL_ERROR = ''
  RETURN ''

IS_CONSTANT:
  PROCEDURE
  nm = ARG(1)
  if nm == 'pi' | nm == 'e' | nm == 'tau' | nm == 'phi' | nm == 'ans' then RETURN 1
  RETURN 0

IS_FUNCTION:
  PROCEDURE
  nm = ARG(1)
  if nm == 'sqrt' then RETURN 1
  if nm == 'cbrt' then RETURN 1
  if nm == 'abs' then RETURN 1
  if nm == 'ln' then RETURN 1
  if nm == 'log' then RETURN 1
  if nm == 'log2' then RETURN 1
  if nm == 'exp' then RETURN 1
  if nm == 'sin' then RETURN 1
  if nm == 'cos' then RETURN 1
  if nm == 'tan' then RETURN 1
  if nm == 'asin' then RETURN 1
  if nm == 'acos' then RETURN 1
  if nm == 'atan' then RETURN 1
  if nm == 'sinh' then RETURN 1
  if nm == 'cosh' then RETURN 1
  if nm == 'tanh' then RETURN 1
  if nm == 'asinh' then RETURN 1
  if nm == 'acosh' then RETURN 1
  if nm == 'atanh' then RETURN 1
  if nm == 'floor' then RETURN 1
  if nm == 'ceil' then RETURN 1
  if nm == 'round' then RETURN 1
  RETURN 0

STARTS_IMPLICIT:
  PROCEDURE EXPOSE p TOK_TYPE. TOK_VAL.
  if TOK_TYPE.p == 'OP' then do
    if TOK_VAL.p == '(' then RETURN 1
  end
  if TOK_TYPE.p == 'IDENT' then do
    nm = TOK_VAL.p
    if IS_CONSTANT(nm) == 1 then RETURN 1
    if IS_FUNCTION(nm) == 1 then RETURN 1
  end
  RETURN 0

PARSE_EXPR:
  PROCEDURE EXPOSE p eval_error TOK_TYPE. TOK_VAL. ANGLE_MODE ANS_VAL
  lhs = PARSE_TERM()
  if eval_error \== '' then RETURN 0
  do while TOK_TYPE.p == 'OP'
    if TOK_VAL.p == '+' | TOK_VAL.p == '-' then do
      op = TOK_VAL.p
      p = p + 1
      rhs = PARSE_TERM()
      if eval_error \== '' then RETURN 0
      lhs = APPLY_ADD_SUB(op, lhs, rhs)
      if eval_error \== '' then RETURN 0
    end
    else do
      LEAVE
    end
  end
  RETURN lhs

PARSE_TERM:
  PROCEDURE EXPOSE p eval_error TOK_TYPE. TOK_VAL. ANGLE_MODE ANS_VAL
  lhs = PARSE_UNARY()
  if eval_error \== '' then RETURN 0
  do forever
    op = ''
    if TOK_TYPE.p == 'OP' then do
      if TOK_VAL.p == '*' | TOK_VAL.p == '/' | TOK_VAL.p == 'MOD' then do
        op = TOK_VAL.p
        p = p + 1
        rhs = PARSE_UNARY()
        if eval_error \== '' then RETURN 0
      end
    end
    if op == '' then do
      if STARTS_IMPLICIT() == 1 then do
        op = '*'
        rhs = PARSE_UNARY()
        if eval_error \== '' then RETURN 0
      end
      else do
        LEAVE
      end
    end
    if op == '*' then lhs = APPLY_MUL(lhs, rhs)
    else if op == '/' then lhs = APPLY_DIV(lhs, rhs)
    else lhs = APPLY_MOD(lhs, rhs)
    if eval_error \== '' then RETURN 0
  end
  RETURN lhs

PARSE_UNARY:
  PROCEDURE EXPOSE p eval_error TOK_TYPE. TOK_VAL. ANGLE_MODE ANS_VAL
  if TOK_TYPE.p == 'OP' then do
    if TOK_VAL.p == '+' | TOK_VAL.p == '-' then do
      op = TOK_VAL.p
      p = p + 1
      v = PARSE_UNARY()
      if eval_error \== '' then RETURN 0
      if op == '-' then v = 0 - v
      RETURN v
    end
  end
  RETURN PARSE_POWER()

PARSE_POWER:
  PROCEDURE EXPOSE p eval_error TOK_TYPE. TOK_VAL. ANGLE_MODE ANS_VAL
  base = PARSE_POSTFIX()
  if eval_error \== '' then RETURN 0
  if TOK_TYPE.p == 'OP' then do
    if TOK_VAL.p == '^' then do
      p = p + 1
      expo = PARSE_UNARY()
      if eval_error \== '' then RETURN 0
      RETURN APPLY_POWER(base, expo)
    end
  end
  RETURN base

PARSE_POSTFIX:
  PROCEDURE EXPOSE p eval_error TOK_TYPE. TOK_VAL. ANGLE_MODE ANS_VAL
  v = PARSE_PRIMARY()
  if eval_error \== '' then RETURN 0
  do while TOK_TYPE.p == 'OP'
    if TOK_VAL.p == '!' then do
      p = p + 1
      v = APPLY_FACTORIAL(v)
      if eval_error \== '' then RETURN 0
    end
    else if TOK_VAL.p == '%' then do
      p = p + 1
      v = APPLY_DIV(v, 100)
      if eval_error \== '' then RETURN 0
    end
    else do
      LEAVE
    end
  end
  RETURN v

PARSE_PRIMARY:
  PROCEDURE EXPOSE p eval_error TOK_TYPE. TOK_VAL. ANGLE_MODE ANS_VAL
  if TOK_TYPE.p == 'NUM' then do
    v = TOK_VAL.p
    p = p + 1
    RETURN v
  end
  if TOK_TYPE.p == 'OP' then do
    if TOK_VAL.p == '(' then do
      p = p + 1
      v = PARSE_EXPR()
      if eval_error \== '' then RETURN 0
      if TOK_TYPE.p \== 'OP' then do
        eval_error = 'syntax'
        RETURN 0
      end
      if TOK_VAL.p \== ')' then do
        eval_error = 'syntax'
        RETURN 0
      end
      p = p + 1
      RETURN v
    end
  end
  if TOK_TYPE.p == 'IDENT' then do
    name = TOK_VAL.p
    p = p + 1
    if IS_CONSTANT(name) == 1 then do
      if name == 'pi' then RETURN 3.141592653589793238462643383279502884197
      if name == 'e' then RETURN 2.718281828459045235360287471352662497757
      if name == 'tau' then RETURN 6.283185307179586476925286766559005768394
      if name == 'phi' then RETURN 1.618033988749894848204586834365638117720
      if name == 'ans' then RETURN ANS_VAL
    end
    if IS_FUNCTION(name) == 1 then do
      if TOK_TYPE.p \== 'OP' then do
        eval_error = 'syntax'
        RETURN 0
      end
      if TOK_VAL.p \== '(' then do
        eval_error = 'syntax'
        RETURN 0
      end
      p = p + 1
      v = PARSE_EXPR()
      if eval_error \== '' then RETURN 0
      if TOK_TYPE.p \== 'OP' then do
        eval_error = 'syntax'
        RETURN 0
      end
      if TOK_VAL.p \== ')' then do
        eval_error = 'syntax'
        RETURN 0
      end
      p = p + 1
      RETURN APPLY_FUNC(name, v)
    end
    eval_error = 'syntax'
    RETURN 0
  end
  eval_error = 'syntax'
  RETURN 0
APPLY_ADD_SUB:
  PROCEDURE EXPOSE eval_error
  op = ARG(1)
  a = ARG(2)
  b = ARG(3)
  if op == '+' then v = a + b
  else v = a - b
  if FINITE(v) == 0 then do
    eval_error = 'overflow'
    RETURN 0
  end
  RETURN v

APPLY_MUL:
  PROCEDURE EXPOSE eval_error
  a = ARG(1)
  b = ARG(2)
  v = a * b
  if FINITE(v) == 0 then do
    eval_error = 'overflow'
    RETURN 0
  end
  RETURN v

APPLY_DIV:
  PROCEDURE EXPOSE eval_error
  a = ARG(1)
  b = ARG(2)
  if b = 0 then do
    eval_error = 'divzero'
    RETURN 0
  end
  v = a / b
  if FINITE(v) == 0 then do
    eval_error = 'overflow'
    RETURN 0
  end
  RETURN v

APPLY_MOD:
  PROCEDURE EXPOSE eval_error
  a = ARG(1)
  b = ARG(2)
  if b = 0 then do
    eval_error = 'divzero'
    RETURN 0
  end
  q = TRUNC(a / b)
  v = a - q * b
  if FINITE(v) == 0 then do
    eval_error = 'overflow'
    RETURN 0
  end
  if v = 0 then v = 0
  RETURN v

APPLY_FACTORIAL:
  PROCEDURE EXPOSE eval_error
  x = ARG(1)
  if IS_INTEGER(x) == 0 then do
    eval_error = 'domain'
    RETURN 0
  end
  nn = ROUND_INT_NEAR(x)
  if nn < 0 then do
    eval_error = 'domain'
    RETURN 0
  end
  if nn > 170 then do
    eval_error = 'overflow'
    RETURN 0
  end
  r = 1
  j = 2
  do while j <= nn
    r = r * j
    j = j + 1
  end
  if FINITE(r) == 0 then do
    eval_error = 'overflow'
    RETURN 0
  end
  RETURN r

APPLY_POWER:
  PROCEDURE EXPOSE eval_error
  base = ARG(1)
  expo = ARG(2)
  if base = 0 then do
    if expo = 0 then RETURN 1
    if expo < 0 then do
      eval_error = 'domain'
      RETURN 0
    end
    RETURN 0
  end
  if base < 0 then do
    if IS_INTEGER(expo) == 0 then do
      eval_error = 'domain'
      RETURN 0
    end
    nn = ROUND_INT_NEAR(expo)
    if nn = 0 then RETURN 1
    logmag = nn * SAFE_LN(0 - base)
    if logmag > 709.782712893383973096 then do
      eval_error = 'overflow'
      RETURN 0
    end
    if nn > 0 then do
      if nn <= 1000 then do
        v = base ** nn
      end
      else do
        if logmag < -100000 then mag = 0
        else mag = EXP(logmag)
        if (nn - TRUNC(nn / 2) * 2) \== 0 then v = 0 - mag
        else v = mag
      end
    end
    else do
      if logmag < -100000 then mag = 0
      else mag = EXP(logmag)
      if (nn - TRUNC(nn / 2) * 2) \== 0 then v = 0 - mag
      else v = mag
    end
    if FINITE(v) == 0 then do
      eval_error = 'overflow'
      RETURN 0
    end
    RETURN v
  end
  if expo = 0 then RETURN 1
  logmag = expo * SAFE_LN(base)
  if logmag > 709.782712893383973096 then do
    eval_error = 'overflow'
    RETURN 0
  end
  if IS_INTEGER(expo) == 1 then do
    nn = ROUND_INT_NEAR(expo)
    if nn > 0 then do
      if nn <= 1000 then do
        v = base ** nn
        if FINITE(v) == 0 then do
          eval_error = 'overflow'
          RETURN 0
        end
        RETURN v
      end
    end
  end
  if logmag < -100000 then RETURN 0
  v = EXP(logmag)
  if FINITE(v) == 0 then do
    eval_error = 'overflow'
    RETURN 0
  end
  RETURN v

APPLY_FUNC:
  PROCEDURE EXPOSE eval_error ANGLE_MODE
  name = ARG(1)
  x = ARG(2)
  v = 0
  if name == 'sqrt' then do
    if x < 0 then do
      eval_error = 'domain'
      RETURN 0
    end
    v = SAFE_SQRT(x)
  end
  else if name == 'cbrt' then do
    if x = 0 then v = 0
    else if x > 0 then v = EXP(SAFE_LN(x) / 3)
    else v = 0 - EXP(SAFE_LN(0 - x) / 3)
  end
  else if name == 'abs' then do
    v = ABS(x)
  end
  else if name == 'ln' then do
    if x <= 0 then do
      eval_error = 'domain'
      RETURN 0
    end
    v = SAFE_LN(x)
  end
  else if name == 'log' then do
    if x <= 0 then do
      eval_error = 'domain'
      RETURN 0
    end
    v = SAFE_LN(x) / 2.302585092994045684017991454684364207601
  end
  else if name == 'log2' then do
    if x <= 0 then do
      eval_error = 'domain'
      RETURN 0
    end
    v = SAFE_LN(x) / 0.6931471805599453094172321214581765680755
  end
  else if name == 'exp' then do
    if x > 709.782712893383973096 then do
      eval_error = 'overflow'
      RETURN 0
    end
    if x < -100000 then v = 0
    else v = EXP(x)
  end
  else if name == 'sin' then do
    rad = x
    if ANGLE_MODE == 'DEG' then rad = x * 3.141592653589793238462643383279502884197 / 180
    v = SIN(rad)
    if ABS(rad) < 1e15 then do
      q = rad / 3.141592653589793238462643383279502884197
      nn = ROUND_INT_NEAR(q)
      if nn \= 0 then do
        if ABS(q - nn) <= 1e-25 then v = 0
      end
    end
  end
  else if name == 'cos' then do
    rad = x
    if ANGLE_MODE == 'DEG' then rad = x * 3.141592653589793238462643383279502884197 / 180
    v = COS(rad)
    if ABS(rad) < 1e15 then do
      q = rad / 3.141592653589793238462643383279502884197
      nn = ROUND_INT_NEAR(q)
      if ABS(q - nn) <= 1e-25 then do
        if (nn - TRUNC(nn / 2) * 2) \== 0 then v = -1
        else v = 1
      end
      u = 2 * q
      nn = ROUND_INT_NEAR(u)
      if ABS(u - nn) <= 1e-25 then do
        if (nn - TRUNC(nn / 2) * 2) \== 0 then v = 0
      end
    end
  end
  else if name == 'tan' then do
    rad = x
    if ANGLE_MODE == 'DEG' then do
      u = x / 90
      nn = ROUND_INT_NEAR(u)
      if ABS(u - nn) <= 1e-25 then do
        if (nn - TRUNC(nn / 2) * 2) \== 0 then do
          eval_error = 'domain'
          RETURN 0
        end
      end
      rad = x * 3.141592653589793238462643383279502884197 / 180
    end
    else do
      if ABS(x) < 1e15 then do
        u = 2 * x / 3.141592653589793238462643383279502884197
        nn = ROUND_INT_NEAR(u)
        if ABS(u - nn) <= 1e-25 then do
          if (nn - TRUNC(nn / 2) * 2) \== 0 then do
            eval_error = 'domain'
            RETURN 0
          end
        end
      end
    end
    v = TAN(rad)
    if ABS(rad) < 1e15 then do
      q = rad / 3.141592653589793238462643383279502884197
      nn = ROUND_INT_NEAR(q)
      if nn \= 0 then do
        if ABS(q - nn) <= 1e-25 then v = 0
      end
    end
  end
  else if name == 'asin' then do
    if x < -1 | x > 1 then do
      if x > 1 then do
        if x - 1 <= 1e-13 then x = 1
        else do
          eval_error = 'domain'
          RETURN 0
        end
      end
      else do
        if (0 - 1) - x <= 1e-13 then x = -1
        else do
          eval_error = 'domain'
          RETURN 0
        end
      end
    end
    v = MY_ASIN(x)
    if ANGLE_MODE == 'DEG' then v = v * 180 / 3.141592653589793238462643383279502884197
  end
  else if name == 'acos' then do
    if x < -1 | x > 1 then do
      if x > 1 then do
        if x - 1 <= 1e-13 then x = 1
        else do
          eval_error = 'domain'
          RETURN 0
        end
      end
      else do
        if (0 - 1) - x <= 1e-13 then x = -1
        else do
          eval_error = 'domain'
          RETURN 0
        end
      end
    end
    v = MY_ACOS(x)
    if ANGLE_MODE == 'DEG' then v = v * 180 / 3.141592653589793238462643383279502884197
  end
  else if name == 'atan' then do
    v = MY_ATAN(x)
    if ANGLE_MODE == 'DEG' then v = v * 180 / 3.141592653589793238462643383279502884197
  end
  else if name == 'sinh' then do
    ax = ABS(x)
    if ax <= 0.01 then do
      x2 = x * x
      v = x * (1 + x2 / 6 + x2 * x2 / 120 + x2 * x2 * x2 / 5040 + x2 * x2 * x2 * x2 / 362880)
    end
    else if ax > 710.475860073943942 then do
      eval_error = 'overflow'
      RETURN 0
    end
    else do
      if ax > 709.782712893383973096 then epos = EXP(ax - 1) * 2.718281828459045235360287471352662497757
      else epos = EXP(ax)
      if ax > 100 then v = epos / 2
      else v = (epos - 1 / epos) / 2
      if x < 0 then v = 0 - v
    end
  end
  else if name == 'cosh' then do
    ax = ABS(x)
    if ax > 710.475860073943942 then do
      eval_error = 'overflow'
      RETURN 0
    end
    if ax = 0 then v = 1
    else do
      if ax > 709.782712893383973096 then epos = EXP(ax - 1) * 2.718281828459045235360287471352662497757
      else epos = EXP(ax)
      if ax > 100 then v = epos / 2
      else v = (epos + 1 / epos) / 2
    end
  end
  else if name == 'tanh' then do
    if ABS(x) <= 0.01 then do
      x2 = x * x
      v = x * (1 - x2 / 3 + 2 * x2 * x2 / 15 - 17 * x2 * x2 * x2 / 315 + 62 * x2 * x2 * x2 * x2 / 2835)
    end
    else if x > 50 then v = 1
    else if x < -50 then v = -1
    else do
      ax = ABS(x)
      y = EXP(0 - 2 * ax)
      v = (1 - y) / (1 + y)
      if x < 0 then v = 0 - v
    end
  end
  else if name == 'asinh' then do
    ax = ABS(x)
    if ax <= 0.01 then do
      x2 = x * x
      v = x * (1 - x2 / 6 + 3 * x2 * x2 / 40 - 5 * x2 * x2 * x2 / 112 + 35 * x2 * x2 * x2 * x2 / 1152)
    end
    else if ax > 1e150 then do
      v = SAFE_LN(ax) + 0.6931471805599453094172321214581765680755
      if x < 0 then v = 0 - v
    end
    else do
      v = SAFE_LN(ax + SQRT(ax * ax + 1))
      if x < 0 then v = 0 - v
    end
  end
  else if name == 'acosh' then do
    if x < 1 then do
      if 1 - x <= 1e-13 then x = 1
      else do
        eval_error = 'domain'
        RETURN 0
      end
    end
    if x = 1 then v = 0
    else if x > 1e150 then v = SAFE_LN(x) + 0.6931471805599453094172321214581765680755
    else v = SAFE_LN(x + SQRT(x * x - 1))
  end
  else if name == 'atanh' then do
    if x <= -1 | x >= 1 then do
      eval_error = 'domain'
      RETURN 0
    end
    if ABS(x) <= 0.01 then do
      x2 = x * x
      v = x * (1 + x2 / 3 + x2 * x2 / 5 + x2 * x2 * x2 / 7 + x2 * x2 * x2 * x2 / 9)
    end
    else v = 0.5 * SAFE_LN((1 + x) / (1 - x))
  end
  else if name == 'floor' then do
    v = TRUNC(x)
    if x < 0 then do
      if x \= v then v = v - 1
    end
  end
  else if name == 'ceil' then do
    v = TRUNC(x)
    if x > 0 then do
      if x \= v then v = v + 1
    end
  end
  else if name == 'round' then do
    v = ROUND_INT_NEAR(x)
  end
  else do
    eval_error = 'syntax'
    RETURN 0
  end
  if FINITE(v) == 0 then do
    eval_error = 'overflow'
    RETURN 0
  end
  RETURN v

FORMAT_NUMBER:
  PROCEDURE
  x = ARG(1)
  s = STRIP(x || '')
  if s == '' then RETURN '0'
  neg = 0
  c1 = SUBSTR(s, 1, 1)
  if c1 == '-' | c1 == '+' then do
    if c1 == '-' then neg = 1
    s = SUBSTR(s, 2)
  end
  if s == '' then RETURN '0'
  epos = POS('E', s)
  if epos == 0 then epos = POS('e', s)
  exp10 = 0
  if epos > 0 then do
    expstr = SUBSTR(s, epos + 1)
    mant = SUBSTR(s, 1, epos - 1)
    exp10 = expstr + 0
  end
  else do
    mant = s
  end
  dpos = POS('.', mant)
  if dpos > 0 then do
    if dpos > 1 then intpart = SUBSTR(mant, 1, dpos - 1)
    else intpart = ''
    if dpos < LENGTH(mant) then fracpart = SUBSTR(mant, dpos + 1)
    else fracpart = ''
  end
  else do
    intpart = mant
    fracpart = ''
  end
  all = intpart || fracpart
  alen = LENGTH(all)
  k = 1
  do while k <= alen
    if SUBSTR(all, k, 1) \== '0' then LEAVE
    k = k + 1
  end
  if k > alen then RETURN '0'
  sci = LENGTH(intpart) - k + exp10
  sig = SUBSTR(all, k)
  slen = LENGTH(sig)
  if slen > 15 then do
    first15 = SUBSTR(sig, 1, 15)
    nextd = SUBSTR(sig, 16, 1)
    if nextd >= '5' then rounded = first15 + 1
    else rounded = first15
    rstr = rounded || ''
    if LENGTH(rstr) > 15 then do
      sig15 = '1' || COPIES('0', 14)
      sci = sci + 1
    end
    else do
      sig15 = rstr || COPIES('0', 15 - LENGTH(rstr))
    end
  end
  else do
    sig15 = sig || COPIES('0', 15 - slen)
  end
  if sci >= -6 & sci <= 14 then do
    if sci >= 0 then do
      ilen = sci + 1
      if ilen >= 15 then res = sig15 || COPIES('0', ilen - 15)
      else res = SUBSTR(sig15, 1, ilen) || '.' || SUBSTR(sig15, ilen + 1, 15 - ilen)
    end
    else do
      zeros = 0 - sci - 1
      res = '0.' || COPIES('0', zeros) || sig15
    end
  end
  else do
    res = SUBSTR(sig15, 1, 1) || '.' || SUBSTR(sig15, 2, 14) || 'e'
    if sci >= 0 then res = res || '+' || sci
    else res = res || sci
  end
  if neg == 1 then res = '-' || res
  RETURN res
/* Regina does not ship transcendental functions. Reduce range before series. */
SQRT:
  procedure
  x = arg(1)
  if x = 0 then return 0
  y = 1
  do while x > 4
    x = x / 4
    y = y * 2
  end
  do while x < 1
    x = x * 4
    y = y / 2
  end
  a = 1
  do 9
    a = (a + x/a)/2
  end
  return y*a

EXP:
  procedure
  x = arg(1)
  if x < -800 then return 0
  k = 1
  do while abs(x) > 0.1
    x = x / 2
    k = k * 2
  end
  y = 1
  do j = 28 to 1 by -1
    y = 1+x*y/j
  end
  return y ** k

LOG:
  procedure
  x = arg(1)
  k = 0
  do while x > 2
    x = x / 2
    k = k + 1
  end
  do while x < 1
    x = x * 2
    k = k - 1
  end
  z = (x-1)/(x+1)
  q = 0
  do j = 85 to 1 by -2
    q = 1/j + z*z*q
  end
  return 2*z*q + k*0.693147180559945309417232121458176568

SIN:
  procedure
  pi = 3.141592653589793238462643383279502884197
  x = arg(1) // (2*pi)
  if x > pi then x = x - 2*pi
  if x < -pi then x = x + 2*pi
  y = 1
  do j = 60 to 2 by -2
    y = 1 - y*x*x/(j*(j+1))
  end
  return x*y
COS:
  procedure
  return SIN(arg(1) + 1.57079632679489661923132169163975144)
TAN:
  procedure
  return SIN(arg(1))/COS(arg(1))
