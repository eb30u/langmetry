/* Single-operation binding to binary64 and libm. No expression input. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static double scalar(const char *s) {
    char *end;
    double x = strtod(s, &end);
    if (*end || end == s) exit(2);
    if (!isfinite(x)) {puts("overflow"); exit(0);}
    return x;
}

int main(int argc, char **argv) {
    if (argc < 3 || argc > 4) return 2;
    double x = scalar(argv[2]), y = argc == 4 ? scalar(argv[3]) : 0, r;
#define OP(name, value) if (!strcmp(argv[1], #name)) r = (value); else
    OP(number,x)
    OP(add,x+y) OP(sub,x-y) OP(mul,x*y) OP(div,x/y)
    OP(mod,fmod(x,y)) OP(pow,pow(x,y)) OP(neg,-x)
    OP(sqrt,sqrt(x)) OP(cbrt,cbrt(x)) OP(abs,fabs(x))
    OP(ln,log(x)) OP(log,log10(x)) OP(log2,log2(x)) OP(exp,exp(x))
    OP(sin,sin(x)) OP(cos,cos(x)) OP(tan,tan(x))
    OP(asin,asin(x)) OP(acos,acos(x)) OP(atan,atan(x))
    OP(sinh,sinh(x)) OP(cosh,cosh(x)) OP(tanh,tanh(x))
    OP(asinh,asinh(x)) OP(acosh,acosh(x)) OP(atanh,atanh(x))
    OP(floor,floor(x)) OP(ceil,ceil(x)) OP(round,round(x))
    return 2;
    if (isnan(r)) puts("domain");
    else if (isinf(r)) puts("overflow");
    else printf("%.17g\n", r == 0 ? 0.0 : r);
    return 0;
}
