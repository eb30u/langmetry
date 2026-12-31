using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;

namespace Polycalc
{
    public sealed class CalcException : Exception
    {
        public string Kind { get; }

        public CalcException(string kind) : base(kind)
        {
            Kind = kind;
        }
    }

    internal enum TokType
    {
        Number,
        Ident,
        Plus,
        Minus,
        Star,
        Slash,
        Caret,
        Bang,
        Percent,
        LParen,
        RParen,
        Eof
    }

    internal readonly struct Token
    {
        public TokType Type { get; }
        public string Text { get; }
        public double Value { get; }

        public Token(TokType type, string text, double value = 0.0)
        {
            Type = type;
            Text = text;
            Value = value;
        }
    }

    internal static class Tokenizer
    {
        private static bool IsDigit(char c) => c >= '0' && c <= '9';

        private static bool IsLetter(char c) => (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z');

        public static List<Token> Tokenize(string s)
        {
            var tokens = new List<Token>();
            int i = 0;
            int n = s.Length;

            while (i < n)
            {
                char c = s[i];

                if (char.IsWhiteSpace(c))
                {
                    i++;
                    continue;
                }

                if (IsDigit(c) || (c == '.' && i + 1 < n && IsDigit(s[i + 1])))
                {
                    int start = i;
                    while (i < n && IsDigit(s[i])) i++;
                    if (i < n && s[i] == '.')
                    {
                        i++;
                        while (i < n && IsDigit(s[i])) i++;
                    }

                    // Exponent only when followed by optional sign and at least one digit.
                    if (i < n && (s[i] == 'e' || s[i] == 'E'))
                    {
                        int j = i + 1;
                        if (j < n && (s[j] == '+' || s[j] == '-')) j++;
                        if (j < n && IsDigit(s[j]))
                        {
                            i = j;
                            while (i < n && IsDigit(s[i])) i++;
                        }
                    }

                    string text = s.Substring(start, i - start);
                    if (!double.TryParse(text, NumberStyles.Float, CultureInfo.InvariantCulture, out double value))
                    {
                        throw new CalcException("syntax");
                    }
                    tokens.Add(new Token(TokType.Number, text, value));
                    continue;
                }

                if (IsLetter(c))
                {
                    int start = i;
                    i++;
                    while (i < n && (IsLetter(s[i]) || IsDigit(s[i]))) i++;
                    tokens.Add(new Token(TokType.Ident, s.Substring(start, i - start)));
                    continue;
                }

                switch (c)
                {
                    case '+': tokens.Add(new Token(TokType.Plus, "+")); i++; continue;
                    case '-': tokens.Add(new Token(TokType.Minus, "-")); i++; continue;
                    case '*': tokens.Add(new Token(TokType.Star, "*")); i++; continue;
                    case '/': tokens.Add(new Token(TokType.Slash, "/")); i++; continue;
                    case '^': tokens.Add(new Token(TokType.Caret, "^")); i++; continue;
                    case '!': tokens.Add(new Token(TokType.Bang, "!")); i++; continue;
                    case '%': tokens.Add(new Token(TokType.Percent, "%")); i++; continue;
                    case '(': tokens.Add(new Token(TokType.LParen, "(")); i++; continue;
                    case ')': tokens.Add(new Token(TokType.RParen, ")")); i++; continue;
                    default:
                        throw new CalcException("syntax");
                }
            }

            tokens.Add(new Token(TokType.Eof, ""));
            return tokens;
        }
    }

    internal sealed class EvalContext
    {
        public bool Deg { get; set; }
        public double Ans { get; set; }
    }

    internal abstract class Node
    {
        public abstract double Eval(EvalContext ctx);
    }

    internal sealed class NumberNode : Node
    {
        private readonly double _value;

        public NumberNode(double value)
        {
            _value = value;
        }

        public override double Eval(EvalContext ctx) => CalcMath.Check(_value);
    }

    internal sealed class ConstNode : Node
    {
        private readonly string _name;

        public ConstNode(string name)
        {
            _name = name;
        }

        public override double Eval(EvalContext ctx)
        {
            switch (_name)
            {
                case "pi": return Math.PI;
                case "e": return Math.E;
                case "tau": return Math.Tau;
                case "phi": return (1.0 + Math.Sqrt(5.0)) / 2.0;
                case "ans": return ctx.Ans;
                default: throw new CalcException("syntax");
            }
        }
    }

    internal sealed class UnaryNode : Node
    {
        private readonly char _op;
        private readonly Node _child;

        public UnaryNode(char op, Node child)
        {
            _op = op;
            _child = child;
        }

        public override double Eval(EvalContext ctx)
        {
            double v = _child.Eval(ctx);
            if (_op == '-') return CalcMath.Check(-v);
            return v;
        }
    }

    internal sealed class BinaryNode : Node
    {
        private readonly string _op;
        private readonly Node _left;
        private readonly Node _right;

        public BinaryNode(string op, Node left, Node right)
        {
            _op = op;
            _left = left;
            _right = right;
        }

        public override double Eval(EvalContext ctx)
        {
            double a = _left.Eval(ctx);
            double b = _right.Eval(ctx);

            switch (_op)
            {
                case "+": return CalcMath.Check(a + b);
                case "-": return CalcMath.Check(a - b);
                case "*": return CalcMath.Check(a * b);
                case "/":
                    if (b == 0.0) throw new CalcException("division by zero");
                    return CalcMath.Check(a / b);
                case "mod":
                    if (b == 0.0) throw new CalcException("division by zero");
                    return CalcMath.Check(a % b);
                case "^":
                    if (a == 0.0)
                    {
                        if (b == 0.0) return 1.0;
                        if (b < 0.0) throw new CalcException("domain");
                    }
                    if (a < 0.0 && Math.Floor(b) != b) throw new CalcException("domain");
                    return CalcMath.Check(Math.Pow(a, b));
                default:
                    throw new CalcException("syntax");
            }
        }
    }

    internal sealed class PostfixNode : Node
    {
        private readonly char _op;
        private readonly Node _child;

        public PostfixNode(char op, Node child)
        {
            _op = op;
            _child = child;
        }

        public override double Eval(EvalContext ctx)
        {
            double v = _child.Eval(ctx);

            if (_op == '%')
            {
                return CalcMath.Check(v / 100.0);
            }

            // factorial
            if (v < 0.0 || v != Math.Floor(v))
            {
                throw new CalcException("domain");
            }
            if (v > 170.0)
            {
                throw new CalcException("overflow");
            }
            double result = 1.0;
            int n = (int)v;
            for (int k = 2; k <= n; k++)
            {
                result *= k;
            }
            return CalcMath.Check(result);
        }
    }

    internal sealed class FuncNode : Node
    {
        private readonly string _name;
        private readonly Node _arg;

        public FuncNode(string name, Node arg)
        {
            _name = name;
            _arg = arg;
        }

        private static double ToRad(double v, EvalContext ctx)
        {
            return ctx.Deg ? v * Math.PI / 180.0 : v;
        }

        private static double FromRad(double v, EvalContext ctx)
        {
            return ctx.Deg ? v * 180.0 / Math.PI : v;
        }

        public override double Eval(EvalContext ctx)
        {
            double v = _arg.Eval(ctx);

            switch (_name)
            {
                case "sqrt":
                    if (v < 0.0) throw new CalcException("domain");
                    return CalcMath.Check(Math.Sqrt(v));
                case "cbrt":
                    return CalcMath.Check(Math.Cbrt(v));
                case "abs":
                    return CalcMath.Check(Math.Abs(v));
                case "ln":
                    if (v <= 0.0) throw new CalcException("domain");
                    return CalcMath.Check(Math.Log(v));
                case "log":
                    if (v <= 0.0) throw new CalcException("domain");
                    return CalcMath.Check(Math.Log10(v));
                case "log2":
                    if (v <= 0.0) throw new CalcException("domain");
                    return CalcMath.Check(Math.Log2(v));
                case "exp":
                    return CalcMath.Check(Math.Exp(v));
                case "sin":
                    return CalcMath.Check(Math.Sin(ToRad(v, ctx)));
                case "cos":
                    return CalcMath.Check(Math.Cos(ToRad(v, ctx)));
                case "tan":
                    return CalcMath.Check(Math.Tan(ToRad(v, ctx)));
                case "asin":
                    if (v < -1.0 || v > 1.0) throw new CalcException("domain");
                    return CalcMath.Check(FromRad(Math.Asin(v), ctx));
                case "acos":
                    if (v < -1.0 || v > 1.0) throw new CalcException("domain");
                    return CalcMath.Check(FromRad(Math.Acos(v), ctx));
                case "atan":
                    return CalcMath.Check(FromRad(Math.Atan(v), ctx));
                case "sinh":
                    return CalcMath.Check(Math.Sinh(v));
                case "cosh":
                    return CalcMath.Check(Math.Cosh(v));
                case "tanh":
                    return CalcMath.Check(Math.Tanh(v));
                case "asinh":
                    return CalcMath.Check(Math.Asinh(v));
                case "acosh":
                    if (v < 1.0) throw new CalcException("domain");
                    return CalcMath.Check(Math.Acosh(v));
                case "atanh":
                    if (v <= -1.0 || v >= 1.0) throw new CalcException("domain");
                    return CalcMath.Check(Math.Atanh(v));
                case "floor":
                    return CalcMath.Check(Math.Floor(v));
                case "ceil":
                    return CalcMath.Check(Math.Ceiling(v));
                case "round":
                    return CalcMath.Check(Math.Round(v, MidpointRounding.AwayFromZero));
                default:
                    throw new CalcException("syntax");
            }
        }
    }

    internal sealed class Parser
    {
        private static readonly HashSet<string> Constants = new HashSet<string>
        {
            "pi", "e", "tau", "phi", "ans"
        };

        private static readonly HashSet<string> Functions = new HashSet<string>
        {
            "sqrt", "cbrt", "abs", "ln", "log", "log2", "exp",
            "sin", "cos", "tan", "asin", "acos", "atan",
            "sinh", "cosh", "tanh", "asinh", "acosh", "atanh",
            "floor", "ceil", "round"
        };

        private readonly List<Token> _tokens;
        private int _pos;

        public Parser(List<Token> tokens)
        {
            _tokens = tokens;
        }

        private Token Cur => _tokens[_pos];

        private void Advance() => _pos++;

        private static CalcException Syntax() => new CalcException("syntax");

        private bool IsImplicitStart(Token t)
        {
            if (t.Type == TokType.LParen) return true;
            if (t.Type == TokType.Ident)
            {
                if (t.Text == "mod") return false;
                return Constants.Contains(t.Text) || Functions.Contains(t.Text);
            }
            return false;
        }

        public Node Parse()
        {
            if (Cur.Type == TokType.Eof) throw Syntax();
            Node expr = ParseExpr();
            if (Cur.Type != TokType.Eof) throw Syntax();
            return expr;
        }

        private Node ParseExpr()
        {
            Node left = ParseTerm();
            while (Cur.Type == TokType.Plus || Cur.Type == TokType.Minus)
            {
                string op = Cur.Type == TokType.Plus ? "+" : "-";
                Advance();
                Node right = ParseTerm();
                left = new BinaryNode(op, left, right);
            }
            return left;
        }

        private Node ParseTerm()
        {
            Node left = ParseUnary();
            while (true)
            {
                if (Cur.Type == TokType.Star)
                {
                    Advance();
                    left = new BinaryNode("*", left, ParseUnary());
                }
                else if (Cur.Type == TokType.Slash)
                {
                    Advance();
                    left = new BinaryNode("/", left, ParseUnary());
                }
                else if (Cur.Type == TokType.Ident && Cur.Text == "mod")
                {
                    Advance();
                    left = new BinaryNode("mod", left, ParseUnary());
                }
                else if (IsImplicitStart(Cur))
                {
                    left = new BinaryNode("*", left, ParseUnary());
                }
                else
                {
                    break;
                }
            }
            return left;
        }

        private Node ParseUnary()
        {
            if (Cur.Type == TokType.Plus)
            {
                Advance();
                return new UnaryNode('+', ParseUnary());
            }
            if (Cur.Type == TokType.Minus)
            {
                Advance();
                return new UnaryNode('-', ParseUnary());
            }
            return ParsePower();
        }

        private Node ParsePower()
        {
            Node left = ParsePostfix();
            if (Cur.Type == TokType.Caret)
            {
                Advance();
                Node right = ParseUnary();
                return new BinaryNode("^", left, right);
            }
            return left;
        }

        private Node ParsePostfix()
        {
            Node node = ParsePrimary();
            while (Cur.Type == TokType.Bang || Cur.Type == TokType.Percent)
            {
                char op = Cur.Type == TokType.Bang ? '!' : '%';
                Advance();
                node = new PostfixNode(op, node);
            }
            return node;
        }

        private Node ParsePrimary()
        {
            if (Cur.Type == TokType.Number)
            {
                double v = Cur.Value;
                Advance();
                return new NumberNode(v);
            }

            if (Cur.Type == TokType.LParen)
            {
                Advance();
                Node inner = ParseExpr();
                if (Cur.Type != TokType.RParen) throw Syntax();
                Advance();
                return inner;
            }

            if (Cur.Type == TokType.Ident)
            {
                string name = Cur.Text;
                if (Constants.Contains(name))
                {
                    Advance();
                    return new ConstNode(name);
                }
                if (Functions.Contains(name))
                {
                    Advance();
                    if (Cur.Type != TokType.LParen) throw Syntax();
                    Advance();
                    Node arg = ParseExpr();
                    if (Cur.Type != TokType.RParen) throw Syntax();
                    Advance();
                    return new FuncNode(name, arg);
                }
                throw Syntax();
            }

            throw Syntax();
        }
    }

    internal static class CalcMath
    {
        internal static double Check(double v)
        {
            if (double.IsNaN(v) || double.IsInfinity(v))
            {
                throw new CalcException("overflow");
            }
            if (v == 0.0) return 0.0;
            return v;
        }
    }

    public static class Program
    {
        private static double Evaluate(string expr, bool deg, double ans)
        {
            List<Token> tokens = Tokenizer.Tokenize(expr);
            var parser = new Parser(tokens);
            Node root = parser.Parse();
            var ctx = new EvalContext { Deg = deg, Ans = ans };
            double result = root.Eval(ctx);
            return CalcMath.Check(result);
        }

        private static string Format(double v)
        {
            if (v == 0.0) return "0";
            return v.ToString("R", CultureInfo.InvariantCulture);
        }

        private static bool TryParseNumber(string s, out double value)
        {
            return double.TryParse(s, NumberStyles.Float, CultureInfo.InvariantCulture, out value);
        }

        private static int RunStdin(bool deg, double ans)
        {
            string? line;
            while ((line = Console.In.ReadLine()) != null)
            {
                string trimmed = line.Trim();
                if (trimmed.Length == 0) break;

                if (trimmed.StartsWith("#", StringComparison.Ordinal))
                {
                    string[] parts = trimmed.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
                    if (parts.Length == 0) continue;
                    if (parts[0] == "#deg")
                    {
                        deg = true;
                    }
                    else if (parts[0] == "#rad")
                    {
                        deg = false;
                    }
                    else if (parts[0] == "#ans")
                    {
                        if (parts.Length >= 2 && TryParseNumber(parts[1], out double v))
                        {
                            ans = v;
                        }
                    }
                    continue;
                }

                try
                {
                    double result = Evaluate(trimmed, deg, ans);
                    Console.WriteLine(Format(result));
                    ans = result;
                }
                catch (CalcException ex)
                {
                    Console.WriteLine("Error: " + ex.Kind);
                }
            }
            return 0;
        }

        public static int Main(string[] args)
        {
            bool deg = false;
            double ans = 0.0;
            string? expr = null;
            bool hasExpr = false;
            bool showHelp = false;

            for (int i = 0; i < args.Length; i++)
            {
                string a = args[i];
                if (a == "--deg")
                {
                    deg = true;
                }
                else if (a == "--rad")
                {
                    deg = false;
                }
                else if (a == "--ans")
                {
                    if (i + 1 >= args.Length)
                    {
                        Console.Error.WriteLine("Error: syntax");
                        return 1;
                    }
                    string s = args[++i];
                    if (!TryParseNumber(s, out ans))
                    {
                        Console.Error.WriteLine("Error: syntax");
                        return 1;
                    }
                }
                else if (a == "--help" || a == "-h")
                {
                    showHelp = true;
                }
                else
                {
                    if (hasExpr)
                    {
                        Console.Error.WriteLine("Error: syntax");
                        return 1;
                    }
                    expr = a;
                    hasExpr = true;
                }
            }

            if (showHelp && !hasExpr)
            {
                Console.WriteLine("Usage: calc [--deg] [--rad] [--ans N] [expr]");
                return 0;
            }

            if (!hasExpr)
            {
                return RunStdin(deg, ans);
            }

            try
            {
                double result = Evaluate(expr!, deg, ans);
                Console.WriteLine(Format(result));
                return 0;
            }
            catch (CalcException ex)
            {
                Console.Error.WriteLine("Error: " + ex.Kind);
                return 1;
            }
        }
    }
}
