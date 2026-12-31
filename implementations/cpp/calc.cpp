// Polycalc — C++17 implementation
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <iomanip>
#include <iostream>
#include <memory>
#include <sstream>
#include <string>
#include <vector>

namespace {

constexpr double PI = 3.141592653589793238462643383279502884;
constexpr double E_CONST = 2.718281828459045235360287471352662498;
constexpr double TAU = 6.283185307179586476925286766559005768;
constexpr double PHI = 1.618033988749894848204586834365638118;

struct CalcError {
    const char *kind;
};

[[noreturn]] void fail(const char *kind) {
    throw CalcError{kind};
}

double checkFinite(double v) {
    if (!std::isfinite(v)) fail("overflow");
    return v;
}

bool isSpaceChar(char c) {
    return c == ' ' || c == '\t' || c == '\r' || c == '\n' || c == '\v' || c == '\f';
}

bool isDigitChar(char c) {
    return c >= '0' && c <= '9';
}

bool isAlphaChar(char c) {
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_';
}

bool isAlnumChar(char c) {
    return isAlphaChar(c) || isDigitChar(c);
}

bool isConstantName(const std::string &s) {
    return s == "pi" || s == "e" || s == "tau" || s == "phi" || s == "ans";
}

bool isFunctionName(const std::string &s) {
    static const char *names[] = {
        "sqrt", "cbrt", "abs", "ln", "log", "log2", "exp",
        "sin", "cos", "tan", "asin", "acos", "atan",
        "sinh", "cosh", "tanh", "asinh", "acosh", "atanh",
        "floor", "ceil", "round"
    };
    for (const char *n : names) {
        if (s == n) return true;
    }
    return false;
}

/* ---------------- tokenizer ---------------- */

enum class TokType {
    Num, Ident, Plus, Minus, Star, Slash, Caret,
    LParen, RParen, Bang, Percent, End
};

struct Token {
    TokType type;
    double num = 0.0;
    std::string text;
};

std::vector<Token> tokenize(const std::string &src) {
    std::vector<Token> out;
    size_t i = 0;
    const size_t n = src.size();

    while (i < n) {
        char c = src[i];
        if (isSpaceChar(c)) {
            ++i;
            continue;
        }

        if (isDigitChar(c) || (c == '.' && i + 1 < n && isDigitChar(src[i + 1]))) {
            size_t start = i;
            while (i < n && isDigitChar(src[i])) ++i;
            if (i < n && src[i] == '.') {
                ++i;
                while (i < n && isDigitChar(src[i])) ++i;
            }
            // Exponent: e/E followed by optional sign and at least one digit.
            if (i < n && (src[i] == 'e' || src[i] == 'E')) {
                size_t j = i + 1;
                if (j < n && (src[j] == '+' || src[j] == '-')) ++j;
                if (j < n && isDigitChar(src[j])) {
                    i = j;
                    while (i < n && isDigitChar(src[i])) ++i;
                }
            }
            std::string text = src.substr(start, i - start);
            char *endp = nullptr;
            double val = std::strtod(text.c_str(), &endp);
            if (endp == text.c_str()) fail("syntax");
            Token t;
            t.type = TokType::Num;
            t.num = val;
            out.push_back(t);
            continue;
        }

        if (isAlphaChar(c)) {
            size_t start = i;
            while (i < n && isAlnumChar(src[i])) ++i;
            Token t;
            t.type = TokType::Ident;
            t.text = src.substr(start, i - start);
            out.push_back(t);
            continue;
        }

        TokType type;
        switch (c) {
            case '+': type = TokType::Plus; break;
            case '-': type = TokType::Minus; break;
            case '*': type = TokType::Star; break;
            case '/': type = TokType::Slash; break;
            case '^': type = TokType::Caret; break;
            case '(': type = TokType::LParen; break;
            case ')': type = TokType::RParen; break;
            case '!': type = TokType::Bang; break;
            case '%': type = TokType::Percent; break;
            default: fail("syntax");
        }
        ++i;
        Token t;
        t.type = type;
        out.push_back(t);
    }

    Token endTok;
    endTok.type = TokType::End;
    out.push_back(endTok);
    return out;
}

/* ---------------- AST ---------------- */

enum class NodeKind { Number, Const, Unary, Binary, Postfix, Call };

struct Node {
    NodeKind kind;
    double value = 0.0;
    char op = 0;
    std::string name;
    std::unique_ptr<Node> left;
    std::unique_ptr<Node> right;
};

using NodePtr = std::unique_ptr<Node>;

NodePtr makeNode(NodeKind kind) {
    NodePtr n(new Node());
    n->kind = kind;
    return n;
}

/* ---------------- parser ---------------- */

class Parser {
public:
    explicit Parser(std::vector<Token> tokens) : toks_(std::move(tokens)), pos_(0) {}

    NodePtr parse() {
        if (cur().type == TokType::End) fail("syntax");
        NodePtr node = parseExpr();
        if (cur().type != TokType::End) fail("syntax");
        return node;
    }

private:
    std::vector<Token> toks_;
    size_t pos_;

    const Token &cur() const { return toks_[pos_]; }
    const Token &prev() const { return toks_[pos_ - 1]; }

    bool endsValue(const Token &t) const {
        if (t.type == TokType::Num || t.type == TokType::RParen) return true;
        if (t.type == TokType::Ident && isConstantName(t.text)) return true;
        return false;
    }

    NodePtr parseExpr() {
        NodePtr left = parseTerm();
        while (cur().type == TokType::Plus || cur().type == TokType::Minus) {
            char op = (cur().type == TokType::Plus) ? '+' : '-';
            ++pos_;
            NodePtr right = parseTerm();
            NodePtr node = makeNode(NodeKind::Binary);
            node->op = op;
            node->left = std::move(left);
            node->right = std::move(right);
            left = std::move(node);
        }
        return left;
    }

    NodePtr parseTerm() {
        NodePtr left = parseUnary();
        for (;;) {
            TokType tt = cur().type;
            if (tt == TokType::Star || tt == TokType::Slash) {
                char op = (tt == TokType::Star) ? '*' : '/';
                ++pos_;
                NodePtr right = parseUnary();
                NodePtr node = makeNode(NodeKind::Binary);
                node->op = op;
                node->left = std::move(left);
                node->right = std::move(right);
                left = std::move(node);
                continue;
            }
            if (tt == TokType::Ident && cur().text == "mod") {
                ++pos_;
                NodePtr right = parseUnary();
                NodePtr node = makeNode(NodeKind::Binary);
                node->op = 'm';
                node->left = std::move(left);
                node->right = std::move(right);
                left = std::move(node);
                continue;
            }
            // Implicit multiplication: left ends with number/constant/) and
            // right starts with constant/function/(.
            if ((tt == TokType::LParen || tt == TokType::Ident) && endsValue(prev())) {
                NodePtr right = parseUnary();
                NodePtr node = makeNode(NodeKind::Binary);
                node->op = '*';
                node->left = std::move(left);
                node->right = std::move(right);
                left = std::move(node);
                continue;
            }
            break;
        }
        return left;
    }

    NodePtr parseUnary() {
        if (cur().type == TokType::Plus || cur().type == TokType::Minus) {
            char op = (cur().type == TokType::Plus) ? '+' : '-';
            ++pos_;
            NodePtr operand = parseUnary();
            NodePtr node = makeNode(NodeKind::Unary);
            node->op = op;
            node->left = std::move(operand);
            return node;
        }
        return parsePower();
    }

    NodePtr parsePower() {
        NodePtr base = parsePostfix();
        if (cur().type == TokType::Caret) {
            ++pos_;
            NodePtr exponent = parseUnary();
            NodePtr node = makeNode(NodeKind::Binary);
            node->op = '^';
            node->left = std::move(base);
            node->right = std::move(exponent);
            return node;
        }
        return base;
    }

    NodePtr parsePostfix() {
        NodePtr node = parsePrimary();
        while (cur().type == TokType::Bang || cur().type == TokType::Percent) {
            char op = (cur().type == TokType::Bang) ? '!' : '%';
            ++pos_;
            NodePtr p = makeNode(NodeKind::Postfix);
            p->op = op;
            p->left = std::move(node);
            node = std::move(p);
        }
        return node;
    }

    NodePtr parsePrimary() {
        const Token &t = cur();
        if (t.type == TokType::Num) {
            ++pos_;
            NodePtr node = makeNode(NodeKind::Number);
            node->value = t.num;
            return node;
        }
        if (t.type == TokType::LParen) {
            ++pos_;
            NodePtr inner = parseExpr();
            if (cur().type != TokType::RParen) fail("syntax");
            ++pos_;
            return inner;
        }
        if (t.type == TokType::Ident) {
            std::string name = t.text;
            ++pos_;
            if (isConstantName(name)) {
                NodePtr node = makeNode(NodeKind::Const);
                node->name = name;
                return node;
            }
            if (isFunctionName(name)) {
                if (cur().type != TokType::LParen) fail("syntax");
                ++pos_;
                NodePtr arg = parseExpr();
                if (cur().type != TokType::RParen) fail("syntax");
                ++pos_;
                NodePtr node = makeNode(NodeKind::Call);
                node->name = name;
                node->left = std::move(arg);
                return node;
            }
            fail("syntax");
        }
        fail("syntax");
    }
};

/* ---------------- evaluator ---------------- */

struct EvalContext {
    bool deg = false;
    double ans = 0.0;
};

double applyFunction(const std::string &name, double x, const EvalContext &ctx) {
    const double degToRad = PI / 180.0;
    const double radToDeg = 180.0 / PI;

    if (name == "sqrt") {
        if (x < 0.0) fail("domain");
        return std::sqrt(x);
    }
    if (name == "cbrt") return std::cbrt(x);
    if (name == "abs") return std::fabs(x);
    if (name == "ln") {
        if (x <= 0.0) fail("domain");
        return std::log(x);
    }
    if (name == "log") {
        if (x <= 0.0) fail("domain");
        return std::log10(x);
    }
    if (name == "log2") {
        if (x <= 0.0) fail("domain");
        return std::log2(x);
    }
    if (name == "exp") return std::exp(x);
    if (name == "sin") return std::sin(ctx.deg ? x * degToRad : x);
    if (name == "cos") return std::cos(ctx.deg ? x * degToRad : x);
    if (name == "tan") return std::tan(ctx.deg ? x * degToRad : x);
    if (name == "asin") {
        if (x < -1.0 || x > 1.0) fail("domain");
        double r = std::asin(x);
        return ctx.deg ? r * radToDeg : r;
    }
    if (name == "acos") {
        if (x < -1.0 || x > 1.0) fail("domain");
        double r = std::acos(x);
        return ctx.deg ? r * radToDeg : r;
    }
    if (name == "atan") {
        double r = std::atan(x);
        return ctx.deg ? r * radToDeg : r;
    }
    if (name == "sinh") return std::sinh(x);
    if (name == "cosh") return std::cosh(x);
    if (name == "tanh") return std::tanh(x);
    if (name == "asinh") return std::asinh(x);
    if (name == "acosh") {
        if (x < 1.0) fail("domain");
        return std::acosh(x);
    }
    if (name == "atanh") {
        if (x <= -1.0 || x >= 1.0) fail("domain");
        return std::atanh(x);
    }
    if (name == "floor") return std::floor(x);
    if (name == "ceil") return std::ceil(x);
    if (name == "round") return std::round(x);
    fail("syntax");
}

double eval(const Node *node, const EvalContext &ctx) {
    switch (node->kind) {
        case NodeKind::Number:
            return checkFinite(node->value);

        case NodeKind::Const: {
            if (node->name == "pi") return PI;
            if (node->name == "e") return E_CONST;
            if (node->name == "tau") return TAU;
            if (node->name == "phi") return PHI;
            if (node->name == "ans") return ctx.ans;
            fail("syntax");
        }

        case NodeKind::Unary: {
            double v = eval(node->left.get(), ctx);
            if (node->op == '-') v = -v;
            return checkFinite(v);
        }

        case NodeKind::Postfix: {
            double v = eval(node->left.get(), ctx);
            if (node->op == '%') {
                return checkFinite(v / 100.0);
            }
            if (node->op == '!') {
                if (v < 0.0 || v != std::floor(v)) fail("domain");
                if (v > 170.0) fail("overflow");
                double r = 1.0;
                int n = static_cast<int>(v);
                for (int i = 2; i <= n; ++i) r *= static_cast<double>(i);
                return checkFinite(r);
            }
            fail("syntax");
        }

        case NodeKind::Binary: {
            double a = eval(node->left.get(), ctx);
            double b = eval(node->right.get(), ctx);
            char op = node->op;
            if (op == '+') return checkFinite(a + b);
            if (op == '-') return checkFinite(a - b);
            if (op == '*') return checkFinite(a * b);
            if (op == '/') {
                if (b == 0.0) fail("division by zero");
                return checkFinite(a / b);
            }
            if (op == 'm') {
                if (b == 0.0) fail("division by zero");
                return checkFinite(std::fmod(a, b));
            }
            if (op == '^') {
                if (a == 0.0 && b < 0.0) fail("domain");
                if (a < 0.0 && std::floor(b) != b) fail("domain");
                return checkFinite(std::pow(a, b));
            }
            fail("syntax");
        }

        case NodeKind::Call: {
            double arg = eval(node->left.get(), ctx);
            double r = applyFunction(node->name, arg, ctx);
            return checkFinite(r);
        }
    }
    fail("syntax");
}

/* ---------------- helpers ---------------- */

std::string formatResult(double v) {
    if (v == 0.0) v = 0.0; // normalize negative zero
    std::ostringstream oss;
    oss << std::setprecision(17) << v;
    return oss.str();
}

bool parseNumberString(const std::string &s, double &out) {
    size_t a = 0, b = s.size();
    while (a < b && isSpaceChar(s[a])) ++a;
    while (b > a && isSpaceChar(s[b - 1])) --b;
    if (a == b) return false;
    std::string trimmed = s.substr(a, b - a);
    char *endp = nullptr;
    double v = std::strtod(trimmed.c_str(), &endp);
    if (endp != trimmed.c_str() + trimmed.size()) return false;
    if (!std::isfinite(v)) return false;
    out = v;
    return true;
}

double evaluateExpression(const std::string &expr, const EvalContext &ctx) {
    std::vector<Token> tokens = tokenize(expr);
    Parser parser(std::move(tokens));
    NodePtr ast = parser.parse();
    return eval(ast.get(), ctx);
}

int runSingle(const std::string &expr, const EvalContext &ctx) {
    try {
        double result = evaluateExpression(expr, ctx);
        std::cout << formatResult(result) << "\n";
        return 0;
    } catch (const CalcError &e) {
        std::cerr << "Error: " << e.kind << "\n";
        return 1;
    }
}

int runStdin(EvalContext ctx) {
    std::string line;
    while (std::getline(std::cin, line)) {
        size_t a = 0, b = line.size();
        while (a < b && isSpaceChar(line[a])) ++a;
        while (b > a && isSpaceChar(line[b - 1])) --b;
        if (a == b) break; // blank line terminates session
        std::string trimmed = line.substr(a, b - a);

        if (!trimmed.empty() && trimmed[0] == '#') {
            if (trimmed == "#deg") {
                ctx.deg = true;
            } else if (trimmed == "#rad") {
                ctx.deg = false;
            } else if (trimmed.rfind("#ans", 0) == 0 &&
                       (trimmed.size() == 4 || isSpaceChar(trimmed[4]))) {
                double v = 0.0;
                if (parseNumberString(trimmed.substr(4), v)) ctx.ans = v;
            }
            continue; // directives produce no output
        }

        try {
            double result = evaluateExpression(trimmed, ctx);
            std::cout << formatResult(result) << "\n";
            ctx.ans = result;
        } catch (const CalcError &e) {
            std::cout << "Error: " << e.kind << "\n";
        }
    }
    return 0;
}

} // namespace

int main(int argc, char **argv) {
    EvalContext ctx;
    bool hasExpr = false;
    std::string expr;

    for (int i = 1; i < argc; ++i) {
        std::string arg = argv[i];
        if (arg == "--deg") {
            ctx.deg = true;
        } else if (arg == "--rad") {
            ctx.deg = false;
        } else if (arg == "--ans") {
            if (i + 1 >= argc) {
                std::cerr << "Error: syntax\n";
                return 1;
            }
            double v = 0.0;
            if (!parseNumberString(argv[++i], v)) {
                std::cerr << "Error: syntax\n";
                return 1;
            }
            ctx.ans = v;
        } else if (arg == "--help" || arg == "-h") {
            std::cout << "Usage: calc [--deg] [--ans <number>] [expression]\n";
            return 0;
        } else {
            if (hasExpr) {
                std::cerr << "Error: syntax\n";
                return 1;
            }
            expr = arg;
            hasExpr = true;
        }
    }

    if (!hasExpr) {
        return runStdin(ctx);
    }
    return runSingle(expr, ctx);
}
