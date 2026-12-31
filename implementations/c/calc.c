#define _CRT_SECURE_NO_WARNINGS
#include <ctype.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ---------------- error handling ---------------- */

static const char *g_err = NULL;

static void set_err(const char *msg) {
    if (!g_err) g_err = msg;
}

static double finite_or_err(double v) {
    if (!isfinite(v)) {
        set_err("overflow");
        return 0.0;
    }
    return v;
}

/* ---------------- tokenizer ---------------- */

typedef enum {
    T_NUM,
    T_IDENT,
    T_MOD,
    T_PLUS,
    T_MINUS,
    T_STAR,
    T_SLASH,
    T_CARET,
    T_LPAREN,
    T_RPAREN,
    T_BANG,
    T_PERCENT,
    T_EOF
} TokType;

typedef struct {
    TokType type;
    double num;
    char *ident;
} Token;

typedef struct {
    Token *items;
    int count;
    int cap;
} TokList;

static void tok_push(TokList *list, Token t) {
    if (list->count >= list->cap) {
        int ncap = list->cap ? list->cap * 2 : 64;
        Token *n = (Token *)realloc(list->items, (size_t)ncap * sizeof(Token));
        if (!n) {
            set_err("overflow");
            return;
        }
        list->items = n;
        list->cap = ncap;
    }
    list->items[list->count++] = t;
}

static void tok_free(TokList *list) {
    for (int i = 0; i < list->count; i++) {
        free(list->items[i].ident);
    }
    free(list->items);
    list->items = NULL;
    list->count = list->cap = 0;
}

static int is_ident_start(int c) {
    return isalpha((unsigned char)c) || c == '_';
}

static int is_ident_char(int c) {
    return isalnum((unsigned char)c) || c == '_';
}

static void tokenize(const char *src, TokList *out) {
    const char *p = src;
    out->items = NULL;
    out->count = out->cap = 0;

    while (*p && !g_err) {
        if (isspace((unsigned char)*p)) {
            p++;
            continue;
        }

        char c = *p;

        /* number: digits with optional fraction and optional exponent */
        if (isdigit((unsigned char)c) ||
            (c == '.' && isdigit((unsigned char)p[1]))) {
            const char *start = p;
            while (isdigit((unsigned char)*p)) p++;
            if (*p == '.') {
                p++;
                while (isdigit((unsigned char)*p)) p++;
            }
            /* exponent only when followed by optional sign + at least one digit */
            if (*p == 'e' || *p == 'E') {
                const char *q = p + 1;
                if (*q == '+' || *q == '-') q++;
                if (isdigit((unsigned char)*q)) {
                    p = q + 1;
                    while (isdigit((unsigned char)*p)) p++;
                }
            }
            size_t len = (size_t)(p - start);
            char *buf = (char *)malloc(len + 1);
            if (!buf) {
                set_err("overflow");
                break;
            }
            memcpy(buf, start, len);
            buf[len] = '\0';
            double v = strtod(buf, NULL);
            free(buf);
            if (!isfinite(v)) {
                set_err("overflow");
                break;
            }
            Token t;
            t.type = T_NUM;
            t.num = v;
            t.ident = NULL;
            tok_push(out, t);
            continue;
        }

        if (is_ident_start(c)) {
            const char *start = p;
            while (is_ident_char(*p)) p++;
            size_t len = (size_t)(p - start);
            char *buf = (char *)malloc(len + 1);
            if (!buf) {
                set_err("overflow");
                break;
            }
            memcpy(buf, start, len);
            buf[len] = '\0';
            Token t;
            t.num = 0.0;
            if (strcmp(buf, "mod") == 0) {
                free(buf);
                t.type = T_MOD;
                t.ident = NULL;
            } else {
                t.type = T_IDENT;
                t.ident = buf;
            }
            tok_push(out, t);
            continue;
        }

        Token t;
        t.num = 0.0;
        t.ident = NULL;
        switch (c) {
            case '+': t.type = T_PLUS; break;
            case '-': t.type = T_MINUS; break;
            case '*': t.type = T_STAR; break;
            case '/': t.type = T_SLASH; break;
            case '^': t.type = T_CARET; break;
            case '(': t.type = T_LPAREN; break;
            case ')': t.type = T_RPAREN; break;
            case '!': t.type = T_BANG; break;
            case '%': t.type = T_PERCENT; break;
            default:
                set_err("syntax");
                return;
        }
        p++;
        tok_push(out, t);
    }

    if (!g_err) {
        Token eof;
        eof.type = T_EOF;
        eof.num = 0.0;
        eof.ident = NULL;
        tok_push(out, eof);
    }
}

/* ---------------- evaluator ---------------- */

static Token *g_toks;
static int g_pos;
static int g_deg;
static double g_ans;

static Token *peek(void) { return &g_toks[g_pos]; }
static Token *advance(void) { return &g_toks[g_pos++]; }

static int is_const_name(const char *name) {
    return strcmp(name, "pi") == 0 || strcmp(name, "e") == 0 ||
           strcmp(name, "tau") == 0 || strcmp(name, "phi") == 0 ||
           strcmp(name, "ans") == 0;
}

static int is_func_name(const char *name) {
    static const char *names[] = {
        "sqrt", "cbrt", "abs", "ln", "log", "log2", "exp",
        "sin", "cos", "tan", "asin", "acos", "atan",
        "sinh", "cosh", "tanh", "asinh", "acosh", "atanh",
        "floor", "ceil", "round"
    };
    for (size_t i = 0; i < sizeof(names) / sizeof(names[0]); i++) {
        if (strcmp(name, names[i]) == 0) return 1;
    }
    return 0;
}

static double get_const(const char *name) {
    if (strcmp(name, "pi") == 0) return 3.14159265358979323846;
    if (strcmp(name, "e") == 0) return 2.71828182845904523536;
    if (strcmp(name, "tau") == 0) return 6.28318530717958647692;
    if (strcmp(name, "phi") == 0) return 1.61803398874989484820;
    if (strcmp(name, "ans") == 0) return g_ans;
    return 0.0;
}

static double apply_func(const char *name, double x) {
    double r = 0.0;
    double deg2rad = 3.14159265358979323846 / 180.0;
    double rad2deg = 180.0 / 3.14159265358979323846;

    if (strcmp(name, "sqrt") == 0) {
        if (x < 0.0) { set_err("domain"); return 0.0; }
        r = sqrt(x);
    } else if (strcmp(name, "cbrt") == 0) {
        r = cbrt(x);
    } else if (strcmp(name, "abs") == 0) {
        r = fabs(x);
    } else if (strcmp(name, "ln") == 0) {
        if (x <= 0.0) { set_err("domain"); return 0.0; }
        r = log(x);
    } else if (strcmp(name, "log") == 0) {
        if (x <= 0.0) { set_err("domain"); return 0.0; }
        r = log10(x);
    } else if (strcmp(name, "log2") == 0) {
        if (x <= 0.0) { set_err("domain"); return 0.0; }
        r = log2(x);
    } else if (strcmp(name, "exp") == 0) {
        r = exp(x);
    } else if (strcmp(name, "sin") == 0) {
        r = sin(g_deg ? x * deg2rad : x);
    } else if (strcmp(name, "cos") == 0) {
        r = cos(g_deg ? x * deg2rad : x);
    } else if (strcmp(name, "tan") == 0) {
        r = tan(g_deg ? x * deg2rad : x);
    } else if (strcmp(name, "asin") == 0) {
        if (x < -1.0 || x > 1.0) { set_err("domain"); return 0.0; }
        r = asin(x);
        if (g_deg) r *= rad2deg;
    } else if (strcmp(name, "acos") == 0) {
        if (x < -1.0 || x > 1.0) { set_err("domain"); return 0.0; }
        r = acos(x);
        if (g_deg) r *= rad2deg;
    } else if (strcmp(name, "atan") == 0) {
        r = atan(x);
        if (g_deg) r *= rad2deg;
    } else if (strcmp(name, "sinh") == 0) {
        r = sinh(x);
    } else if (strcmp(name, "cosh") == 0) {
        r = cosh(x);
    } else if (strcmp(name, "tanh") == 0) {
        r = tanh(x);
    } else if (strcmp(name, "asinh") == 0) {
        r = asinh(x);
    } else if (strcmp(name, "acosh") == 0) {
        if (x < 1.0) { set_err("domain"); return 0.0; }
        r = acosh(x);
    } else if (strcmp(name, "atanh") == 0) {
        if (x <= -1.0 || x >= 1.0) { set_err("domain"); return 0.0; }
        r = atanh(x);
    } else if (strcmp(name, "floor") == 0) {
        r = floor(x);
    } else if (strcmp(name, "ceil") == 0) {
        r = ceil(x);
    } else if (strcmp(name, "round") == 0) {
        r = round(x);
    } else {
        set_err("syntax");
        return 0.0;
    }

    if (!isfinite(r)) {
        set_err("overflow");
        return 0.0;
    }
    return r;
}

static double parse_expr(void);

static double factorial(double x) {
    if (x < 0.0 || x != floor(x)) {
        set_err("domain");
        return 0.0;
    }
    if (x > 170.0) {
        set_err("overflow");
        return 0.0;
    }
    double r = 1.0;
    int n = (int)x;
    for (int i = 2; i <= n; i++) {
        r *= (double)i;
    }
    return finite_or_err(r);
}

static double parse_primary(void) {
    if (g_err) return 0.0;
    Token *t = peek();
    if (t->type == T_NUM) {
        advance();
        return t->num;
    }
    if (t->type == T_LPAREN) {
        advance();
        double v = parse_expr();
        if (g_err) return 0.0;
        if (peek()->type != T_RPAREN) {
            set_err("syntax");
            return 0.0;
        }
        advance();
        return v;
    }
    if (t->type == T_IDENT) {
        advance();
        if (is_const_name(t->ident)) {
            return get_const(t->ident);
        }
        if (is_func_name(t->ident)) {
            if (peek()->type != T_LPAREN) {
                set_err("syntax");
                return 0.0;
            }
            advance();
            double arg = parse_expr();
            if (g_err) return 0.0;
            if (peek()->type != T_RPAREN) {
                set_err("syntax");
                return 0.0;
            }
            advance();
            return apply_func(t->ident, arg);
        }
        set_err("syntax");
        return 0.0;
    }
    set_err("syntax");
    return 0.0;
}

static double parse_postfix(void) {
    double v = parse_primary();
    while (!g_err && (peek()->type == T_BANG || peek()->type == T_PERCENT)) {
        TokType tt = advance()->type;
        if (tt == T_BANG) {
            v = factorial(v);
        } else {
            v = finite_or_err(v / 100.0);
        }
    }
    return v;
}

static double parse_unary(void);

static double parse_power(void) {
    double base = parse_postfix();
    if (g_err) return 0.0;
    if (peek()->type == T_CARET) {
        advance();
        double expv = parse_unary();
        if (g_err) return 0.0;
        if (base == 0.0 && expv < 0.0) {
            set_err("domain");
            return 0.0;
        }
        if (base == 0.0 && expv == 0.0) {
            return 1.0;
        }
        if (base < 0.0 && floor(expv) != expv) {
            set_err("domain");
            return 0.0;
        }
        return finite_or_err(pow(base, expv));
    }
    return base;
}

static double parse_unary(void) {
    if (g_err) return 0.0;
    TokType tt = peek()->type;
    if (tt == T_PLUS) {
        advance();
        return parse_unary();
    }
    if (tt == T_MINUS) {
        advance();
        double v = parse_unary();
        if (g_err) return 0.0;
        return -v;
    }
    return parse_power();
}

static double parse_term(void) {
    double v = parse_unary();
    while (!g_err) {
        TokType tt = peek()->type;
        if (tt == T_STAR || tt == T_SLASH || tt == T_MOD) {
            advance();
            double rhs = parse_unary();
            if (g_err) return 0.0;
            if (tt == T_STAR) {
                v = finite_or_err(v * rhs);
            } else if (tt == T_SLASH) {
                if (rhs == 0.0) {
                    set_err("division by zero");
                    return 0.0;
                }
                v = finite_or_err(v / rhs);
            } else {
                if (rhs == 0.0) {
                    set_err("division by zero");
                    return 0.0;
                }
                v = finite_or_err(fmod(v, rhs));
            }
        } else if (tt == T_LPAREN || tt == T_IDENT) {
            /* implicit multiplication */
            double rhs = parse_unary();
            if (g_err) return 0.0;
            v = finite_or_err(v * rhs);
        } else {
            break;
        }
    }
    return v;
}

static double parse_expr(void) {
    double v = parse_term();
    while (!g_err) {
        TokType tt = peek()->type;
        if (tt == T_PLUS || tt == T_MINUS) {
            advance();
            double rhs = parse_term();
            if (g_err) return 0.0;
            v = finite_or_err(tt == T_PLUS ? v + rhs : v - rhs);
        } else {
            break;
        }
    }
    return v;
}

/* Evaluate expression. Returns 0 on success, -1 on error (g_err set). */
static int evaluate(const char *expr, int deg, double ans, double *out) {
    TokList list;
    g_err = NULL;
    tokenize(expr, &list);
    if (g_err) {
        tok_free(&list);
        return -1;
    }
    g_toks = list.items;
    g_pos = 0;
    g_deg = deg;
    g_ans = ans;

    double v = parse_expr();
    if (!g_err && peek()->type != T_EOF) {
        set_err("syntax");
    }
    tok_free(&list);
    if (g_err) return -1;
    if (!isfinite(v)) {
        set_err("overflow");
        return -1;
    }
    *out = v;
    return 0;
}

/* ---------------- output / CLI ---------------- */

static void print_result(double v) {
    if (v == 0.0) v = 0.0; /* normalize negative zero */
    printf("%.17g\n", v);
}

static char *trim(char *s) {
    while (*s && isspace((unsigned char)*s)) s++;
    size_t n = strlen(s);
    while (n > 0 && isspace((unsigned char)s[n - 1])) s[--n] = '\0';
    return s;
}

static int parse_ans_value(const char *s, double *out) {
    char *end = NULL;
    while (*s && isspace((unsigned char)*s)) s++;
    if (!*s) return -1;
    double v = strtod(s, &end);
    if (end == s) return -1;
    while (*end && isspace((unsigned char)*end)) end++;
    if (*end != '\0') return -1;
    if (!isfinite(v)) return -1;
    *out = v;
    return 0;
}

static int run_stdin(void) {
    char buf[8192];
    int deg = 0;
    double ans = 0.0;

    while (fgets(buf, sizeof(buf), stdin)) {
        /* strip trailing newline */
        size_t n = strlen(buf);
        while (n > 0 && (buf[n - 1] == '\n' || buf[n - 1] == '\r')) {
            buf[--n] = '\0';
        }
        char *line = trim(buf);
        if (*line == '\0') break;

        if (*line == '#') {
            if (strcmp(line, "#deg") == 0) {
                deg = 1;
            } else if (strcmp(line, "#rad") == 0) {
                deg = 0;
            } else if (strncmp(line, "#ans", 4) == 0 &&
                       (line[4] == '\0' || isspace((unsigned char)line[4]))) {
                double v;
                if (parse_ans_value(line + 4, &v) == 0) {
                    ans = v;
                }
            }
            continue;
        }

        double result;
        if (evaluate(line, deg, ans, &result) == 0) {
            ans = result;
            print_result(result);
        } else {
            printf("Error: %s\n", g_err ? g_err : "syntax");
        }
        fflush(stdout);
    }
    return 0;
}

int main(int argc, char **argv) {
    int deg = 0;
    double ans = 0.0;
    const char *expr = NULL;

    for (int i = 1; i < argc; i++) {
        const char *a = argv[i];
        if (strcmp(a, "--deg") == 0) {
            deg = 1;
        } else if (strcmp(a, "--rad") == 0) {
            deg = 0;
        } else if (strcmp(a, "--ans") == 0) {
            if (i + 1 < argc) {
                double v;
                if (parse_ans_value(argv[++i], &v) == 0) {
                    ans = v;
                } else {
                    ans = 0.0;
                }
            } else {
                fprintf(stderr, "Error: syntax\n");
                return 1;
            }
        } else if (strcmp(a, "--help") == 0 || strcmp(a, "-h") == 0) {
            printf("Usage: calc [--deg] [--ans N] <expr>\n");
            return 0;
        } else if (expr == NULL) {
            expr = a;
        } else {
            fprintf(stderr, "Error: syntax\n");
            return 1;
        }
    }

    if (expr == NULL) {
        return run_stdin();
    }

    double result;
    if (evaluate(expr, deg, ans, &result) != 0) {
        fprintf(stderr, "Error: %s\n", g_err ? g_err : "syntax");
        return 1;
    }
    print_result(result);
    return 0;
}
