/*
 * Polycalc — Objective-C implementation (GNU runtime, no Foundation).
 *
 * Hand-written tokenizer, recursive-descent parser and evaluator organized
 * as Objective-C classes: PCObject (root), PCToken, PCTokenizer, PCEvaluator
 * and PCCLI.  Only C stdio/libm are used as scalar/IO bindings.
 */

#import <objc/runtime.h>
#include <ctype.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ---------------- shared enums ---------------- */

typedef enum {
    PC_TOK_NUM = 0,
    PC_TOK_IDENT,
    PC_TOK_MOD,
    PC_TOK_PLUS,
    PC_TOK_MINUS,
    PC_TOK_STAR,
    PC_TOK_SLASH,
    PC_TOK_CARET,
    PC_TOK_LPAREN,
    PC_TOK_RPAREN,
    PC_TOK_BANG,
    PC_TOK_PERCENT,
    PC_TOK_EOF,
    PC_TOK_BAD
} PCTokenType;

typedef enum {
    PC_ERR_NONE = 0,
    PC_ERR_SYNTAX,
    PC_ERR_DIVZERO,
    PC_ERR_DOMAIN,
    PC_ERR_OVERFLOW
} PCErrorKind;

static char *pc_strdup(const char *s) {
    size_t n = strlen(s) + 1;
    char *p = (char *)malloc(n);
    if (p) memcpy(p, s, n);
    return p;
}

/* ---------------- root class ---------------- */

__attribute__((objc_root_class))
@interface PCObject {
    Class isa;
}
+ (id)alloc;
- (id)init;
- (void)release;
- (void)dealloc;
@end

@implementation PCObject

+ (id)alloc {
    return class_createInstance(self, 0);
}

- (id)init {
    return self;
}

- (void)release {
    [self dealloc];
}

- (void)dealloc {
    object_dispose(self);
}

@end

/* ---------------- token ---------------- */

@interface PCToken : PCObject {
    int type;
    double number;
    char *name;
}
- (id)initWithType:(int)t number:(double)n name:(const char *)s;
- (int)type;
- (double)number;
- (const char *)name;
- (void)dealloc;
@end

@implementation PCToken

- (id)initWithType:(int)t number:(double)n name:(const char *)s {
    self = [super init];
    if (self) {
        type = t;
        number = n;
        name = s ? pc_strdup(s) : NULL;
    }
    return self;
}

- (int)type {
    return type;
}

- (double)number {
    return number;
}

- (const char *)name {
    return name;
}

- (void)dealloc {
    if (name) free(name);
    [super dealloc];
}

@end

/* ---------------- tokenizer ---------------- */

@interface PCTokenizer : PCObject {
    const char *src;
    size_t pos;
    int errorKind;
}
- (id)initWithString:(const char *)s;
- (int)errorKind;
- (PCToken *)nextToken;
@end

@implementation PCTokenizer

- (id)initWithString:(const char *)s {
    self = [super init];
    if (self) {
        src = s ? s : "";
        pos = 0;
        errorKind = PC_ERR_NONE;
    }
    return self;
}

- (int)errorKind {
    return errorKind;
}

- (PCToken *)nextToken {
    const char *p = src + pos;

    while (*p && isspace((unsigned char)*p)) p++;

    if (*p == '\0') {
        pos = (size_t)(p - src);
        return [[PCToken alloc] initWithType:PC_TOK_EOF number:0.0 name:NULL];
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
            errorKind = PC_ERR_OVERFLOW;
            pos = (size_t)(p - src);
            return nil;
        }
        memcpy(buf, start, len);
        buf[len] = '\0';
        double v = strtod(buf, NULL);
        free(buf);
        pos = (size_t)(p - src);
        if (!isfinite(v)) {
            errorKind = PC_ERR_OVERFLOW;
            return nil;
        }
        return [[PCToken alloc] initWithType:PC_TOK_NUM number:v name:NULL];
    }

    if (isalpha((unsigned char)c) || c == '_') {
        const char *start = p;
        while (isalnum((unsigned char)*p) || *p == '_') p++;
        size_t len = (size_t)(p - start);
        char *buf = (char *)malloc(len + 1);
        if (!buf) {
            errorKind = PC_ERR_OVERFLOW;
            pos = (size_t)(p - src);
            return nil;
        }
        memcpy(buf, start, len);
        buf[len] = '\0';
        pos = (size_t)(p - src);
        if (strcmp(buf, "mod") == 0) {
            free(buf);
            return [[PCToken alloc] initWithType:PC_TOK_MOD number:0.0 name:NULL];
        }
        PCToken *t = [[PCToken alloc] initWithType:PC_TOK_IDENT number:0.0 name:buf];
        free(buf);
        return t;
    }

    int tt = PC_TOK_BAD;
    switch (c) {
        case '+': tt = PC_TOK_PLUS; break;
        case '-': tt = PC_TOK_MINUS; break;
        case '*': tt = PC_TOK_STAR; break;
        case '/': tt = PC_TOK_SLASH; break;
        case '^': tt = PC_TOK_CARET; break;
        case '(': tt = PC_TOK_LPAREN; break;
        case ')': tt = PC_TOK_RPAREN; break;
        case '!': tt = PC_TOK_BANG; break;
        case '%': tt = PC_TOK_PERCENT; break;
        default: tt = PC_TOK_BAD; break;
    }
    if (tt == PC_TOK_BAD) {
        errorKind = PC_ERR_SYNTAX;
        return nil;
    }
    pos = (size_t)(p + 1 - src);
    return [[PCToken alloc] initWithType:tt number:0.0 name:NULL];
}

@end

/* ---------------- evaluator ---------------- */

@interface PCEvaluator : PCObject {
    int deg;
    double ans;
    int errorKind;
    PCTokenizer *tokenizer;
    PCToken *current;
}
- (id)init;
- (void)setDegrees:(int)flag;
- (void)setAns:(double)value;
- (int)errorKind;
- (const char *)errorKindName;
- (double)evaluate:(const char *)expr;
- (void)setError:(int)kind;
- (int)advance;
- (int)currentType;
- (int)isConstantName:(const char *)name;
- (int)isFunctionName:(const char *)name;
- (double)constantValue:(const char *)name;
- (double)finiteOrError:(double)v;
- (double)factorial:(double)x;
- (double)applyFunction:(const char *)name argument:(double)x;
- (double)parseExpression;
- (double)parseTerm;
- (double)parseUnary;
- (double)parsePower;
- (double)parsePostfix;
- (double)parsePrimary;
- (void)dealloc;
@end

@implementation PCEvaluator

- (id)init {
    self = [super init];
    if (self) {
        deg = 0;
        ans = 0.0;
        errorKind = PC_ERR_NONE;
        tokenizer = nil;
        current = nil;
    }
    return self;
}

- (void)setDegrees:(int)flag {
    deg = flag ? 1 : 0;
}

- (void)setAns:(double)value {
    ans = value;
}

- (int)errorKind {
    return errorKind;
}

- (const char *)errorKindName {
    switch (errorKind) {
        case PC_ERR_DIVZERO: return "division by zero";
        case PC_ERR_DOMAIN: return "domain";
        case PC_ERR_OVERFLOW: return "overflow";
        case PC_ERR_SYNTAX: return "syntax";
        default: return "syntax";
    }
}

- (void)setError:(int)kind {
    if (errorKind == PC_ERR_NONE) errorKind = kind;
}

- (int)advance {
    if (current) {
        [current release];
        current = nil;
    }
    current = [tokenizer nextToken];
    if (!current) {
        int k = [tokenizer errorKind];
        [self setError:(k ? k : PC_ERR_SYNTAX)];
        return 0;
    }
    return 1;
}

- (int)currentType {
    return current ? [current type] : PC_TOK_BAD;
}

- (double)finiteOrError:(double)v {
    if (!isfinite(v)) {
        [self setError:PC_ERR_OVERFLOW];
        return 0.0;
    }
    return v;
}

- (int)isConstantName:(const char *)name {
    return strcmp(name, "pi") == 0 || strcmp(name, "e") == 0 ||
           strcmp(name, "tau") == 0 || strcmp(name, "phi") == 0 ||
           strcmp(name, "ans") == 0;
}

- (int)isFunctionName:(const char *)name {
    static const char *names[] = {
        "sqrt", "cbrt", "abs", "ln", "log", "log2", "exp",
        "sin", "cos", "tan", "asin", "acos", "atan",
        "sinh", "cosh", "tanh", "asinh", "acosh", "atanh",
        "floor", "ceil", "round"
    };
    size_t i;
    for (i = 0; i < sizeof(names) / sizeof(names[0]); i++) {
        if (strcmp(name, names[i]) == 0) return 1;
    }
    return 0;
}

- (double)constantValue:(const char *)name {
    if (strcmp(name, "pi") == 0) return 3.14159265358979323846;
    if (strcmp(name, "e") == 0) return 2.71828182845904523536;
    if (strcmp(name, "tau") == 0) return 6.28318530717958647692;
    if (strcmp(name, "phi") == 0) return 1.61803398874989484820;
    if (strcmp(name, "ans") == 0) return ans;
    return 0.0;
}

- (double)factorial:(double)x {
    if (x < 0.0 || x != floor(x)) {
        [self setError:PC_ERR_DOMAIN];
        return 0.0;
    }
    if (x > 170.0) {
        [self setError:PC_ERR_OVERFLOW];
        return 0.0;
    }
    double r = 1.0;
    int n = (int)x;
    int i;
    for (i = 2; i <= n; i++) {
        r *= (double)i;
    }
    return [self finiteOrError:r];
}

- (double)applyFunction:(const char *)name argument:(double)x {
    double r = 0.0;
    const double pi = 3.14159265358979323846;
    double deg2rad = pi / 180.0;
    double rad2deg = 180.0 / pi;

    if (strcmp(name, "sqrt") == 0) {
        if (x < 0.0) { [self setError:PC_ERR_DOMAIN]; return 0.0; }
        r = sqrt(x);
    } else if (strcmp(name, "cbrt") == 0) {
        r = cbrt(x);
    } else if (strcmp(name, "abs") == 0) {
        r = fabs(x);
    } else if (strcmp(name, "ln") == 0) {
        if (x <= 0.0) { [self setError:PC_ERR_DOMAIN]; return 0.0; }
        r = log(x);
    } else if (strcmp(name, "log") == 0) {
        if (x <= 0.0) { [self setError:PC_ERR_DOMAIN]; return 0.0; }
        r = log10(x);
    } else if (strcmp(name, "log2") == 0) {
        if (x <= 0.0) { [self setError:PC_ERR_DOMAIN]; return 0.0; }
        r = log2(x);
    } else if (strcmp(name, "exp") == 0) {
        r = exp(x);
    } else if (strcmp(name, "sin") == 0) {
        r = sin(deg ? x * deg2rad : x);
    } else if (strcmp(name, "cos") == 0) {
        r = cos(deg ? x * deg2rad : x);
    } else if (strcmp(name, "tan") == 0) {
        r = tan(deg ? x * deg2rad : x);
    } else if (strcmp(name, "asin") == 0) {
        if (x < -1.0 || x > 1.0) { [self setError:PC_ERR_DOMAIN]; return 0.0; }
        r = asin(x);
        if (deg) r *= rad2deg;
    } else if (strcmp(name, "acos") == 0) {
        if (x < -1.0 || x > 1.0) { [self setError:PC_ERR_DOMAIN]; return 0.0; }
        r = acos(x);
        if (deg) r *= rad2deg;
    } else if (strcmp(name, "atan") == 0) {
        r = atan(x);
        if (deg) r *= rad2deg;
    } else if (strcmp(name, "sinh") == 0) {
        r = sinh(x);
    } else if (strcmp(name, "cosh") == 0) {
        r = cosh(x);
    } else if (strcmp(name, "tanh") == 0) {
        r = tanh(x);
    } else if (strcmp(name, "asinh") == 0) {
        r = asinh(x);
    } else if (strcmp(name, "acosh") == 0) {
        if (x < 1.0) { [self setError:PC_ERR_DOMAIN]; return 0.0; }
        r = acosh(x);
    } else if (strcmp(name, "atanh") == 0) {
        if (x <= -1.0 || x >= 1.0) { [self setError:PC_ERR_DOMAIN]; return 0.0; }
        r = atanh(x);
    } else if (strcmp(name, "floor") == 0) {
        r = floor(x);
    } else if (strcmp(name, "ceil") == 0) {
        r = ceil(x);
    } else if (strcmp(name, "round") == 0) {
        r = round(x);
    } else {
        [self setError:PC_ERR_SYNTAX];
        return 0.0;
    }

    return [self finiteOrError:r];
}

- (double)parsePrimary {
    if (errorKind) return 0.0;
    int tt = [self currentType];

    if (tt == PC_TOK_NUM) {
        double v = [current number];
        if (![self advance]) return 0.0;
        return v;
    }

    if (tt == PC_TOK_LPAREN) {
        if (![self advance]) return 0.0;
        double v = [self parseExpression];
        if (errorKind) return 0.0;
        if ([self currentType] != PC_TOK_RPAREN) {
            [self setError:PC_ERR_SYNTAX];
            return 0.0;
        }
        if (![self advance]) return 0.0;
        return v;
    }

    if (tt == PC_TOK_IDENT) {
        char name[128];
        const char *nm = [current name];
        if (!nm) nm = "";
        strncpy(name, nm, sizeof(name) - 1);
        name[sizeof(name) - 1] = '\0';

        if (![self advance]) return 0.0;

        if ([self isConstantName:name]) {
            return [self constantValue:name];
        }

        if ([self isFunctionName:name]) {
            if ([self currentType] != PC_TOK_LPAREN) {
                [self setError:PC_ERR_SYNTAX];
                return 0.0;
            }
            if (![self advance]) return 0.0;
            double arg = [self parseExpression];
            if (errorKind) return 0.0;
            if ([self currentType] != PC_TOK_RPAREN) {
                [self setError:PC_ERR_SYNTAX];
                return 0.0;
            }
            if (![self advance]) return 0.0;
            return [self applyFunction:name argument:arg];
        }

        [self setError:PC_ERR_SYNTAX];
        return 0.0;
    }

    [self setError:PC_ERR_SYNTAX];
    return 0.0;
}

- (double)parsePostfix {
    double v = [self parsePrimary];
    while (!errorKind) {
        int tt = [self currentType];
        if (tt == PC_TOK_BANG || tt == PC_TOK_PERCENT) {
            if (![self advance]) return 0.0;
            if (tt == PC_TOK_BANG) {
                v = [self factorial:v];
            } else {
                v = [self finiteOrError:(v / 100.0)];
            }
        } else {
            break;
        }
    }
    return v;
}

- (double)parsePower {
    double base = [self parsePostfix];
    if (errorKind) return 0.0;
    if ([self currentType] == PC_TOK_CARET) {
        if (![self advance]) return 0.0;
        double expv = [self parseUnary];
        if (errorKind) return 0.0;
        if (base == 0.0 && expv < 0.0) {
            [self setError:PC_ERR_DOMAIN];
            return 0.0;
        }
        if (base == 0.0 && expv == 0.0) {
            return 1.0;
        }
        if (base < 0.0 && floor(expv) != expv) {
            [self setError:PC_ERR_DOMAIN];
            return 0.0;
        }
        return [self finiteOrError:pow(base, expv)];
    }
    return base;
}

- (double)parseUnary {
    if (errorKind) return 0.0;
    int tt = [self currentType];
    if (tt == PC_TOK_PLUS) {
        if (![self advance]) return 0.0;
        return [self parseUnary];
    }
    if (tt == PC_TOK_MINUS) {
        if (![self advance]) return 0.0;
        double v = [self parseUnary];
        if (errorKind) return 0.0;
        return -v;
    }
    return [self parsePower];
}

- (double)parseTerm {
    double v = [self parseUnary];
    while (!errorKind) {
        int tt = [self currentType];
        if (tt == PC_TOK_STAR || tt == PC_TOK_SLASH || tt == PC_TOK_MOD) {
            if (![self advance]) return 0.0;
            double rhs = [self parseUnary];
            if (errorKind) return 0.0;
            if (tt == PC_TOK_STAR) {
                v = [self finiteOrError:(v * rhs)];
            } else if (tt == PC_TOK_SLASH) {
                if (rhs == 0.0) {
                    [self setError:PC_ERR_DIVZERO];
                    return 0.0;
                }
                v = [self finiteOrError:(v / rhs)];
            } else {
                if (rhs == 0.0) {
                    [self setError:PC_ERR_DIVZERO];
                    return 0.0;
                }
                v = [self finiteOrError:fmod(v, rhs)];
            }
        } else if (tt == PC_TOK_LPAREN || tt == PC_TOK_IDENT) {
            /* implicit multiplication */
            double rhs = [self parseUnary];
            if (errorKind) return 0.0;
            v = [self finiteOrError:(v * rhs)];
        } else {
            break;
        }
    }
    return v;
}

- (double)parseExpression {
    double v = [self parseTerm];
    while (!errorKind) {
        int tt = [self currentType];
        if (tt == PC_TOK_PLUS || tt == PC_TOK_MINUS) {
            if (![self advance]) return 0.0;
            double rhs = [self parseTerm];
            if (errorKind) return 0.0;
            v = [self finiteOrError:(tt == PC_TOK_PLUS ? v + rhs : v - rhs)];
        } else {
            break;
        }
    }
    return v;
}

- (double)evaluate:(const char *)expr {
    errorKind = PC_ERR_NONE;
    if (current) {
        [current release];
        current = nil;
    }
    if (tokenizer) {
        [tokenizer release];
        tokenizer = nil;
    }
    tokenizer = [[PCTokenizer alloc] initWithString:expr];

    if (![self advance]) return 0.0;
    double v = [self parseExpression];
    if (!errorKind && [self currentType] != PC_TOK_EOF) {
        [self setError:PC_ERR_SYNTAX];
    }
    if (errorKind) return 0.0;
    if (!isfinite(v)) {
        [self setError:PC_ERR_OVERFLOW];
        return 0.0;
    }
    return v;
}

- (void)dealloc {
    if (current) [current release];
    if (tokenizer) [tokenizer release];
    [super dealloc];
}

@end

/* ---------------- CLI / formatting ---------------- */

@interface PCCLI : PCObject {
    PCEvaluator *evaluator;
}
- (id)init;
- (int)runWithArguments:(int)argc argv:(char **)argv;
- (int)runStdin;
- (void)printResult:(double)v;
- (int)parseNumber:(const char *)s value:(double *)result;
- (char *)trim:(char *)s;
- (void)dealloc;
@end

@implementation PCCLI

- (id)init {
    self = [super init];
    if (self) {
        evaluator = [[PCEvaluator alloc] init];
    }
    return self;
}

- (void)printResult:(double)v {
    if (v == 0.0) v = 0.0; /* normalize negative zero */
    printf("%.17g\n", v);
}

- (char *)trim:(char *)s {
    while (*s && isspace((unsigned char)*s)) s++;
    size_t n = strlen(s);
    while (n > 0 && isspace((unsigned char)s[n - 1])) s[--n] = '\0';
    return s;
}

- (int)parseNumber:(const char *)s value:(double *)result {
    char *end = NULL;
    while (*s && isspace((unsigned char)*s)) s++;
    if (!*s) return 0;
    double v = strtod(s, &end);
    if (end == s) return 0;
    while (*end && isspace((unsigned char)*end)) end++;
    if (*end != '\0') return 0;
    if (!isfinite(v)) return 0;
    *result = v;
    return 1;
}

- (int)runStdin {
    char buf[8192];

    while (fgets(buf, sizeof(buf), stdin)) {
        size_t n = strlen(buf);
        while (n > 0 && (buf[n - 1] == '\n' || buf[n - 1] == '\r')) {
            buf[--n] = '\0';
        }
        char *line = [self trim:buf];
        if (*line == '\0') break;

        if (*line == '#') {
            if (strcmp(line, "#deg") == 0) {
                [evaluator setDegrees:1];
            } else if (strcmp(line, "#rad") == 0) {
                [evaluator setDegrees:0];
            } else if (strncmp(line, "#ans", 4) == 0 &&
                       (line[4] == '\0' || isspace((unsigned char)line[4]))) {
                double v;
                if ([self parseNumber:(line + 4) value:&v]) {
                    [evaluator setAns:v];
                }
            }
            continue;
        }

        double result = [evaluator evaluate:line];
        if ([evaluator errorKind] == PC_ERR_NONE) {
            [evaluator setAns:result];
            [self printResult:result];
        } else {
            printf("Error: %s\n", [evaluator errorKindName]);
        }
        fflush(stdout);
    }
    return 0;
}

- (int)runWithArguments:(int)argc argv:(char **)argv {
    int deg = 0;
    double ans = 0.0;
    const char *expr = NULL;
    int i;

    for (i = 1; i < argc; i++) {
        const char *a = argv[i];
        if (strcmp(a, "--deg") == 0) {
            deg = 1;
        } else if (strcmp(a, "--rad") == 0) {
            deg = 0;
        } else if (strcmp(a, "--ans") == 0) {
            if (i + 1 < argc) {
                double v;
                if ([self parseNumber:argv[++i] value:&v]) {
                    ans = v;
                } else {
                    ans = 0.0;
                }
            } else {
                fprintf(stderr, "Error: syntax\n");
                return 1;
            }
        } else if (strcmp(a, "--help") == 0 || strcmp(a, "-h") == 0) {
            printf("Usage: calc [--deg] [--rad] [--ans N] <expr>\n");
            return 0;
        } else if (expr == NULL) {
            expr = a;
        } else {
            fprintf(stderr, "Error: syntax\n");
            return 1;
        }
    }

    [evaluator setDegrees:deg];
    [evaluator setAns:ans];

    if (expr == NULL) {
        return [self runStdin];
    }

    double result = [evaluator evaluate:expr];
    if ([evaluator errorKind] != PC_ERR_NONE) {
        fprintf(stderr, "Error: %s\n", [evaluator errorKindName]);
        return 1;
    }
    [self printResult:result];
    return 0;
}

- (void)dealloc {
    if (evaluator) [evaluator release];
    [super dealloc];
}

@end

/* ---------------- entry point ---------------- */

int main(int argc, char **argv) {
    PCCLI *cli = [[PCCLI alloc] init];
    int rc = [cli runWithArguments:argc argv:argv];
    [cli release];
    return rc;
}
