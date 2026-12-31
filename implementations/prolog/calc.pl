/*  Polycalc engineering calculator â€” SWI-Prolog implementation.

    Stdlib-only, independent implementation:
      - hand-written character-level tokenizer with the e/E exponent rule
      - recursive-descent parser over the token list
      - double-precision arithmetic with explicit domain/overflow checks
      - single-shot CLI and line-oriented stdin mode
*/

:- initialization(main, main).

% ---------------------------------------------------------------------------
% Error handling
% ---------------------------------------------------------------------------

error_kind(calc_error(Kind), Kind) :- !.
error_kind(error(evaluation_error(float_overflow), _), overflow) :- !.
error_kind(error(evaluation_error(int_overflow), _), overflow) :- !.
error_kind(error(evaluation_error(zero_divisor), _), 'division by zero') :- !.
error_kind(error(evaluation_error(undefined), _), domain) :- !.
error_kind(_, overflow).

arith_kind(error(evaluation_error(float_overflow), _), overflow) :- !.
arith_kind(error(evaluation_error(int_overflow), _), overflow) :- !.
arith_kind(error(evaluation_error(zero_divisor), _), 'division by zero') :- !.
arith_kind(error(evaluation_error(undefined), _), domain) :- !.
arith_kind(_, overflow).

check_finite(Value) :-
    catch(float_class(Value, Class), _, Class = normal),
    ( (Class == infinite ; Class == nan) ->
        throw(calc_error(overflow))
    ; true
    ).

% Evaluate an arithmetic expression term, normalising integers to floats and
% mapping SWI-Prolog evaluation errors onto the calculator error kinds.
compute(Goal, Value) :-
    catch(V0 is Goal, Error, (arith_kind(Error, Kind), throw(calc_error(Kind)))),
    ( integer(V0) -> Value is float(V0) ; Value = V0 ),
    check_finite(Value).

% ---------------------------------------------------------------------------
% Tokenizer
% ---------------------------------------------------------------------------

whitespace(C) :-
    char_code(C, K),
    ( K =:= 32 ; K =:= 9 ; K =:= 10 ; K =:= 13 ; K =:= 12 ; K =:= 11 ).

digit(C) :-
    char_code(C, K),
    K >= 48,
    K =< 57.

ident_start(C) :-
    ( char_type(C, alpha) ; C == '_' ).

ident_char(C) :-
    ( char_type(C, alnum) ; C == '_' ).

tokenize(Chars, Tokens) :-
    tokenize(Chars, [], Rev),
    reverse(Rev, Tokens).

tokenize([], Acc, Acc).
tokenize([C|Cs], Acc, Out) :-
    ( whitespace(C) ->
        tokenize(Cs, Acc, Out)
    ; digit(C) ->
        read_number([C|Cs], Tok, Rest),
        tokenize(Rest, [Tok|Acc], Out)
    ; ( C == '.', Cs = [D|_], digit(D) ) ->
        read_number([C|Cs], Tok, Rest),
        tokenize(Rest, [Tok|Acc], Out)
    ; ident_start(C) ->
        read_ident([C|Cs], Tok, Rest),
        tokenize(Rest, [Tok|Acc], Out)
    ; C == '(' ->
        tokenize(Cs, [lparen|Acc], Out)
    ; C == ')' ->
        tokenize(Cs, [rparen|Acc], Out)
    ; C == '!' ->
        tokenize(Cs, [bang|Acc], Out)
    ; C == '%' ->
        tokenize(Cs, [percent|Acc], Out)
    ; ( C == '+' ; C == '-' ; C == '*' ; C == '/' ; C == '^' ) ->
        tokenize(Cs, [op(C)|Acc], Out)
    ; throw(calc_error(syntax))
    ).

take_digits([C|Cs], [C|Ds], Rest) :-
    digit(C), !,
    take_digits(Cs, Ds, Rest).
take_digits(Cs, [], Cs).

read_number(Chars, number(Value), Rest) :-
    take_digits(Chars, IntChars, R1),
    ( R1 = ['.'|R1a] ->
        take_digits(R1a, FracChars, R2)
    ; R2 = R1,
      FracChars = []
    ),
    read_exponent(R2, ExpChars, Rest),
    normalize_int_chars(IntChars, IntOut),
    normalize_frac_chars(FracChars, FracOut),
    append(IntOut, ['.'|FracOut], Mantissa),
    append(Mantissa, ExpChars, NumChars),
    atom_chars(Atom, NumChars),
    parse_number_atom(Atom, Value).

normalize_int_chars([], ['0']) :- !.
normalize_int_chars(Cs, Cs).

normalize_frac_chars([], ['0']) :- !.
normalize_frac_chars(Cs, Cs).

read_exponent([], [], []).
read_exponent([E|R], ExpChars, Rest) :-
    ( ( (E == 'e' ; E == 'E'), exponent_digits(R, ExpChars, Rest) ) ->
        true
    ; ExpChars = [],
      Rest = [E|R]
    ).

exponent_digits(R, ExpChars, Rest) :-
    ( ( R = [S|R1], (S == '+' ; S == '-'), R1 = [D|_], digit(D) ) ->
        take_digits(R1, Digits, Rest),
        ExpChars = ['e', S|Digits]
    ; ( R = [D|_], digit(D) ) ->
        take_digits(R, Digits, Rest),
        ExpChars = ['e'|Digits]
    ).

parse_number_atom(Atom, Value) :-
    catch(atom_number(Atom, Num), _, fail), !,
    ( integer(Num) -> Value is float(Num) ; Value = Num ).
parse_number_atom(_, _) :-
    throw(calc_error(overflow)).

read_ident([C|Cs], ident(Atom), Rest) :-
    take_ident_chars(Cs, More, Rest),
    atom_chars(Atom, [C|More]).

take_ident_chars([C|Cs], [C|Ds], Rest) :-
    ident_char(C), !,
    take_ident_chars(Cs, Ds, Rest).
take_ident_chars(Cs, [], Cs).

% ---------------------------------------------------------------------------
% Constants and functions
% ---------------------------------------------------------------------------

constant(pi, 3.141592653589793).
constant(e, 2.718281828459045).
constant(tau, 6.283185307179586).
constant(phi, 1.618033988749895).

function(sqrt).
function(cbrt).
function(abs).
function(ln).
function(log).
function(log2).
function(exp).
function(sin).
function(cos).
function(tan).
function(asin).
function(acos).
function(atan).
function(sinh).
function(cosh).
function(tanh).
function(asinh).
function(acosh).
function(atanh).
function(floor).
function(ceil).
function(round).

% ---------------------------------------------------------------------------
% Numeric operations
% ---------------------------------------------------------------------------

deg_to_rad(X, false, X) :- !.
deg_to_rad(X, true, Rad) :-
    compute(X * 3.141592653589793 / 180.0, Rad).

rad_to_deg(X, false, X) :- !.
rad_to_deg(X, true, Deg) :-
    compute(X * 180.0 / 3.141592653589793, Deg).

cbrt_value(X, R) :-
    ( X =:= 0.0 ->
        R = 0.0
    ; X < 0.0 ->
        compute(-((-X) ** (1.0 / 3.0)), R)
    ; compute(X ** (1.0 / 3.0), R)
    ).

trunc_value(X, N) :-
    ( X >= 0.0 -> N is floor(X) ; N is ceil(X) ).
integer_valued(X) :-
    X =:= floor(X).

power_value(Base, Exp, Result) :-
    ( Exp =:= 0.0 ->
        % Includes 0^0 = 1 per spec.
        Result = 1.0
    ; Base =:= 0.0 ->
        ( Exp < 0.0 -> throw(calc_error(domain)) ; Result = 0.0 )
    ; Base < 0.0 ->
        ( integer_valued(Exp) ->
            trunc_value(Exp, N),
            compute(abs(Base) ** Exp, Mag),
            ( (N mod 2) =\= 0 -> compute(-Mag, Result) ; Result = Mag )
        ; throw(calc_error(domain))
        )
    ; compute(Base ** Exp, Result)
    ).

mod_value(A, B, R) :-
    % fmod semantics: remainder with the sign of the dividend.
    compute(A / B, Quotient),
    trunc_value(Quotient, Q),
    compute(A - Q * B, R).

factorial_value(X, R) :-
    ( X < 0.0 ->
        throw(calc_error(domain))
    ; X =:= floor(X) ->
        true
    ; throw(calc_error(domain))
    ),
    ( X > 170.0 ->
        throw(calc_error(overflow))
    ; trunc_value(X, N),
      factorial_loop(N, 1.0, R0),
      check_finite(R0),
      R = R0
    ).

factorial_loop(0, Acc, Acc) :- !.
factorial_loop(N, Acc, Result) :-
    N > 0,
    Acc1 is Acc * float(N),
    N1 is N - 1,
    factorial_loop(N1, Acc1, Result).

round_away(X, R) :-
    ( X >= 0.0 ->
        compute(floor(X + 0.5), R)
    ; compute(ceil(X - 0.5), R)
    ).

apply_function(sqrt, X, _, R) :- !,
    ( X < 0.0 -> throw(calc_error(domain)) ; compute(sqrt(X), R) ).
apply_function(cbrt, X, _, R) :- !,
    cbrt_value(X, R).
apply_function(abs, X, _, R) :- !,
    compute(abs(X), R).
apply_function(ln, X, _, R) :- !,
    ( X =< 0.0 -> throw(calc_error(domain)) ; compute(log(X), R) ).
apply_function(log, X, _, R) :- !,
    ( X =< 0.0 -> throw(calc_error(domain)) ; compute(log(X) / log(10.0), R) ).
apply_function(log2, X, _, R) :- !,
    ( X =< 0.0 -> throw(calc_error(domain)) ; compute(log(X) / log(2.0), R) ).
apply_function(exp, X, _, R) :- !,
    compute(exp(X), R).
apply_function(sin, X, Deg, R) :- !,
    deg_to_rad(X, Deg, Rad),
    compute(sin(Rad), R).
apply_function(cos, X, Deg, R) :- !,
    deg_to_rad(X, Deg, Rad),
    compute(cos(Rad), R).
apply_function(tan, X, Deg, R) :- !,
    deg_to_rad(X, Deg, Rad),
    compute(tan(Rad), R).
apply_function(asin, X, Deg, R) :- !,
    ( (X < -1.0 ; X > 1.0) -> throw(calc_error(domain)) ; true ),
    compute(asin(X), V),
    rad_to_deg(V, Deg, R).
apply_function(acos, X, Deg, R) :- !,
    ( (X < -1.0 ; X > 1.0) -> throw(calc_error(domain)) ; true ),
    compute(acos(X), V),
    rad_to_deg(V, Deg, R).
apply_function(atan, X, Deg, R) :- !,
    compute(atan(X), V),
    rad_to_deg(V, Deg, R).
apply_function(sinh, X, _, R) :- !,
    compute(sinh(X), R).
apply_function(cosh, X, _, R) :- !,
    compute(cosh(X), R).
apply_function(tanh, X, _, R) :- !,
    compute(tanh(X), R).
apply_function(asinh, X, _, R) :- !,
    compute(asinh(X), R).
apply_function(acosh, X, _, R) :- !,
    ( X < 1.0 -> throw(calc_error(domain)) ; compute(acosh(X), R) ).
apply_function(atanh, X, _, R) :- !,
    ( (X =< -1.0 ; X >= 1.0) -> throw(calc_error(domain)) ; compute(atanh(X), R) ).
apply_function(floor, X, _, R) :- !,
    compute(floor(X), R).
apply_function(ceil, X, _, R) :- !,
    compute(ceil(X), R).
apply_function(round, X, _, R) :- !,
    round_away(X, R).

% ---------------------------------------------------------------------------
% Recursive-descent parser / evaluator
% ---------------------------------------------------------------------------

evaluate(Expr, Ans, Deg, Result) :-
    catch(evaluate_raw(Expr, Ans, Deg, Result),
          Error,
          (error_kind(Error, Kind), throw(calc_error(Kind)))).

evaluate_raw(Expr, Ans, Deg, Result) :-
    string_chars(Expr, Chars),
    tokenize(Chars, Tokens),
    ( Tokens == [] -> throw(calc_error(syntax)) ; true ),
    parse_add(ctx(Ans, Deg), Tokens, Value, Rest),
    ( Rest == [] -> true ; throw(calc_error(syntax)) ),
    check_finite(Value),
    ( Value =:= 0.0 -> Result = 0.0 ; Result = Value ).

parse_add(Ctx, Tokens, Value, Rest) :-
    parse_mul(Ctx, Tokens, V0, R0),
    parse_add_rest(Ctx, R0, V0, Value, Rest).

parse_add_rest(Ctx, [op(Op)|Ts], Acc, Value, Rest) :-
    ( Op == '+' ; Op == '-' ), !,
    parse_mul(Ctx, Ts, Rhs, R1),
    ( Op == '+' -> compute(Acc + Rhs, V) ; compute(Acc - Rhs, V) ),
    parse_add_rest(Ctx, R1, V, Value, Rest).
parse_add_rest(_, Ts, Value, Value, Ts).

parse_mul(Ctx, Tokens, Value, Rest) :-
    parse_unary(Ctx, Tokens, V0, R0),
    parse_mul_rest(Ctx, R0, V0, Value, Rest).

parse_mul_rest(Ctx, [op(Op)|Ts], Acc, Value, Rest) :-
    ( Op == '*' ; Op == '/' ), !,
    parse_unary(Ctx, Ts, Rhs, R1),
    ( Op == '*' ->
        compute(Acc * Rhs, V)
    ; Rhs =:= 0.0 ->
        throw(calc_error('division by zero'))
    ; compute(Acc / Rhs, V)
    ),
    parse_mul_rest(Ctx, R1, V, Value, Rest).
parse_mul_rest(Ctx, [ident(mod)|Ts], Acc, Value, Rest) :- !,
    parse_unary(Ctx, Ts, Rhs, R1),
    ( Rhs =:= 0.0 ->
        throw(calc_error('division by zero'))
    ; mod_value(Acc, Rhs, V)
    ),
    parse_mul_rest(Ctx, R1, V, Value, Rest).
parse_mul_rest(Ctx, Ts, Acc, Value, Rest) :-
    implicit_start(Ts), !,
    parse_unary(Ctx, Ts, Rhs, R1),
    compute(Acc * Rhs, V),
    parse_mul_rest(Ctx, R1, V, Value, Rest).
parse_mul_rest(_, Ts, Value, Value, Ts).

implicit_start([lparen|_]).
implicit_start([ident(Name)|_]) :-
    Name \== mod.

parse_unary(Ctx, [op(-)|Ts], Value, Rest) :- !,
    parse_unary(Ctx, Ts, V, Rest),
    compute(-V, Value).
parse_unary(Ctx, [op(+)|Ts], Value, Rest) :- !,
    parse_unary(Ctx, Ts, Value, Rest).
parse_unary(Ctx, Tokens, Value, Rest) :-
    parse_power(Ctx, Tokens, Value, Rest).

parse_power(Ctx, Tokens, Value, Rest) :-
    parse_postfix(Ctx, Tokens, Base, R0),
    ( R0 = [op(^)|Ts] ->
        parse_unary(Ctx, Ts, Exp, Rest),
        power_value(Base, Exp, Value)
    ; Value = Base,
      Rest = R0
    ).

parse_postfix(Ctx, Tokens, Value, Rest) :-
    parse_primary(Ctx, Tokens, V0, R0),
    parse_postfix_rest(Ctx, R0, V0, Value, Rest).

parse_postfix_rest(Ctx, [bang|Ts], Acc, Value, Rest) :- !,
    factorial_value(Acc, V),
    parse_postfix_rest(Ctx, Ts, V, Value, Rest).
parse_postfix_rest(Ctx, [percent|Ts], Acc, Value, Rest) :- !,
    compute(Acc / 100.0, V),
    parse_postfix_rest(Ctx, Ts, V, Value, Rest).
parse_postfix_rest(_, Ts, Value, Value, Ts).

parse_primary(_, [number(V)|Ts], V, Ts) :- !.
parse_primary(Ctx, [lparen|Ts], Value, Rest) :- !,
    parse_add(Ctx, Ts, Value, R1),
    ( R1 = [rparen|Rest] -> true ; throw(calc_error(syntax)) ).
parse_primary(Ctx, [ident(Name)|Ts], Value, Rest) :- !,
    ( Name == ans ->
        Ctx = ctx(Ans, _),
        Value = Ans,
        Rest = Ts
    ; constant(Name, C) ->
        Value = C,
        Rest = Ts
    ; function(Name) ->
        ( Ts = [lparen|Ts1] -> true ; throw(calc_error(syntax)) ),
        parse_add(Ctx, Ts1, Arg, R1),
        ( R1 = [rparen|Rest] -> true ; throw(calc_error(syntax)) ),
        Ctx = ctx(_, Deg),
        apply_function(Name, Arg, Deg, Value)
    ; throw(calc_error(syntax))
    ).
parse_primary(_, _, _, _) :-
    throw(calc_error(syntax)).

% ---------------------------------------------------------------------------
% Result formatting
% ---------------------------------------------------------------------------

format_result(Value, Text) :-
    ( Value =:= 0.0 ->
        Text = "0"
    ; format(string(Text), "~17g", [Value])
    ).

% ---------------------------------------------------------------------------
% Command line interface
% ---------------------------------------------------------------------------

main :-
    current_prolog_flag(argv, Args),
    catch(run_cli(Args), calc_error(Kind), report_error_and_halt(Kind)).

report_error_and_halt(Kind) :-
    format(user_error, "Error: ~w~n", [Kind]),
    flush_output(user_error),
    halt(1).

run_cli(Args) :-
    parse_args(Args, Deg, Ans, Positionals),
    ( Positionals == [] ->
        stdin_loop(Deg, Ans),
        halt(0)
    ; atomic_list_concat(Positionals, ' ', ExprAtom),
      atom_string(ExprAtom, Expr),
      evaluate(Expr, Ans, Deg, Result),
      format_result(Result, Text),
      writeln(Text),
      flush_output(user_output),
      halt(0)
    ).

parse_args(Args, Deg, Ans, Positionals) :-
    parse_args_loop(Args, false, 0.0, [], Deg, Ans, RevPos),
    reverse(RevPos, Positionals).

parse_args_loop([], Deg, Ans, Pos, Deg, Ans, Pos).
parse_args_loop(['--deg'|As], _, Ans, Pos, Deg, AnsOut, PosOut) :- !,
    parse_args_loop(As, true, Ans, Pos, Deg, AnsOut, PosOut).
parse_args_loop(['--rad'|As], _, Ans, Pos, Deg, AnsOut, PosOut) :- !,
    parse_args_loop(As, false, Ans, Pos, Deg, AnsOut, PosOut).
parse_args_loop(['--ans'|As], Deg, _, Pos, DegOut, AnsOut, PosOut) :- !,
    ( As = [Value|Rest] ->
        parse_ans(Value, A),
        parse_args_loop(Rest, Deg, A, Pos, DegOut, AnsOut, PosOut)
    ; throw(calc_error(syntax))
    ).
parse_args_loop([Flag|_], _, _, _, _, _, _) :-
    ( Flag == '--help' ; Flag == '-h' ), !,
    writeln("Usage: calc.pl [--deg|--rad] [--ans N] <expr>"),
    halt(0).
parse_args_loop([Arg|As], Deg, Ans, Pos, DegOut, AnsOut, PosOut) :-
    parse_args_loop(As, Deg, Ans, [Arg|Pos], DegOut, AnsOut, PosOut).

parse_ans(Value, Ans) :-
    ( atom(Value) -> Atom = Value ; atom_string(Atom, Value) ),
    catch(atom_number(Atom, Num), _, fail), !,
    ( integer(Num) -> Ans is float(Num) ; Ans = Num ).
parse_ans(_, _) :-
    throw(calc_error(syntax)).

% ---------------------------------------------------------------------------
% Stdin mode
% ---------------------------------------------------------------------------

stdin_loop(Deg, Ans) :-
    read_line_to_string(user_input, Line),
    ( Line == end_of_file ->
        true
    ; split_string(Line, "", " \t\r\n", [Trimmed]),
      ( Trimmed == "" ->
          true
      ; string_chars(Trimmed, ['#'|_]) ->
          handle_directive(Trimmed, Deg, Ans, Deg1, Ans1),
          stdin_loop(Deg1, Ans1)
      ; stdin_eval(Trimmed, Deg, Ans, Ans1),
          stdin_loop(Deg, Ans1)
      )
    ).

handle_directive(Line, Deg, Ans, Deg1, Ans1) :-
    split_string(Line, " \t\r\n", " \t\r\n", [Directive|Parts]),
    string_lower(Directive, Lower),
    ( Lower == "#deg" ->
        Deg1 = true,
        Ans1 = Ans
    ; Lower == "#rad" ->
        Deg1 = false,
        Ans1 = Ans
    ; Lower == "#ans", Parts = [Value|_] ->
        ( catch(parse_ans_text(Value, NewAns), _, fail) ->
            Ans1 = NewAns
        ; Ans1 = Ans
        ),
        Deg1 = Deg
    ; Deg1 = Deg,
      Ans1 = Ans
    ).

parse_ans_text(Text, Ans) :-
    atom_string(Atom, Text),
    atom_number(Atom, Num),
    ( integer(Num) -> Ans is float(Num) ; Ans = Num ).

stdin_eval(Text, Deg, Ans, AnsOut) :-
    catch(evaluate(Text, Ans, Deg, Result), calc_error(Kind), true),
    ( var(Kind) ->
        format_result(Result, Out),
        writeln(Out),
        flush_output(user_output),
        AnsOut = Result
    ; format("Error: ~w~n", [Kind]),
      flush_output(user_output),
      AnsOut = Ans
    ).
