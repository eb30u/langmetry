NB. calc.ijs — Polycalc engineering calculator in J (stdlib only)
NB. Hand-written tokenizer and recursive-descent parser/evaluator.
NB. Token kinds: 0 number, 1 ident, 2 operator, 3 '(', 4 ')', 5 '!',
NB.              6 '%', 7 EOF.

DIGITS =: '0123456789'
LETTERS =: 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_'
ALNUM =: LETTERS , DIGITS
LF =: 10 { a.
WS =: ' ', (9 { a.), LF, (11 { a.), (12 { a.), (13 { a.)

PI =: 1p1
E =: ^ 1
TAU =: 2 * PI
PHI =: (1 + %: 5) % 2

NB. ---------------------------------------------------------------------------
NB. Error handling and numeric guards
NB. ---------------------------------------------------------------------------

gErr =: ''
gDeg =: 0
gAns =: 0

fail =: 3 : 0
  gErr =: y
  13!:8 (3)
)

finite =: 3 : 0
  r =. y
  if. (3!:0 r) = 16 do.
    fail 'domain'
  end.
  if. (r = _) +. (r = __) +. (r ~: r) do.
    fail 'overflow'
  end.
  r
)

NB. ---------------------------------------------------------------------------
NB. String / tokenizer helpers
NB. ---------------------------------------------------------------------------

normalizeNum =: 3 : 0
  s =. y
  idx =. I. s = 'E'
  if. (# idx) > 0 do.
    s =. 'e' (idx) } s
  end.
  if. (# s) >: 2 do.
    pos =. ('e+' E. s) i. 1
    if. pos < (# s) - 1 do.
      s =. (pos {. s) , 'e' , ((pos + 2) }. s)
    end.
    pos =. ('e-' E. s) i. 1
    if. pos < (# s) - 1 do.
      s =. (pos {. s) , 'e_' , ((pos + 2) }. s)
    end.
  end.
  if. (# s) > 0 do.
    if. (0 { s) = '.' do.
      s =. '0' , s
    end.
  end.
  s
)

charAt =: 4 : 0
  if. (y < 0) +. (y >: # x) do.
    (0 { a.)
  else.
    y { x
  end.
)

tokenize =: 3 : 0
  s =. y
  n =. # s
  tK =: i. 0
  tV =: 0#a:
  i =. 0
  while. i < n do.
    ch =. i { s
    if. ch e. WS do.
      i =. i + 1
    elseif. (ch e. DIGITS) +. ((ch = '.') *. ((i + 1) < n) *. (((s charAt (i + 1)) e. DIGITS))) do.
      start =. i
      while. (i < n) *. ((s charAt i) e. DIGITS) do.
        i =. i + 1
      end.
      if. (i < n) *. ((s charAt i) = '.') do.
        i =. i + 1
        while. (i < n) *. ((s charAt i) e. DIGITS) do.
          i =. i + 1
        end.
      end.
      if. (i < n) *. ((s charAt i) e. 'eE') do.
        j =. i + 1
        if. (j < n) *. ((s charAt j) e. '+-') do.
          j =. j + 1
        end.
        if. (j < n) *. ((s charAt j) e. DIGITS) do.
          i =. j + 1
          while. (i < n) *. ((s charAt i) e. DIGITS) do.
            i =. i + 1
          end.
        end.
      end.
      numstr =. (i - start) {. (start }. s)
      numstr =. normalizeNum numstr
      val =. ". numstr
      tK =: tK , 0
      tV =: tV , < val
    elseif. ch e. LETTERS do.
      start =. i
      while. (i < n) *. ((s charAt i) e. ALNUM) do.
        i =. i + 1
      end.
      name =. (i - start) {. (start }. s)
      tK =: tK , 1
      tV =: tV , < name
    elseif. ch e. '+-*/^' do.
      tK =: tK , 2
      tV =: tV , < ch
      i =. i + 1
    elseif. ch = '(' do.
      tK =: tK , 3
      tV =: tV , < ch
      i =. i + 1
    elseif. ch = ')' do.
      tK =: tK , 4
      tV =: tV , < ch
      i =. i + 1
    elseif. ch = '!' do.
      tK =: tK , 5
      tV =: tV , < ch
      i =. i + 1
    elseif. ch = '%' do.
      tK =: tK , 6
      tV =: tV , < ch
      i =. i + 1
    else.
      fail 'syntax'
    end.
  end.
  tK =: tK , 7
  tV =: tV , < ''
)

trim =: 3 : 0
  s =. y
  n =. # s
  i =. 0
  while. i < n do.
    if. (s charAt i) e. WS do.
      i =. i + 1
    else.
      break.
    end.
  end.
  j =. n
  while. j > i do.
    if. (s charAt (j - 1)) e. WS do.
      j =. j - 1
    else.
      break.
    end.
  end.
  t =. i }. s
  t =. (j - i) {. t
  t
)

splitWords =: 3 : 0
  s =. y
  n =. # s
  i =. 0
  words =. 0#a:
  while. i < n do.
    while. i < n do.
      if. (s charAt i) e. WS do.
        i =. i + 1
      else.
        break.
      end.
    end.
    if. i < n do.
      start =. i
      while. i < n do.
        if. 0 = ((s charAt i) e. WS) do.
          i =. i + 1
        else.
          break.
        end.
      end.
      w =. (i - start) {. (start }. s)
      words =. words , < w
    end.
  end.
  words
)

splitLines =: 3 : 0
  s =. y
  n =. # s
  i =. 0
  lines =. 0#a:
  cur =. ''
  while. i < n do.
    ch =. i { s
    if. ch = LF do.
      lines =. lines , < cur
      cur =. ''
    else.
      cur =. cur , ch
    end.
    i =. i + 1
  end.
  if. (# cur) > 0 do.
    lines =. lines , < cur
  end.
  lines
)

NB. ---------------------------------------------------------------------------
NB. Parser state and primitive operations
NB. ---------------------------------------------------------------------------

tK =: i. 0
tV =: 0#a:
tP =: 0

peekKind =: 3 : 0
  if. tP >: # tK do.
    7
  else.
    tP { tK
  end.
)

peekVal =: 3 : 0
  if. tP >: # tV do.
    ''
  else.
    > tP { tV
  end.
)

power =: 4 : 0
  r =. 0
  if. (x = 0) *. (y < 0) do.
    fail 'domain'
  end.
  if. (x < 0) *. (y ~: <. y) do.
    fail 'domain'
  end.
  r =. finite (x ^ y)
  r
)

fmod =: 4 : 0
  r =. 0
  if. y = 0 do.
    fail 'division by zero'
  end.
  if. x = 0 do.
    r =. 0
  else.
    t =. (| y) | (| x)
    t =. (* x) * t
    r =. finite t
  end.
  r
)

factorial =: 3 : 0
  r =. 0
  if. y < 0 do.
    fail 'domain'
  end.
  if. y ~: <. y do.
    fail 'domain'
  end.
  if. y > 170 do.
    fail 'overflow'
  end.
  r =. finite (! y)
  r
)

call =: 4 : 0
  r =. 0
  select. x
  case. 'sqrt' do.
    if. y < 0 do. fail 'domain' end.
    r =. finite (%: y)
  case. 'cbrt' do.
    if. y < 0 do.
      t =. 3 %: (- y)
      r =. finite (- t)
    else.
      r =. finite (3 %: y)
    end.
  case. 'abs' do.
    r =. finite (| y)
  case. 'ln' do.
    if. y <: 0 do. fail 'domain' end.
    r =. finite (^. y)
  case. 'log' do.
    if. y <: 0 do. fail 'domain' end.
    r =. finite (10 ^. y)
  case. 'log2' do.
    if. y <: 0 do. fail 'domain' end.
    r =. finite (2 ^. y)
  case. 'exp' do.
    r =. finite (^ y)
  case. 'sin' do.
    a =. y
    if. gDeg do. a =. y * (PI % 180) end.
    r =. finite (1 o. a)
  case. 'cos' do.
    a =. y
    if. gDeg do. a =. y * (PI % 180) end.
    r =. finite (2 o. a)
  case. 'tan' do.
    a =. y
    if. gDeg do. a =. y * (PI % 180) end.
    r =. finite (3 o. a)
  case. 'asin' do.
    if. (y < _1) +. (y > 1) do. fail 'domain' end.
    t =. _1 o. y
    if. gDeg do. t =. t * (180 % PI) end.
    r =. finite t
  case. 'acos' do.
    if. (y < _1) +. (y > 1) do. fail 'domain' end.
    t =. _2 o. y
    if. gDeg do. t =. t * (180 % PI) end.
    r =. finite t
  case. 'atan' do.
    t =. _3 o. y
    if. gDeg do. t =. t * (180 % PI) end.
    r =. finite t
  case. 'sinh' do.
    r =. finite (5 o. y)
  case. 'cosh' do.
    r =. finite (6 o. y)
  case. 'tanh' do.
    r =. finite (7 o. y)
  case. 'asinh' do.
    r =. finite (_5 o. y)
  case. 'acosh' do.
    if. y < 1 do. fail 'domain' end.
    r =. finite (_6 o. y)
  case. 'atanh' do.
    if. (y <: _1) +. (y >: 1) do. fail 'domain' end.
    r =. finite (_7 o. y)
  case. 'floor' do.
    r =. finite (<. y)
  case. 'ceil' do.
    r =. finite (>. y)
  case. 'round' do.
    if. y >: 0 do.
      r =. finite (<. y + 0.5)
    else.
      r =. finite (>. y - 0.5)
    end.
  case. do.
    fail 'syntax'
  end.
  r
)

NB. ---------------------------------------------------------------------------
NB. Recursive-descent parser
NB. ---------------------------------------------------------------------------

parse_primary =: 3 : 0
  k =. peekKind 0
  r =. 0
  if. k = 0 do.
    val =. peekVal 0
    tP =: tP + 1
    r =. finite val
  elseif. k = 3 do.
    tP =: tP + 1
    v =. parse_add 0
    if. (peekKind 0) ~: 4 do. fail 'syntax' end.
    tP =: tP + 1
    r =. v
  elseif. k = 1 do.
    name =. peekVal 0
    tP =: tP + 1
    if. name -: 'ans' do.
      r =. finite gAns
    elseif. name -: 'pi' do.
      r =. PI
    elseif. name -: ,'e' do.
      r =. E
    elseif. name -: 'tau' do.
      r =. TAU
    elseif. name -: 'phi' do.
      r =. PHI
    else.
      if. (peekKind 0) ~: 3 do. fail 'syntax' end.
      tP =: tP + 1
      arg =. parse_add 0
      if. (peekKind 0) ~: 4 do. fail 'syntax' end.
      tP =: tP + 1
      r =. name call arg
    end.
  else.
    fail 'syntax'
  end.
  r
)

parse_postfix =: 3 : 0
  v =. parse_primary 0
  while. 1 do.
    k =. peekKind 0
    if. k = 5 do.
      tP =: tP + 1
      v =. factorial v
    elseif. k = 6 do.
      tP =: tP + 1
      t =. v % 100
      v =. finite t
    else.
      break.
    end.
  end.
  v
)

parse_power =: 3 : 0
  base =. parse_postfix 0
  r =. base
  if. ((peekKind 0) = 2) *. ((peekVal 0) -: '^') do.
    tP =: tP + 1
    exponent =. parse_unary 0
    r =. base power exponent
  end.
  r
)

parse_unary =: 3 : 0
  k =. peekKind 0
  r =. 0
  if. k = 2 do.
    op =. peekVal 0
    if. op = '-' do.
      tP =: tP + 1
      v =. parse_unary 0
      r =. finite (- v)
    elseif. op = '+' do.
      tP =: tP + 1
      r =. parse_unary 0
    else.
      r =. parse_power 0
    end.
  else.
    r =. parse_power 0
  end.
  r
)

parse_mul =: 3 : 0
  v =. parse_unary 0
  while. 1 do.
    k =. peekKind 0
    if. k = 2 do.
      op =. peekVal 0
      if. (op = '*') +. (op = '/') do.
        tP =: tP + 1
        rhs =. parse_unary 0
        if. op = '*' do.
          v =. finite (v * rhs)
        else.
          if. rhs = 0 do. fail 'division by zero' end.
          v =. finite (v % rhs)
        end.
      else.
        break.
      end.
    elseif. k = 1 do.
      name =. peekVal 0
      if. name -: 'mod' do.
        tP =: tP + 1
        rhs =. parse_unary 0
        v =. v fmod rhs
      else.
        rhs =. parse_unary 0
        v =. finite (v * rhs)
      end.
    elseif. k = 3 do.
      rhs =. parse_unary 0
      v =. finite (v * rhs)
    else.
      break.
    end.
  end.
  v
)

parse_add =: 3 : 0
  v =. parse_mul 0
  while. 1 do.
    k =. peekKind 0
    if. k = 2 do.
      op =. peekVal 0
      if. (op = '+') +. (op = '-') do.
        tP =: tP + 1
        rhs =. parse_mul 0
        if. op = '+' do.
          v =. finite (v + rhs)
        else.
          v =. finite (v - rhs)
        end.
      else.
        break.
      end.
    else.
      break.
    end.
  end.
  v
)

evaluate =: 3 : 0
  gErr =: ''
  r =. 0
  try.
    tokenize y
    tP =: 0
    if. (peekKind 0) = 7 do. fail 'syntax' end.
    v =. parse_add 0
    if. (peekKind 0) ~: 7 do. fail 'syntax' end.
    r =. finite v
    gErr =: ''
  catch.
    if. gErr -: '' do.
      gErr =: 'domain'
    end.
    r =. 0
  end.
  r
)

NB. ---------------------------------------------------------------------------
NB. Formatting and CLI
NB. ---------------------------------------------------------------------------

formatNumber =: 3 : 0
  r =. ''
  if. y = 0 do.
    r =. '0'
  else.
    s =. ":!.17 ] y
    if. (0 { s) = '_' do.
      s =. '-' , (}. s)
    end.
    if. (# s) >: 2 do.
      pos =. ('e_' E. s) i. 1
      if. pos < (# s) - 1 do.
        s =. (pos {. s) , 'e-' , ((pos + 2) }. s)
      end.
    end.
    r =. s
  end.
  r
)

handleDirective =: 3 : 0
  words =. splitWords y
  if. (# words) > 0 do.
    d =. tolower (> 0 { words)
    if. d -: '#deg' do.
      gDeg =: 1
    elseif. d -: '#rad' do.
      gDeg =: 0
    elseif. d -: '#ans' do.
      if. (# words) >: 2 do.
        numarg =. > 1 { words
        oldans =. gAns
        val =. evaluate numarg
        if. gErr -: '' do.
          gAns =: val
        else.
          gAns =: oldans
        end.
      end.
    end.
  end.
  0
)

runStdin =: 3 : 0
  s =. 1!:1 ] 3
  lines =. splitLines s
  i =. 0
  n =. # lines
  while. i < n do.
    raw =. > i { lines
    line =. trim raw
    if. (# line) = 0 do.
      break.
    end.
    if. (0 { line) = '#' do.
      handleDirective line
    else.
      val =. evaluate line
      if. gErr -: '' do.
        1!:2&4 ((formatNumber val) , LF)
        gAns =: val
      else.
        1!:2&4 (('Error: ' , gErr) , LF)
      end.
    end.
    i =. i + 1
  end.
  0
)

main =: 3 : 0
  args =. 2 }. ARGV
  deg =. 0
  ans =. 0
  pos =. 0#a:
  help =. 0
  bad =. 0
  i =. 0
  n =. # args
  while. i < n do.
    arg =. > i { args
    if. arg -: '--deg' do.
      deg =. 1
      i =. i + 1
    elseif. arg -: '--rad' do.
      deg =. 0
      i =. i + 1
    elseif. arg -: '--ans' do.
      if. (i + 1) >: n do.
        bad =. 1
        i =. n
      else.
        numarg =. > (i + 1) { args
        gDeg =: 0
        gAns =: 0
        val =. evaluate numarg
        if. gErr -: '' do.
          ans =. val
        else.
          bad =. 1
        end.
        i =. i + 2
      end.
    elseif. (arg -: '--help') +. (arg -: '-h') do.
      help =. 1
      i =. i + 1
    else.
      pos =. pos , < arg
      i =. i + 1
    end.
  end.
  if. help do.
    1!:2&4 ('Usage: jlang calc.ijs [--deg] [--rad] [--ans N] [expr]' , LF)
    2!:55 ] 0
  end.
  if. bad do.
    1!:2&5 ('Error: syntax' , LF)
    2!:55 ] 1
  end.
  gDeg =: deg
  gAns =: ans
  if. (# pos) = 0 do.
    runStdin 0
    2!:55 ] 0
  else.
    expr =. ; pos ,each ' '
    val =. evaluate expr
    if. gErr -: '' do.
      1!:2&4 ((formatNumber val) , LF)
      2!:55 ] 0
    else.
      1!:2&5 (('Error: ' , gErr) , LF)
      2!:55 ] 1
    end.
  end.
)

main 0
