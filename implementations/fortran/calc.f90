! Polycalc — engineering calculator (Fortran 2008 implementation).
!
! Single-shot:  calc [--deg|--rad] [--ans <value>] "<expression>"
! Stdin mode:   calc < lines
!
! The evaluator is a hand-written tokenizer plus a recursive-descent parser
! with the precedence rules defined in spec/SPEC.md.

module polycalc
  use, intrinsic :: iso_fortran_env, only: real64, output_unit, error_unit
  use, intrinsic :: ieee_arithmetic, only: ieee_is_finite, ieee_value, &
                                            ieee_positive_inf
  implicit none
  private

  public :: evaluate_expression, format_number, parse_real, trim_ws, &
            error_message, set_error, err_code, deg_mode, ans_value, &
            ERR_NONE, ERR_SYNTAX, ERR_DIVZERO, ERR_DOMAIN, ERR_OVERFLOW, &
            MAX_LINE

  integer, parameter :: MAX_LINE = 4096
  integer, parameter :: MAX_TOKENS = 4096

  integer, parameter :: ERR_NONE = 0
  integer, parameter :: ERR_SYNTAX = 1
  integer, parameter :: ERR_DIVZERO = 2
  integer, parameter :: ERR_DOMAIN = 3
  integer, parameter :: ERR_OVERFLOW = 4

  integer, parameter :: TOK_EOF = 0
  integer, parameter :: TOK_NUMBER = 1
  integer, parameter :: TOK_IDENT = 2
  integer, parameter :: TOK_PLUS = 3
  integer, parameter :: TOK_MINUS = 4
  integer, parameter :: TOK_STAR = 5
  integer, parameter :: TOK_SLASH = 6
  integer, parameter :: TOK_CARET = 7
  integer, parameter :: TOK_LPAREN = 8
  integer, parameter :: TOK_RPAREN = 9
  integer, parameter :: TOK_BANG = 10
  integer, parameter :: TOK_PERCENT = 11

  real(real64), parameter :: PI = 3.14159265358979323846264338327950288_real64
  real(real64), parameter :: EULER = 2.71828182845904523536028747135266250_real64
  real(real64), parameter :: TAU = 2.0_real64 * PI
  real(real64), parameter :: PHI = 1.61803398874989484820458683436563812_real64
  real(real64), parameter :: DEG2RAD = PI / 180.0_real64
  real(real64), parameter :: RAD2DEG = 180.0_real64 / PI

  type :: token_t
    integer :: kind = TOK_EOF
    real(real64) :: value = 0.0_real64
    character(len=32) :: name = ''
  end type token_t

  type :: parser_t
    type(token_t), allocatable :: tokens(:)
    integer :: ntok = 0
    integer :: pos = 1
  end type parser_t

  ! Evaluator state shared by the parser and the CLI driver.
  integer :: err_code = ERR_NONE
  logical :: deg_mode = .false.
  real(real64) :: ans_value = 0.0_real64

contains

  ! -------------------------------------------------------------------------
  ! Small character helpers
  ! -------------------------------------------------------------------------

  pure logical function is_digit(c)
    character(len=1), intent(in) :: c
    is_digit = (c >= '0' .and. c <= '9')
  end function is_digit

  pure logical function is_alpha(c)
    character(len=1), intent(in) :: c
    is_alpha = (c >= 'a' .and. c <= 'z') .or. (c >= 'A' .and. c <= 'Z')
  end function is_alpha

  pure logical function is_alnum(c)
    character(len=1), intent(in) :: c
    is_alnum = is_digit(c) .or. is_alpha(c)
  end function is_alnum

  pure logical function is_space(c)
    character(len=1), intent(in) :: c
    is_space = c == ' ' .or. c == achar(9) .or. c == achar(10) .or. &
               c == achar(11) .or. c == achar(12) .or. c == achar(13)
  end function is_space

  function trim_ws(s) result(t)
    character(len=*), intent(in) :: s
    character(len=:), allocatable :: t
    integer :: i, j

    i = 1
    do while (i <= len(s))
      if (.not. is_space(s(i:i))) exit
      i = i + 1
    end do
    j = len(s)
    do while (j >= i)
      if (.not. is_space(s(j:j))) exit
      j = j - 1
    end do
    if (i > j) then
      t = ''
    else
      t = s(i:j)
    end if
  end function trim_ws

  ! -------------------------------------------------------------------------
  ! Error handling and number helpers
  ! -------------------------------------------------------------------------

  subroutine set_error(code)
    integer, intent(in) :: code
    if (err_code == ERR_NONE) err_code = code
  end subroutine set_error

  function error_message(code) result(msg)
    integer, intent(in) :: code
    character(len=:), allocatable :: msg

    select case (code)
    case (ERR_DIVZERO)
      msg = 'Error: division by zero'
    case (ERR_DOMAIN)
      msg = 'Error: domain'
    case (ERR_OVERFLOW)
      msg = 'Error: overflow'
    case default
      msg = 'Error: syntax'
    end select
  end function error_message

  subroutine parse_real(s, value, ok)
    character(len=*), intent(in) :: s
    real(real64), intent(out) :: value
    logical, intent(out) :: ok
    character(len=:), allocatable :: t
    integer :: ios

    t = trim_ws(s)
    value = 0.0_real64
    ok = .false.
    if (len(t) == 0) return
    read(t, *, iostat=ios) value
    if (ios /= 0) then
      value = 0.0_real64
    else
      ok = .true.
    end if
  end subroutine parse_real

  ! -------------------------------------------------------------------------
  ! Tokenizer
  ! -------------------------------------------------------------------------

  subroutine push_token(p, kind, value, name)
    type(parser_t), intent(inout) :: p
    integer, intent(in) :: kind
    real(real64), intent(in), optional :: value
    character(len=*), intent(in), optional :: name

    if (p%ntok >= MAX_TOKENS) then
      call set_error(ERR_SYNTAX)
      return
    end if
    p%ntok = p%ntok + 1
    p%tokens(p%ntok)%kind = kind
    if (present(value)) p%tokens(p%ntok)%value = value
    if (present(name)) p%tokens(p%ntok)%name = name
  end subroutine push_token

  subroutine tokenize(src, p)
    character(len=*), intent(in) :: src
    type(parser_t), intent(out) :: p
    integer :: i, n, start, j
    character(len=1) :: c
    real(real64) :: val
    logical :: ok

    allocate(p%tokens(MAX_TOKENS))
    p%ntok = 0
    p%pos = 1
    n = len_trim(src)
    i = 1

    do while (i <= n)
      c = src(i:i)
      if (is_space(c)) then
        i = i + 1
        cycle
      end if

      ! Number: digits [. digits] with optional valid exponent.
      if (is_digit(c) .or. &
          (c == '.' .and. i < n .and. is_digit(src(i+1:i+1)))) then
        start = i
        do while (i <= n)
          if (.not. is_digit(src(i:i))) exit
          i = i + 1
        end do
        if (i <= n) then
          if (src(i:i) == '.') then
            i = i + 1
            do while (i <= n)
              if (.not. is_digit(src(i:i))) exit
              i = i + 1
            end do
          end if
        end if
        ! 'e'/'E' begins an exponent only when followed by an optional
        ! sign and at least one digit; otherwise it is the constant e.
        if (i <= n) then
          if (src(i:i) == 'e' .or. src(i:i) == 'E') then
            j = i + 1
            if (j <= n) then
              if (src(j:j) == '+' .or. src(j:j) == '-') j = j + 1
            end if
            if (j <= n) then
              if (is_digit(src(j:j))) then
                i = j + 1
                do while (i <= n)
                  if (.not. is_digit(src(i:i))) exit
                  i = i + 1
                end do
              end if
            end if
          end if
        end if
        call parse_real(src(start:i-1), val, ok)
        if (.not. ok) val = ieee_value(0.0_real64, ieee_positive_inf)
        call push_token(p, TOK_NUMBER, value=val)
        if (err_code /= ERR_NONE) return
        cycle
      end if

      ! Identifier (constant, function, 'mod', or 'ans').
      if (is_alpha(c) .or. c == '_') then
        start = i
        do while (i <= n)
          if (.not. (is_alnum(src(i:i)) .or. src(i:i) == '_')) exit
          i = i + 1
        end do
        call push_token(p, TOK_IDENT, name=src(start:i-1))
        if (err_code /= ERR_NONE) return
        cycle
      end if

      select case (c)
      case ('+')
        call push_token(p, TOK_PLUS)
        i = i + 1
      case ('-')
        call push_token(p, TOK_MINUS)
        i = i + 1
      case ('*')
        call push_token(p, TOK_STAR)
        i = i + 1
      case ('/')
        call push_token(p, TOK_SLASH)
        i = i + 1
      case ('^')
        call push_token(p, TOK_CARET)
        i = i + 1
      case ('(')
        call push_token(p, TOK_LPAREN)
        i = i + 1
      case (')')
        call push_token(p, TOK_RPAREN)
        i = i + 1
      case ('!')
        call push_token(p, TOK_BANG)
        i = i + 1
      case ('%')
        call push_token(p, TOK_PERCENT)
        i = i + 1
      case default
        call set_error(ERR_SYNTAX)
        return
      end select
      if (err_code /= ERR_NONE) return
    end do

    call push_token(p, TOK_EOF)
  end subroutine tokenize

  function peek_kind(p) result(kind)
    type(parser_t), intent(in) :: p
    integer :: kind
    if (p%pos >= 1 .and. p%pos <= p%ntok) then
      kind = p%tokens(p%pos)%kind
    else
      kind = TOK_EOF
    end if
  end function peek_kind

  function peek(p) result(tok)
    type(parser_t), intent(in) :: p
    type(token_t) :: tok
    if (p%pos >= 1 .and. p%pos <= p%ntok) then
      tok = p%tokens(p%pos)
    else
      tok = token_t()
    end if
  end function peek

  subroutine advance(p)
    type(parser_t), intent(inout) :: p
    if (p%pos < p%ntok) p%pos = p%pos + 1
  end subroutine advance

  ! -------------------------------------------------------------------------
  ! Math operations with Polycalc semantics
  ! -------------------------------------------------------------------------

  function power_op(base, exponent) result(r)
    real(real64), intent(in) :: base, exponent
    real(real64) :: r, mag
    logical :: odd

    if (exponent == 0.0_real64) then
      ! Includes 0^0 = 1 per spec.
      r = 1.0_real64
      return
    end if
    if (base == 0.0_real64) then
      if (exponent < 0.0_real64) then
        call set_error(ERR_DOMAIN)
        r = 0.0_real64
        return
      end if
      r = 0.0_real64
      return
    end if
    if (base < 0.0_real64) then
      if (exponent /= aint(exponent)) then
        call set_error(ERR_DOMAIN)
        r = 0.0_real64
        return
      end if
      odd = mod(exponent, 2.0_real64) /= 0.0_real64
      mag = (-base) ** exponent
      if (odd) then
        r = -mag
      else
        r = mag
      end if
      return
    end if
    r = base ** exponent
  end function power_op

  function factorial_op(x) result(r)
    real(real64), intent(in) :: x
    real(real64) :: r
    integer :: k, n

    if (x < 0.0_real64 .or. x /= aint(x)) then
      call set_error(ERR_DOMAIN)
      r = 0.0_real64
      return
    end if
    if (x > 170.0_real64) then
      call set_error(ERR_OVERFLOW)
      r = 0.0_real64
      return
    end if
    n = int(x)
    r = 1.0_real64
    do k = 2, n
      r = r * real(k, real64)
    end do
  end function factorial_op

  function cbrt_op(x) result(r)
    real(real64), intent(in) :: x
    real(real64) :: r, ax, y

    if (x == 0.0_real64) then
      r = 0.0_real64
      return
    end if
    ax = abs(x)
    y = ax ** (1.0_real64 / 3.0_real64)
    ! Newton refinement to full double precision.
    y = (2.0_real64 * y + ax / (y * y)) / 3.0_real64
    y = (2.0_real64 * y + ax / (y * y)) / 3.0_real64
    if (x < 0.0_real64) then
      r = -y
    else
      r = y
    end if
  end function cbrt_op

  function to_radians(x) result(r)
    real(real64), intent(in) :: x
    real(real64) :: r
    if (deg_mode) then
      r = x * DEG2RAD
    else
      r = x
    end if
  end function to_radians

  function from_radians(x) result(r)
    real(real64), intent(in) :: x
    real(real64) :: r
    if (deg_mode) then
      r = x * RAD2DEG
    else
      r = x
    end if
  end function from_radians

  function call_function(name, x) result(r)
    character(len=*), intent(in) :: name
    real(real64), intent(in) :: x
    real(real64) :: r

    r = 0.0_real64
    select case (name)
    case ('sqrt')
      if (x < 0.0_real64) then
        call set_error(ERR_DOMAIN)
        return
      end if
      r = sqrt(x)
    case ('cbrt')
      r = cbrt_op(x)
    case ('abs')
      r = abs(x)
    case ('ln')
      if (x <= 0.0_real64) then
        call set_error(ERR_DOMAIN)
        return
      end if
      r = log(x)
    case ('log')
      if (x <= 0.0_real64) then
        call set_error(ERR_DOMAIN)
        return
      end if
      r = log10(x)
    case ('log2')
      if (x <= 0.0_real64) then
        call set_error(ERR_DOMAIN)
        return
      end if
      r = log(x) / log(2.0_real64)
    case ('exp')
      r = exp(x)
    case ('sin')
      r = sin(to_radians(x))
    case ('cos')
      r = cos(to_radians(x))
    case ('tan')
      r = tan(to_radians(x))
    case ('asin')
      if (x < -1.0_real64 .or. x > 1.0_real64) then
        call set_error(ERR_DOMAIN)
        return
      end if
      r = from_radians(asin(x))
    case ('acos')
      if (x < -1.0_real64 .or. x > 1.0_real64) then
        call set_error(ERR_DOMAIN)
        return
      end if
      r = from_radians(acos(x))
    case ('atan')
      r = from_radians(atan(x))
    case ('sinh')
      r = sinh(x)
    case ('cosh')
      r = cosh(x)
    case ('tanh')
      r = tanh(x)
    case ('asinh')
      r = asinh(x)
    case ('acosh')
      if (x < 1.0_real64) then
        call set_error(ERR_DOMAIN)
        return
      end if
      r = acosh(x)
    case ('atanh')
      if (x <= -1.0_real64 .or. x >= 1.0_real64) then
        call set_error(ERR_DOMAIN)
        return
      end if
      r = atanh(x)
    case ('floor')
      r = aint(x)
      if (r > x) r = r - 1.0_real64
    case ('ceil')
      r = aint(x)
      if (r < x) r = r + 1.0_real64
    case ('round')
      ! Halves away from zero.
      if (x >= 0.0_real64) then
        r = aint(x + 0.5_real64)
      else
        r = aint(x - 0.5_real64)
      end if
    case default
      call set_error(ERR_SYNTAX)
    end select
  end function call_function

  ! -------------------------------------------------------------------------
  ! Recursive-descent parser
  ! -------------------------------------------------------------------------

  recursive function parse_add(p) result(value)
    type(parser_t), intent(inout) :: p
    real(real64) :: value, rhs
    type(token_t) :: tok

    value = 0.0_real64
    value = parse_mul(p)
    if (err_code /= ERR_NONE) return
    do while (.true.)
      tok = peek(p)
      if (tok%kind /= TOK_PLUS .and. tok%kind /= TOK_MINUS) exit
      call advance(p)
      rhs = parse_mul(p)
      if (err_code /= ERR_NONE) return
      if (tok%kind == TOK_PLUS) then
        value = value + rhs
      else
        value = value - rhs
      end if
    end do
  end function parse_add

  recursive function parse_mul(p) result(value)
    type(parser_t), intent(inout) :: p
    real(real64) :: value, rhs
    type(token_t) :: tok

    value = 0.0_real64
    value = parse_unary(p)
    if (err_code /= ERR_NONE) return
    do while (.true.)
      tok = peek(p)
      if (tok%kind == TOK_STAR .or. tok%kind == TOK_SLASH) then
        call advance(p)
        rhs = parse_unary(p)
        if (err_code /= ERR_NONE) return
        if (tok%kind == TOK_STAR) then
          value = value * rhs
        else
          if (rhs == 0.0_real64) then
            call set_error(ERR_DIVZERO)
            return
          end if
          value = value / rhs
        end if
      else if (tok%kind == TOK_IDENT .and. trim(tok%name) == 'mod') then
        call advance(p)
        rhs = parse_unary(p)
        if (err_code /= ERR_NONE) return
        if (rhs == 0.0_real64) then
          call set_error(ERR_DIVZERO)
          return
        end if
        ! Fortran MOD has the sign of the dividend (fmod semantics).
        value = mod(value, rhs)
      else if (tok%kind == TOK_LPAREN .or. &
               (tok%kind == TOK_IDENT .and. trim(tok%name) /= 'mod')) then
        ! Implicit multiplication: 2pi, 2(3+4), 2sin(pi/2), ...
        rhs = parse_unary(p)
        if (err_code /= ERR_NONE) return
        value = value * rhs
      else
        exit
      end if
    end do
  end function parse_mul

  recursive function parse_unary(p) result(value)
    type(parser_t), intent(inout) :: p
    real(real64) :: value
    type(token_t) :: tok

    value = 0.0_real64
    tok = peek(p)
    if (tok%kind == TOK_PLUS .or. tok%kind == TOK_MINUS) then
      call advance(p)
      value = parse_unary(p)
      if (err_code /= ERR_NONE) return
      if (tok%kind == TOK_MINUS) value = -value
    else
      value = parse_power(p)
    end if
  end function parse_unary

  recursive function parse_power(p) result(value)
    type(parser_t), intent(inout) :: p
    real(real64) :: value, base, exponent

    value = 0.0_real64
    base = parse_postfix(p)
    if (err_code /= ERR_NONE) return
    if (peek_kind(p) == TOK_CARET) then
      call advance(p)
      exponent = parse_unary(p)
      if (err_code /= ERR_NONE) return
      value = power_op(base, exponent)
    else
      value = base
    end if
  end function parse_power

  recursive function parse_postfix(p) result(value)
    type(parser_t), intent(inout) :: p
    real(real64) :: value
    type(token_t) :: tok

    value = 0.0_real64
    value = parse_primary(p)
    if (err_code /= ERR_NONE) return
    do while (.true.)
      tok = peek(p)
      if (tok%kind == TOK_BANG) then
        call advance(p)
        value = factorial_op(value)
        if (err_code /= ERR_NONE) return
      else if (tok%kind == TOK_PERCENT) then
        call advance(p)
        value = value / 100.0_real64
      else
        exit
      end if
    end do
  end function parse_postfix

  recursive function parse_primary(p) result(value)
    type(parser_t), intent(inout) :: p
    real(real64) :: value, arg
    type(token_t) :: tok
    character(len=32) :: name

    value = 0.0_real64
    arg = 0.0_real64
    tok = peek(p)
    select case (tok%kind)
    case (TOK_NUMBER)
      call advance(p)
      value = tok%value
    case (TOK_LPAREN)
      call advance(p)
      value = parse_add(p)
      if (err_code /= ERR_NONE) return
      if (peek_kind(p) /= TOK_RPAREN) then
        call set_error(ERR_SYNTAX)
        return
      end if
      call advance(p)
    case (TOK_IDENT)
      name = trim(tok%name)
      call advance(p)
      select case (name)
      case ('ans')
        value = ans_value
      case ('pi')
        value = PI
      case ('e')
        value = EULER
      case ('tau')
        value = TAU
      case ('phi')
        value = PHI
      case ('sqrt', 'cbrt', 'abs', 'ln', 'log', 'log2', 'exp', &
            'sin', 'cos', 'tan', 'asin', 'acos', 'atan', &
            'sinh', 'cosh', 'tanh', 'asinh', 'acosh', 'atanh', &
            'floor', 'ceil', 'round')
        if (peek_kind(p) /= TOK_LPAREN) then
          call set_error(ERR_SYNTAX)
          return
        end if
        call advance(p)
        arg = parse_add(p)
        if (err_code /= ERR_NONE) return
        if (peek_kind(p) /= TOK_RPAREN) then
          call set_error(ERR_SYNTAX)
          return
        end if
        call advance(p)
        value = call_function(name, arg)
      case default
        call set_error(ERR_SYNTAX)
        return
      end select
    case default
      call set_error(ERR_SYNTAX)
      return
    end select
  end function parse_primary

  ! -------------------------------------------------------------------------
  ! Public evaluation / formatting entry points
  ! -------------------------------------------------------------------------

  subroutine evaluate_expression(expr, value)
    character(len=*), intent(in) :: expr
    real(real64), intent(out) :: value
    type(parser_t) :: p

    err_code = ERR_NONE
    value = 0.0_real64
    call tokenize(expr, p)
    if (err_code /= ERR_NONE) return
    if (p%ntok <= 1) then
      call set_error(ERR_SYNTAX)
      return
    end if
    value = parse_add(p)
    if (err_code /= ERR_NONE) return
    if (peek_kind(p) /= TOK_EOF) then
      call set_error(ERR_SYNTAX)
      return
    end if
    if (.not. ieee_is_finite(value)) then
      call set_error(ERR_OVERFLOW)
      return
    end if
    if (value == 0.0_real64) value = 0.0_real64
  end subroutine evaluate_expression

  subroutine format_number(x, out)
    real(real64), intent(in) :: x
    character(len=:), allocatable, intent(out) :: out
    character(len=64) :: buf
    real(real64) :: v

    v = x
    if (v == 0.0_real64) v = 0.0_real64
    write(buf, '(ES25.16E3)') v
    out = trim(adjustl(buf))
  end subroutine format_number

end module polycalc

! ===========================================================================
! Command-line driver
! ===========================================================================

program calc
  use polycalc
  use, intrinsic :: iso_fortran_env, only: real64, output_unit, error_unit
  implicit none

  integer :: nargs, i
  character(len=:), allocatable :: arg, expr, rendered
  logical :: have_expr, show_help, ok
  real(real64) :: value, flag_ans

  nargs = command_argument_count()
  have_expr = .false.
  show_help = .false.
  expr = ''
  deg_mode = .false.
  ans_value = 0.0_real64

  i = 1
  do while (i <= nargs)
    call get_arg(i, arg)
    select case (arg)
    case ('--deg')
      deg_mode = .true.
    case ('--rad')
      deg_mode = .false.
    case ('--ans')
      if (i >= nargs) call fail_with(ERR_SYNTAX)
      i = i + 1
      call get_arg(i, arg)
      call parse_real(arg, flag_ans, ok)
      if (.not. ok) call fail_with(ERR_SYNTAX)
      if (flag_ans /= flag_ans .or. abs(flag_ans) > huge(1.0_real64)) then
        call fail_with(ERR_OVERFLOW)
      end if
      ans_value = flag_ans
    case ('--help')
      show_help = .true.
    case default
      if (have_expr) call fail_with(ERR_SYNTAX)
      expr = arg
      have_expr = .true.
    end select
    i = i + 1
  end do

  if (show_help) then
    call print_help()
  else if (.not. have_expr) then
    call run_stdin()
  else
    call evaluate_expression(expr, value)
    if (err_code /= ERR_NONE) call fail_with(err_code)
    call format_number(value, rendered)
    write(output_unit, '(A)') rendered
    flush(output_unit)
  end if

contains

  subroutine get_arg(idx, out)
    integer, intent(in) :: idx
    character(len=:), allocatable, intent(out) :: out
    character(len=MAX_LINE) :: buf
    integer :: length, status

    buf = ''
    call get_command_argument(idx, buf, length=length, status=status)
    if (status /= 0 .or. length < 0) then
      out = ''
    else if (length > MAX_LINE) then
      out = trim(buf)
    else
      out = buf(1:length)
    end if
  end subroutine get_arg

  subroutine fail_with(code)
    integer, intent(in) :: code
    write(error_unit, '(A)') error_message(code)
    flush(error_unit)
    call exit(1)
  end subroutine fail_with

  subroutine print_help()
    write(output_unit, '(A)') 'Usage: calc [--deg|--rad] [--ans <value>] "<expression>"'
    write(output_unit, '(A)') '       calc [--deg|--rad] [--ans <value>] < lines'
    flush(output_unit)
  end subroutine print_help

  subroutine run_stdin()
    character(len=MAX_LINE) :: raw
    character(len=:), allocatable :: line, rendered
    real(real64) :: value
    integer :: ios

    do
      read(*, '(A)', iostat=ios) raw
      if (ios /= 0) exit
      line = trim_ws(raw)
      if (len(line) == 0) exit
      if (line(1:1) == '#') then
        call handle_directive(line)
        cycle
      end if
      call evaluate_expression(line, value)
      if (err_code /= ERR_NONE) then
        write(output_unit, '(A)') error_message(err_code)
      else
        call format_number(value, rendered)
        write(output_unit, '(A)') rendered
        ans_value = value
      end if
      flush(output_unit)
    end do
  end subroutine run_stdin

  subroutine handle_directive(line)
    character(len=*), intent(in) :: line
    character(len=:), allocatable :: lower, rest
    real(real64) :: parsed
    logical :: ok

    lower = lowercase(line)
    if (trim(lower) == '#deg') then
      deg_mode = .true.
    else if (trim(lower) == '#rad') then
      deg_mode = .false.
    else if (len(lower) >= 4) then
      if (lower(1:4) == '#ans') then
        rest = trim_ws(line(5:))
        if (len(rest) > 0) then
          call parse_real(rest, parsed, ok)
          if (ok) then
            if (parsed == 0.0_real64) parsed = 0.0_real64
            ans_value = parsed
          end if
        end if
      end if
    end if
  end subroutine handle_directive

  function lowercase(s) result(t)
    character(len=*), intent(in) :: s
    character(len=:), allocatable :: t
    integer :: i, c

    t = s
    do i = 1, len(t)
      c = iachar(t(i:i))
      if (c >= iachar('A') .and. c <= iachar('Z')) then
        t(i:i) = achar(c + 32)
      end if
    end do
  end function lowercase

end program calc
