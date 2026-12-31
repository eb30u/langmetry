defmodule Polycalc.CalcError do
  @moduledoc """
  Raised for every user-facing evaluation error.

  `kind` is one of `"syntax"`, `"division by zero"`, `"domain"`, `"overflow"`.
  """
  defexception [:kind]

  @impl true
  def message(%{kind: kind}), do: "Error: #{kind}"
end

defmodule Polycalc.Tokenizer do
  @moduledoc """
  Converts an expression string into a flat token list terminated by `:eof`.

  Numbers follow the spec exponent rule: `e`/`E` starts an exponent only when
  followed by an optional sign and at least one digit. Otherwise the number
  ends before the `e`, leaving it to be tokenized as the constant `e`.
  """

  alias Polycalc.CalcError

  @type token ::
          {:number, float()}
          | {:ident, String.t()}
          | :plus
          | :minus
          | :star
          | :slash
          | :caret
          | :bang
          | :percent
          | :lparen
          | :rparen
          | :eof

  @spec tokenize(binary()) :: [token()]
  def tokenize(source) when is_binary(source), do: scan(source, [])

  defp scan(<<>>, acc), do: Enum.reverse([:eof | acc])

  defp scan(<<char, rest::binary>>, acc)
       when char in [?\s, ?\t, ?\r, ?\n, ?\f, ?\v] do
    scan(rest, acc)
  end

  defp scan(<<char, _::binary>> = source, acc) when char in ?0..?9 do
    scan_number(source, acc)
  end

  defp scan(<<?., char, _::binary>> = source, acc) when char in ?0..?9 do
    scan_number(source, acc)
  end

  defp scan(<<char, _::binary>> = source, acc)
       when char in ?a..?z or char in ?A..?Z or char == ?_ do
    {ident, rest} = take_ident(source, [])
    scan(rest, [{:ident, ident} | acc])
  end

  defp scan(<<?+, rest::binary>>, acc), do: scan(rest, [:plus | acc])
  defp scan(<<?-, rest::binary>>, acc), do: scan(rest, [:minus | acc])
  defp scan(<<?*, rest::binary>>, acc), do: scan(rest, [:star | acc])
  defp scan(<<?/, rest::binary>>, acc), do: scan(rest, [:slash | acc])
  defp scan(<<?^, rest::binary>>, acc), do: scan(rest, [:caret | acc])
  defp scan(<<?!, rest::binary>>, acc), do: scan(rest, [:bang | acc])
  defp scan(<<?%, rest::binary>>, acc), do: scan(rest, [:percent | acc])
  defp scan(<<?(, rest::binary>>, acc), do: scan(rest, [:lparen | acc])
  defp scan(<<?), rest::binary>>, acc), do: scan(rest, [:rparen | acc])

  defp scan(_source, _acc), do: raise(CalcError, kind: "syntax")

  defp scan_number(source, acc) do
    {number, rest} = take_number(source)
    scan(rest, [{:number, number} | acc])
  end

  defp take_number(source) do
    {int_part, rest} = take_digits(source, [])

    {frac_part, rest} =
      case rest do
        <<?., rest2::binary>> ->
          {digits, rest3} = take_digits(rest2, [])
          {"." <> digits, rest3}

        _ ->
          {"", rest}
      end

    {exponent, rest} = take_exponent(rest)

    mantissa =
      case {int_part, frac_part} do
        {"", frac} -> "0" <> frac
        {int, ""} -> int <> ".0"
        {int, "."} -> int <> ".0"
        {int, frac} -> int <> frac
      end

    {parse_float!(mantissa <> exponent), rest}
  end

  defp take_digits(<<char, rest::binary>>, acc) when char in ?0..?9 do
    take_digits(rest, [char | acc])
  end

  defp take_digits(rest, acc) do
    {acc |> Enum.reverse() |> :erlang.list_to_binary(), rest}
  end

  defp take_ident(<<char, rest::binary>>, acc)
       when char in ?a..?z or char in ?A..?Z or char in ?0..?9 or char == ?_ do
    take_ident(rest, [char | acc])
  end

  defp take_ident(rest, acc) do
    {acc |> Enum.reverse() |> :erlang.list_to_binary(), rest}
  end

  # Exponent only when e/E is followed by an optional sign and a digit.
  defp take_exponent(<<e, sign, digit, rest::binary>>)
       when e in [?e, ?E] and sign in [?+, ?-] and digit in ?0..?9 do
    {digits, rest2} = take_digits(<<digit, rest::binary>>, [])
    {<<e, sign>> <> digits, rest2}
  end

  defp take_exponent(<<e, digit, rest::binary>>)
       when e in [?e, ?E] and digit in ?0..?9 do
    {digits, rest2} = take_digits(<<digit, rest::binary>>, [])
    {<<e>> <> digits, rest2}
  end

  defp take_exponent(rest), do: {"", rest}

  defp parse_float!(text) do
    :erlang.binary_to_float(text)
  rescue
    ArgumentError -> raise CalcError, kind: "overflow"
  end
end

defmodule Polycalc.Parser do
  @moduledoc """
  Functional recursive-descent parser and evaluator for Polycalc expressions.

  Precedence, lowest to highest:
    binary `+ -` < binary `* / mod` (and implicit multiplication)
    < unary `+ -` < right-associative `^` < postfix `! %` < primary.
  """

  alias Polycalc.{CalcError, Tokenizer}

  @pi :math.pi()
  @e :math.exp(1.0)
  @tau 2.0 * @pi
  @phi (1.0 + :math.sqrt(5.0)) / 2.0

  @constants %{
    "pi" => @pi,
    "e" => @e,
    "tau" => @tau,
    "phi" => @phi
  }

  @functions ~w(
    sqrt cbrt abs ln log log2 exp
    sin cos tan asin acos atan
    sinh cosh tanh asinh acosh atanh
    floor ceil round
  )

  @deg_to_rad @pi / 180.0
  @rad_to_deg 180.0 / @pi

  @spec evaluate(binary(), float(), boolean()) :: float()
  def evaluate(expr, ans, deg) when is_binary(expr) and is_float(ans) and is_boolean(deg) do
    tokens = Tokenizer.tokenize(expr)
    ctx = %{ans: ans, deg: deg}

    case tokens do
      [:eof] ->
        fail("syntax")

      _ ->
        {value, rest} = parse_add(tokens, ctx)

        case rest do
          [:eof] -> finite(value)
          _ -> fail("syntax")
        end
    end
  end

  # -------------------------------------------------------------------------
  # Grammar
  # -------------------------------------------------------------------------

  defp parse_add(tokens, ctx) do
    {lhs, rest} = parse_mul(tokens, ctx)
    parse_add_loop(lhs, rest, ctx)
  end

  defp parse_add_loop(lhs, [:plus | rest], ctx) do
    {rhs, rest2} = parse_mul(rest, ctx)
    parse_add_loop(arith(fn -> lhs + rhs end), rest2, ctx)
  end

  defp parse_add_loop(lhs, [:minus | rest], ctx) do
    {rhs, rest2} = parse_mul(rest, ctx)
    parse_add_loop(arith(fn -> lhs - rhs end), rest2, ctx)
  end

  defp parse_add_loop(lhs, tokens, _ctx), do: {lhs, tokens}

  defp parse_mul(tokens, ctx) do
    {lhs, rest} = parse_unary(tokens, ctx)
    parse_mul_loop(lhs, rest, ctx)
  end

  defp parse_mul_loop(lhs, [:star | rest], ctx) do
    {rhs, rest2} = parse_unary(rest, ctx)
    parse_mul_loop(arith(fn -> lhs * rhs end), rest2, ctx)
  end

  defp parse_mul_loop(lhs, [:slash | rest], ctx) do
    {rhs, rest2} = parse_unary(rest, ctx)
    parse_mul_loop(divide(lhs, rhs), rest2, ctx)
  end

  defp parse_mul_loop(lhs, [{:ident, "mod"} | rest], ctx) do
    {rhs, rest2} = parse_unary(rest, ctx)
    parse_mul_loop(modulo(lhs, rhs), rest2, ctx)
  end

  # Implicit multiplication: `2pi`, `2(3)`, `(1)(2)`, `2sin(pi/2)`.
  defp parse_mul_loop(lhs, [:lparen | _] = tokens, ctx) do
    {rhs, rest} = parse_unary(tokens, ctx)
    parse_mul_loop(arith(fn -> lhs * rhs end), rest, ctx)
  end

  defp parse_mul_loop(lhs, [{:ident, name} | _] = tokens, ctx) when name != "mod" do
    {rhs, rest} = parse_unary(tokens, ctx)
    parse_mul_loop(arith(fn -> lhs * rhs end), rest, ctx)
  end

  defp parse_mul_loop(lhs, tokens, _ctx), do: {lhs, tokens}

  defp parse_unary([:plus | rest], ctx), do: parse_unary(rest, ctx)

  defp parse_unary([:minus | rest], ctx) do
    {value, rest2} = parse_unary(rest, ctx)
    {finite(-value), rest2}
  end

  defp parse_unary(tokens, ctx), do: parse_power(tokens, ctx)

  defp parse_power(tokens, ctx) do
    {base, rest} = parse_postfix(tokens, ctx)

    case rest do
      [:caret | rest2] ->
        {exponent, rest3} = parse_unary(rest2, ctx)
        {power(base, exponent), rest3}

      _ ->
        {base, rest}
    end
  end

  defp parse_postfix(tokens, ctx) do
    {value, rest} = parse_primary(tokens, ctx)
    parse_postfix_loop(value, rest)
  end

  defp parse_postfix_loop(value, [:bang | rest]) do
    parse_postfix_loop(factorial(value), rest)
  end

  defp parse_postfix_loop(value, [:percent | rest]) do
    parse_postfix_loop(arith(fn -> value / 100.0 end), rest)
  end

  defp parse_postfix_loop(value, tokens), do: {value, tokens}

  defp parse_primary([{:number, value} | rest], _ctx), do: {value, rest}

  defp parse_primary([:lparen | rest], ctx) do
    {value, rest2} = parse_add(rest, ctx)

    case rest2 do
      [:rparen | rest3] -> {value, rest3}
      _ -> fail("syntax")
    end
  end

  defp parse_primary([{:ident, "ans"} | rest], ctx), do: {finite(ctx.ans), rest}

  defp parse_primary([{:ident, name} | rest], ctx) when name in @functions do
    case rest do
      [:lparen | rest2] ->
        {arg, rest3} = parse_add(rest2, ctx)

        case rest3 do
          [:rparen | rest4] -> {call(name, arg, ctx), rest4}
          _ -> fail("syntax")
        end

      _ ->
        fail("syntax")
    end
  end

  defp parse_primary([{:ident, name} | rest], _ctx) do
    case @constants do
      %{^name => value} -> {value, rest}
      _ -> fail("syntax")
    end
  end

  defp parse_primary(_tokens, _ctx), do: fail("syntax")

  # -------------------------------------------------------------------------
  # Arithmetic and domain rules
  # -------------------------------------------------------------------------

  defp fail(kind), do: raise(CalcError, kind: kind)

  # Runs a float operation, turning BEAM float overflow into a CalcError.
  defp arith(fun) do
    finite(fun.())
  rescue
    ArithmeticError -> raise CalcError, kind: "overflow"
  end

  defp finite(value) when is_float(value) do
    cond do
      value != value -> raise CalcError, kind: "overflow"
      value == 0.0 -> 0.0
      true -> value
    end
  end

  defp divide(_lhs, rhs) when rhs == 0.0, do: fail("division by zero")
  defp divide(lhs, rhs), do: arith(fn -> lhs / rhs end)

  defp modulo(_lhs, rhs) when rhs == 0.0, do: fail("division by zero")
  defp modulo(lhs, rhs), do: arith(fn -> :math.fmod(lhs, rhs) end)

  defp power(base, exponent) do
    cond do
      base == 0.0 and exponent < 0.0 ->
        fail("domain")

      base < 0.0 and exponent != :math.floor(exponent) ->
        fail("domain")

      true ->
        arith(fn -> :math.pow(base, exponent) end)
    end
  end

  defp factorial(x) do
    cond do
      x < 0.0 or x != :math.floor(x) ->
        fail("domain")

      x > 170.0 ->
        fail("overflow")

      true ->
        n = trunc(x)
        product = Enum.reduce(2..n//1, 1, fn i, acc -> i * acc end)
        finite(product * 1.0)
    end
  end

  # -------------------------------------------------------------------------
  # Functions
  # -------------------------------------------------------------------------

  defp call("sqrt", x, _ctx) do
    if x < 0.0, do: fail("domain")
    arith(fn -> :math.sqrt(x) end)
  end

  defp call("cbrt", x, _ctx) do
    arith(fn ->
      if x < 0.0 do
        -:math.pow(-x, 1.0 / 3.0)
      else
        :math.pow(x, 1.0 / 3.0)
      end
    end)
  end

  defp call("abs", x, _ctx), do: finite(abs(x))

  defp call("ln", x, _ctx) do
    if x <= 0.0, do: fail("domain")
    arith(fn -> :math.log(x) end)
  end

  defp call("log", x, _ctx) do
    if x <= 0.0, do: fail("domain")
    arith(fn -> :math.log10(x) end)
  end

  defp call("log2", x, _ctx) do
    if x <= 0.0, do: fail("domain")
    arith(fn -> :math.log2(x) end)
  end

  defp call("exp", x, _ctx), do: arith(fn -> :math.exp(x) end)

  defp call("sin", x, ctx), do: arith(fn -> :math.sin(to_radians(x, ctx)) end)
  defp call("cos", x, ctx), do: arith(fn -> :math.cos(to_radians(x, ctx)) end)
  defp call("tan", x, ctx), do: arith(fn -> :math.tan(to_radians(x, ctx)) end)

  defp call("asin", x, ctx) do
    if x < -1.0 or x > 1.0, do: fail("domain")
    arith(fn -> :math.asin(x) end) |> maybe_to_degrees(ctx)
  end

  defp call("acos", x, ctx) do
    if x < -1.0 or x > 1.0, do: fail("domain")
    arith(fn -> :math.acos(x) end) |> maybe_to_degrees(ctx)
  end

  defp call("atan", x, ctx) do
    arith(fn -> :math.atan(x) end) |> maybe_to_degrees(ctx)
  end

  defp call("sinh", x, _ctx), do: arith(fn -> :math.sinh(x) end)
  defp call("cosh", x, _ctx), do: arith(fn -> :math.cosh(x) end)
  defp call("tanh", x, _ctx), do: arith(fn -> :math.tanh(x) end)

  defp call("asinh", x, _ctx), do: arith(fn -> asinh_value(x) end)

  defp call("acosh", x, _ctx) do
    if x < 1.0, do: fail("domain")
    arith(fn -> acosh_value(x) end)
  end

  defp call("atanh", x, _ctx) do
    if x <= -1.0 or x >= 1.0, do: fail("domain")
    arith(fn -> atanh_value(x) end)
  end

  defp call("floor", x, _ctx), do: arith(fn -> :math.floor(x) end)
  defp call("ceil", x, _ctx), do: arith(fn -> :math.ceil(x) end)

  defp call("round", x, _ctx) do
    arith(fn ->
      if x >= 0.0 do
        :math.floor(x + 0.5)
      else
        -:math.floor(-x + 0.5)
      end
    end)
  end

  defp call(_name, _x, _ctx), do: fail("syntax")

  defp to_radians(x, %{deg: true}), do: x * @deg_to_rad
  defp to_radians(x, %{deg: false}), do: x

  defp maybe_to_degrees(value, %{deg: true}), do: arith(fn -> value * @rad_to_deg end)
  defp maybe_to_degrees(value, %{deg: false}), do: value

  # asinh(x) = ln(x + sqrt(x^2 + 1)); odd function, so reflect negatives.
  defp asinh_value(x) when x < 0.0, do: -asinh_value(-x)

  defp asinh_value(x) when x > 1.0e150 do
    :math.log(x) + :math.log(2.0)
  end

  defp asinh_value(x), do: :math.log(x + :math.sqrt(x * x + 1.0))

  # acosh(x) = ln(x + sqrt(x^2 - 1)) for x >= 1.
  defp acosh_value(x) when x > 1.0e150 do
    :math.log(x) + :math.log(2.0)
  end

  defp acosh_value(x) do
    :math.log(x + :math.sqrt(x - 1.0) * :math.sqrt(x + 1.0))
  end

  # atanh(x) = 0.5 * ln((1 + x) / (1 - x)) for -1 < x < 1.
  defp atanh_value(x), do: 0.5 * :math.log((1.0 + x) / (1.0 - x))
end

defmodule Polycalc.CLI do
  @moduledoc """
  Command-line front end: single-shot evaluation and line-oriented stdin mode.
  """

  alias Polycalc.{CalcError, Parser}

  @usage "Usage: elixir calc.exs [--deg] [--rad] [--ans N] <expr>"

  @spec main() :: no_return() | :ok
  def main do
    case parse_args(System.argv(), false, 0.0, []) do
      :help ->
        IO.puts(@usage)

      {:ok, deg, ans, []} ->
        run_stdin(deg, ans)

      {:ok, deg, ans, positional} ->
        expr = Enum.join(positional, " ")
        value = Parser.evaluate(expr, ans, deg)
        IO.puts(format_number(value))
    end
  rescue
    error in CalcError ->
      IO.puts(:stderr, "Error: #{error.kind}")
      System.halt(1)
  end

  # -------------------------------------------------------------------------
  # Arguments
  # -------------------------------------------------------------------------

  defp parse_args([], deg, ans, positional) do
    {:ok, deg, ans, Enum.reverse(positional)}
  end

  defp parse_args(["--deg" | rest], _deg, ans, positional) do
    parse_args(rest, true, ans, positional)
  end

  defp parse_args(["--rad" | rest], _deg, ans, positional) do
    parse_args(rest, false, ans, positional)
  end

  defp parse_args(["--ans"], _deg, _ans, _positional), do: fail("syntax")

  defp parse_args(["--ans", value | rest], deg, _ans, positional) do
    parse_args(rest, deg, parse_number(value), positional)
  end

  defp parse_args([arg | _rest], _deg, _ans, _positional) when arg in ["--help", "-h"] do
    :help
  end

  defp parse_args([arg | rest], deg, ans, positional) do
    parse_args(rest, deg, ans, [arg | positional])
  end

  defp parse_number(text) do
    case Float.parse(String.trim(text)) do
      {value, ""} -> if value == 0.0, do: 0.0, else: value
      _ -> fail("syntax")
    end
  end

  defp fail(kind), do: raise(CalcError, kind: kind)

  # -------------------------------------------------------------------------
  # Stdin mode
  # -------------------------------------------------------------------------

  defp run_stdin(deg, ans) do
    case IO.gets("") do
      :eof ->
        :ok

      line when is_binary(line) ->
        trimmed = String.trim(line)

        cond do
          trimmed == "" ->
            :ok

          String.starts_with?(trimmed, "#") ->
            {next_deg, next_ans} = apply_directive(trimmed, deg, ans)
            run_stdin(next_deg, next_ans)

          true ->
            {next_deg, next_ans} = evaluate_line(trimmed, deg, ans)
            run_stdin(next_deg, next_ans)
        end

      _ ->
        :ok
    end
  end

  defp evaluate_line(line, deg, ans) do
    value = Parser.evaluate(line, ans, deg)
    IO.puts(format_number(value))
    {deg, value}
  rescue
    error in CalcError ->
      IO.puts("Error: #{error.kind}")
      {deg, ans}
  end

  defp apply_directive(line, deg, ans) do
    case String.split(line) do
      [directive | rest] ->
        case String.downcase(directive) do
          "#deg" ->
            {true, ans}

          "#rad" ->
            {false, ans}

          "#ans" ->
            case rest do
              [value | _] ->
                try do
                  {deg, parse_number(value)}
                rescue
                  CalcError -> {deg, ans}
                end

              [] ->
                {deg, ans}
            end

          _ ->
            {deg, ans}
        end

      _ ->
        {deg, ans}
    end
  end

  # -------------------------------------------------------------------------
  # Formatting
  # -------------------------------------------------------------------------

  defp format_number(value) when value == 0.0, do: "0"

  defp format_number(value) do
    if abs(value) < 1.0e16 and value == :math.floor(value) do
      Integer.to_string(trunc(value))
    else
      :erlang.float_to_binary(value, [:short])
    end
  end
end

Polycalc.CLI.main()
