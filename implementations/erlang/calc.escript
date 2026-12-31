#!/usr/bin/env escript
%% -*- erlang -*-

%% Polycalc engineering calculator -- OTP stdlib-only Erlang implementation.

main(Args) ->
    try parse_args(Args, #{deg => false, ans => 0.0, positional => []}) of
        help ->
            io:format("Usage: calc.escript [--deg] [--rad] [--ans N] <expr>~n"),
            halt(0);
        Opts ->
            run(Opts)
    catch
        throw:{calc_error, Kind} ->
            io:format(standard_error, "~s~n", [error_text(Kind)]),
            halt(1)
    end.

run(Opts) ->
    Deg = maps:get(deg, Opts),
    Ans = maps:get(ans, Opts),
    case lists:reverse(maps:get(positional, Opts)) of
        [] ->
            run_stdin(Deg, Ans),
            halt(0);
        Positional ->
            Expr = string:join(Positional, " "),
            case safe_evaluate(Expr, Ans, Deg) of
                {ok, Value} ->
                    io:format("~s~n", [format_number(Value)]),
                    halt(0);
                {error, Kind} ->
                    io:format(standard_error, "~s~n", [error_text(Kind)]),
                    halt(1)
            end
    end.

parse_args([], Opts) ->
    Opts;
parse_args(["--deg" | Rest], Opts) ->
    parse_args(Rest, Opts#{deg => true});
parse_args(["--rad" | Rest], Opts) ->
    parse_args(Rest, Opts#{deg => false});
parse_args(["--ans"], _Opts) ->
    fail(syntax);
parse_args(["--ans", Value | Rest], Opts) ->
    parse_args(Rest, Opts#{ans => parse_ans(Value)});
parse_args(["--help" | _], _Opts) ->
    help;
parse_args(["-h" | _], _Opts) ->
    help;
parse_args([Arg | Rest], Opts) ->
    parse_args(Rest, Opts#{positional => [Arg | maps:get(positional, Opts)]}).

parse_ans(Text0) ->
    Text = string:trim(Text0),
    {Sign, Body} =
        case Text of
            [$- | Rest] -> {-1.0, Rest};
            [$+ | Rest] -> {1.0, Rest};
            _ -> {1.0, Text}
        end,
    case tokenize(Body) of
        [{num, NumText}, {eof, ""}] when NumText =:= Body ->
            normalize_zero(Sign * parse_number(NumText));
        _ ->
            fail(syntax)
    end.

%% ---------------------------------------------------------------------------
%% Error helpers
%% ---------------------------------------------------------------------------

fail(Kind) ->
    throw({calc_error, Kind}).

error_text(syntax) ->
    "Error: syntax";
error_text(division_by_zero) ->
    "Error: division by zero";
error_text(domain) ->
    "Error: domain";
error_text(overflow) ->
    "Error: overflow".

normalize_zero(V) when V == 0.0 ->
    0.0;
normalize_zero(V) ->
    V.

format_number(V) when V == 0.0 ->
    "0";
format_number(V) ->
    float_to_list(V, [short]).

%% ---------------------------------------------------------------------------
%% Tokenizer
%% ---------------------------------------------------------------------------

tokenize(Input) ->
    tokenize(Input, []).

tokenize([], Acc) ->
    lists:reverse([{eof, ""} | Acc]);
tokenize([C | Rest], Acc)
  when C =:= $\s; C =:= $\t; C =:= $\r; C =:= $\n; C =:= $\f; C =:= $\v ->
    tokenize(Rest, Acc);
tokenize([C | _] = Input, Acc) when C >= $0, C =< $9 ->
    {NumText, Rest} = take_number(Input),
    tokenize(Rest, [{num, NumText} | Acc]);
tokenize([$., D | _] = Input, Acc) when D >= $0, D =< $9 ->
    {NumText, Rest} = take_number(Input),
    tokenize(Rest, [{num, NumText} | Acc]);
tokenize([C | _] = Input, Acc)
  when (C >= $a andalso C =< $z) orelse (C >= $A andalso C =< $Z)
       orelse C =:= $_ ->
    {Ident, Rest} = take_ident(Input, []),
    tokenize(Rest, [{ident, Ident} | Acc]);
tokenize([C | Rest], Acc)
  when C =:= $+; C =:= $-; C =:= $*; C =:= $/; C =:= $^ ->
    tokenize(Rest, [{op, C} | Acc]);
tokenize([$( | Rest], Acc) ->
    tokenize(Rest, [lparen | Acc]);
tokenize([$) | Rest], Acc) ->
    tokenize(Rest, [rparen | Acc]);
tokenize([$! | Rest], Acc) ->
    tokenize(Rest, [bang | Acc]);
tokenize([$% | Rest], Acc) ->
    tokenize(Rest, [percent | Acc]);
tokenize(_, _Acc) ->
    fail(syntax).

take_number(Input) ->
    {IntDigits, Rest1} = take_digits(Input, []),
    {FracPart, Rest2} =
        case Rest1 of
            [$. | AfterDot] ->
                {FracDigits, RestAfter} = take_digits(AfterDot, []),
                {[$. | FracDigits], RestAfter};
            _ ->
                {[], Rest1}
        end,
    {ExpPart, Rest3} = take_exponent(Rest2),
    {IntDigits ++ FracPart ++ ExpPart, Rest3}.

take_digits([D | Rest], Acc) when D >= $0, D =< $9 ->
    take_digits(Rest, [D | Acc]);
take_digits(Rest, Acc) ->
    {lists:reverse(Acc), Rest}.

take_exponent([Ch | Rest]) when Ch =:= $e; Ch =:= $E ->
    {SignChars, AfterSign} =
        case Rest of
            [$+ | Tail] -> {"+", Tail};
            [$- | Tail] -> {"-", Tail};
            _ -> {"", Rest}
        end,
    case take_digits(AfterSign, []) of
        {[], _} ->
            {[], [Ch | Rest]};
        {Digits, Rest2} ->
            {[Ch | SignChars ++ Digits], Rest2}
    end;
take_exponent(Rest) ->
    {[], Rest}.

take_ident([C | Rest], Acc)
  when (C >= $a andalso C =< $z) orelse (C >= $A andalso C =< $Z)
       orelse (C >= $0 andalso C =< $9) orelse C =:= $_ ->
    take_ident(Rest, [C | Acc]);
take_ident(Rest, Acc) ->
    {lists:reverse(Acc), Rest}.

%% ---------------------------------------------------------------------------
%% Number parsing
%% ---------------------------------------------------------------------------

parse_number(Text) ->
    Normalized = normalize_number(Text),
    try
        list_to_float(Normalized)
    catch
        error:badarg -> fail(overflow)
    end.

normalize_number(Text) ->
    Lower = string:lowercase(Text),
    {Mantissa, ExpPart} =
        case string:split(Lower, "e") of
            [M, E] -> {M, "e" ++ E};
            [M] -> {M, ""}
        end,
    Mantissa2 =
        case lists:member($., Mantissa) of
            true ->
                case Mantissa of
                    [$. | _] ->
                        "0" ++ Mantissa;
                    _ ->
                        case lists:last(Mantissa) of
                            $. -> Mantissa ++ "0";
                            _ -> Mantissa
                        end
                end;
            false ->
                Mantissa ++ ".0"
        end,
    Mantissa2 ++ ExpPart.

%% ---------------------------------------------------------------------------
%% Parser / evaluator
%% ---------------------------------------------------------------------------

evaluate(Expr, Ans, Deg) ->
    Tokens = tokenize(Expr),
    case Tokens of
        [{eof, _}] -> fail(syntax);
        _ -> ok
    end,
    State = #{ans => Ans, deg => Deg},
    {Value, Rest} = parse_add(Tokens, State),
    case Rest of
        [{eof, _}] -> normalize_zero(Value);
        _ -> fail(syntax)
    end.

safe_evaluate(Expr, Ans, Deg) ->
    try
        {ok, evaluate(Expr, Ans, Deg)}
    catch
        throw:{calc_error, Kind} -> {error, Kind};
        error:badarith -> {error, overflow}
    end.

parse_add(Tokens, State) ->
    {Value, Rest} = parse_mul(Tokens, State),
    parse_add_loop(Value, Rest, State).

parse_add_loop(Value, [{op, Op} | Rest], State) when Op =:= $+; Op =:= $- ->
    {Rhs, Rest2} = parse_mul(Rest, State),
    Value2 =
        case Op of
            $+ -> Value + Rhs;
            $- -> Value - Rhs
        end,
    parse_add_loop(Value2, Rest2, State);
parse_add_loop(Value, Rest, _State) ->
    {Value, Rest}.

parse_mul(Tokens, State) ->
    {Value, Rest} = parse_unary(Tokens, State),
    parse_mul_loop(Value, Rest, State).

parse_mul_loop(Value, [{op, Op} | Rest], State) when Op =:= $*; Op =:= $/ ->
    {Rhs, Rest2} = parse_unary(Rest, State),
    Value2 =
        case Op of
            $* -> Value * Rhs;
            $/ -> divide(Value, Rhs)
        end,
    parse_mul_loop(Value2, Rest2, State);
parse_mul_loop(Value, [{ident, "mod"} | Rest], State) ->
    {Rhs, Rest2} = parse_unary(Rest, State),
    parse_mul_loop(modulo(Value, Rhs), Rest2, State);
parse_mul_loop(Value, [lparen | _] = Rest, State) ->
    {Rhs, Rest2} = parse_unary(Rest, State),
    parse_mul_loop(Value * Rhs, Rest2, State);
parse_mul_loop(Value, [{ident, _} | _] = Rest, State) ->
    {Rhs, Rest2} = parse_unary(Rest, State),
    parse_mul_loop(Value * Rhs, Rest2, State);
parse_mul_loop(Value, Rest, _State) ->
    {Value, Rest}.

parse_unary([{op, $+} | Rest], State) ->
    parse_unary(Rest, State);
parse_unary([{op, $-} | Rest], State) ->
    {Value, Rest2} = parse_unary(Rest, State),
    {-Value, Rest2};
parse_unary(Tokens, State) ->
    parse_power(Tokens, State).

parse_power(Tokens, State) ->
    {Base, Rest} = parse_postfix(Tokens, State),
    case Rest of
        [{op, $^} | Rest2] ->
            {Exponent, Rest3} = parse_unary(Rest2, State),
            {power(Base, Exponent), Rest3};
        _ ->
            {Base, Rest}
    end.

parse_postfix(Tokens, State) ->
    {Value, Rest} = parse_primary(Tokens, State),
    parse_postfix_loop(Value, Rest).

parse_postfix_loop(Value, [bang | Rest]) ->
    parse_postfix_loop(factorial(Value), Rest);
parse_postfix_loop(Value, [percent | Rest]) ->
    parse_postfix_loop(Value / 100.0, Rest);
parse_postfix_loop(Value, Rest) ->
    {Value, Rest}.

parse_primary([{num, Text} | Rest], _State) ->
    {parse_number(Text), Rest};
parse_primary([lparen | Rest], State) ->
    {Value, Rest2} = parse_add(Rest, State),
    case Rest2 of
        [rparen | Rest3] -> {Value, Rest3};
        _ -> fail(syntax)
    end;
parse_primary([{ident, Name} | Rest], State) ->
    case Name of
        "ans" ->
            {maps:get(ans, State), Rest};
        _ ->
            case constant(Name) of
                {ok, Value} ->
                    {Value, Rest};
                error ->
                    case is_function_name(Name) of
                        true ->
                            {Arg, Rest2} = parse_function_arg(Rest, State),
                            {call_function(Name, Arg, State), Rest2};
                        false ->
                            fail(syntax)
                    end
            end
    end;
parse_primary(_, _State) ->
    fail(syntax).

parse_function_arg([lparen | Rest], State) ->
    {Arg, Rest2} = parse_add(Rest, State),
    case Rest2 of
        [rparen | Rest3] -> {Arg, Rest3};
        _ -> fail(syntax)
    end;
parse_function_arg(_, _State) ->
    fail(syntax).

constant("pi") -> {ok, 3.141592653589793};
constant("e") -> {ok, 2.718281828459045};
constant("tau") -> {ok, 6.283185307179586};
constant("phi") -> {ok, 1.618033988749895};
constant(_) -> error.

is_function_name("sqrt") -> true;
is_function_name("cbrt") -> true;
is_function_name("abs") -> true;
is_function_name("ln") -> true;
is_function_name("log") -> true;
is_function_name("log2") -> true;
is_function_name("exp") -> true;
is_function_name("sin") -> true;
is_function_name("cos") -> true;
is_function_name("tan") -> true;
is_function_name("asin") -> true;
is_function_name("acos") -> true;
is_function_name("atan") -> true;
is_function_name("sinh") -> true;
is_function_name("cosh") -> true;
is_function_name("tanh") -> true;
is_function_name("asinh") -> true;
is_function_name("acosh") -> true;
is_function_name("atanh") -> true;
is_function_name("floor") -> true;
is_function_name("ceil") -> true;
is_function_name("round") -> true;
is_function_name(_) -> false.

%% ---------------------------------------------------------------------------
%% Operations
%% ---------------------------------------------------------------------------

divide(_A, B) when B == 0.0 ->
    fail(division_by_zero);
divide(A, B) ->
    A / B.

modulo(_A, B) when B == 0.0 ->
    fail(division_by_zero);
modulo(A, B) ->
    math:fmod(A, B).

power(Base, Exponent) when Base == 0.0 ->
    if
        Exponent < 0.0 -> fail(domain);
        Exponent == 0.0 -> 1.0;
        true -> 0.0
    end;
power(Base, Exponent) when Base < 0.0 ->
    case Exponent == math:floor(Exponent) of
        true -> math:pow(Base, Exponent);
        false -> fail(domain)
    end;
power(Base, Exponent) ->
    math:pow(Base, Exponent).

factorial(X) when X < 0.0 ->
    fail(domain);
factorial(X) ->
    case X == math:floor(X) of
        false ->
            fail(domain);
        true when X > 170.0 ->
            fail(overflow);
        true ->
            float(factorial_int(trunc(X)))
    end.

factorial_int(0) -> 1;
factorial_int(1) -> 1;
factorial_int(N) -> N * factorial_int(N - 1).

round_half_away(X) when X >= 0.0 ->
    float(math:floor(X + 0.5));
round_half_away(X) ->
    float(math:ceil(X - 0.5)).

cbrt(X) when X == 0.0 ->
    0.0;
cbrt(X) when X < 0.0 ->
    -cbrt(-X);
cbrt(X) ->
    Y0 = math:pow(X, 1.0 / 3.0),
    refine_cbrt(X, Y0, 3).

refine_cbrt(_X, Y, 0) ->
    Y;
refine_cbrt(X, Y, N) ->
    refine_cbrt(X, (2.0 * Y + X / (Y * Y)) / 3.0, N - 1).

to_radians(X, #{deg := true}) ->
    X * (math:pi() / 180.0);
to_radians(X, _State) ->
    X.

from_radians(X, #{deg := true}) ->
    X * (180.0 / math:pi());
from_radians(X, _State) ->
    X.

call_function("sqrt", X, _State) ->
    if
        X < 0.0 -> fail(domain);
        true -> math:sqrt(X)
    end;
call_function("cbrt", X, _State) ->
    cbrt(X);
call_function("abs", X, _State) ->
    abs(X);
call_function("ln", X, _State) when X =< 0.0 ->
    fail(domain);
call_function("ln", X, _State) ->
    math:log(X);
call_function("log", X, _State) when X =< 0.0 ->
    fail(domain);
call_function("log", X, _State) ->
    math:log10(X);
call_function("log2", X, _State) when X =< 0.0 ->
    fail(domain);
call_function("log2", X, _State) ->
    math:log2(X);
call_function("exp", X, _State) ->
    math:exp(X);
call_function("sin", X, State) ->
    math:sin(to_radians(X, State));
call_function("cos", X, State) ->
    math:cos(to_radians(X, State));
call_function("tan", X, State) ->
    math:tan(to_radians(X, State));
call_function("asin", X, _State) when X < -1.0; X > 1.0 ->
    fail(domain);
call_function("asin", X, State) ->
    from_radians(math:asin(X), State);
call_function("acos", X, _State) when X < -1.0; X > 1.0 ->
    fail(domain);
call_function("acos", X, State) ->
    from_radians(math:acos(X), State);
call_function("atan", X, State) ->
    from_radians(math:atan(X), State);
call_function("sinh", X, _State) ->
    math:sinh(X);
call_function("cosh", X, _State) ->
    math:cosh(X);
call_function("tanh", X, _State) ->
    math:tanh(X);
call_function("asinh", X, _State) ->
    math:asinh(X);
call_function("acosh", X, _State) when X < 1.0 ->
    fail(domain);
call_function("acosh", X, _State) ->
    math:acosh(X);
call_function("atanh", X, _State) when X =< -1.0; X >= 1.0 ->
    fail(domain);
call_function("atanh", X, _State) ->
    math:atanh(X);
call_function("floor", X, _State) ->
    float(math:floor(X));
call_function("ceil", X, _State) ->
    float(math:ceil(X));
call_function("round", X, _State) ->
    round_half_away(X);
call_function(_Name, _X, _State) ->
    fail(syntax).

%% ---------------------------------------------------------------------------
%% Stdin mode
%% ---------------------------------------------------------------------------

run_stdin(Deg, Ans) ->
    case stdin_is_pipe() of
        true ->
            stdin_loop(Deg, Ans, true);
        false ->
            %% Console or NUL stdin: check for a lost empty argument before
            %% blocking on a read.
            case has_empty_argument() of
                true ->
                    io:format(standard_error, "~s~n", [error_text(syntax)]),
                    halt(1);
                false ->
                    stdin_loop(Deg, Ans, true)
            end
    end.

stdin_is_pipe() ->
    case io:getopts(standard_io) of
        Opts when is_list(Opts) ->
            proplists:get_value(stdin, Opts, false) =:= false;
        _ ->
            false
    end.

stdin_loop(Deg, Ans, First) ->
    case io:get_line(standard_io, "") of
        eof ->
            case First andalso has_empty_argument() of
                true ->
                    io:format(standard_error, "~s~n", [error_text(syntax)]),
                    halt(1);
                false ->
                    ok
            end;
        {error, _} ->
            ok;
        RawLine ->
            Line = string:trim(RawLine),
            case Line of
                "" ->
                    ok;
                [$# | _] ->
                    {Deg2, Ans2} = handle_directive(Line, Deg, Ans),
                    stdin_loop(Deg2, Ans2, false);
                _ ->
                    case safe_evaluate(Line, Ans, Deg) of
                        {ok, Value} ->
                            io:format("~s~n", [format_number(Value)]),
                            stdin_loop(Deg, Value, false);
                        {error, Kind} ->
                            io:format("~s~n", [error_text(Kind)]),
                            stdin_loop(Deg, Ans, false)
                    end
            end
    end.

%% escript.exe on Windows drops empty command-line arguments before starting
%% the Erlang VM, so `escript calc.escript ""` arrives with an empty Args list.
%% Inspect the parent escript.exe command line to distinguish an empty
%% expression from a genuine stdin-mode invocation.
has_empty_argument() ->
    case os:type() of
        {win32, _} ->
            Cmd =
                "powershell -NoProfile -NonInteractive -Command \"" ++
                "$all = Get-CimInstance Win32_Process; $id = $PID; " ++
                "$q = [string][char]34; $q = $q + $q; " ++
                "for ($i = 0; $i -lt 8 -and $id; $i++) { " ++
                "$p = $all | Where-Object { $_.ProcessId -eq $id }; " ++
                "if (-not $p) { break }; " ++
                "if ($p.Name -eq 'escript.exe') { " ++
                "if ($p.CommandLine.Contains($q)) { Write-Output 'EMPTY' }; " ++
                "break }; $id = $p.ParentProcessId }\" 2>NUL",
            Output = os:cmd(Cmd),
            string:find(Output, "EMPTY") =/= nomatch;
        _ ->
            false
    end.

handle_directive(Line, Deg, Ans) ->
    Parts = string:tokens(Line, " \t\r\n\f\v"),
    case Parts of
        [Directive | Rest] ->
            case string:lowercase(Directive) of
                "#deg" ->
                    {true, Ans};
                "#rad" ->
                    {false, Ans};
                "#ans" ->
                    case Rest of
                        [ValueText | _] ->
                            try parse_ans(ValueText) of
                                NewAns -> {Deg, NewAns}
                            catch
                                throw:{calc_error, _} -> {Deg, Ans}
                            end;
                        [] ->
                            {Deg, Ans}
                    end;
                _ ->
                    {Deg, Ans}
            end;
        [] ->
            {Deg, Ans}
    end.
