// Polycalc thin C++ host for the AngelScript implementation.
// The host ONLY embeds the AngelScript 2.39.0 engine, registers the std::string
// add-on, exposes process I/O and scalar double math primitives, compiles
// calc.as from the current directory, and returns the exit code from main().
// All tokenizer, parser, evaluation, formatting and error logic lives in calc.as.

#include <angelscript.h>
#include <scriptstdstring.h>

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <iostream>
#include <string>
#include <vector>

#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

static std::vector<std::string> g_args;

static void poly_print(const std::string &s)
{
    std::fwrite(s.data(), 1, s.size(), stdout);
    std::fflush(stdout);
}

static void poly_eprint(const std::string &s)
{
    std::fwrite(s.data(), 1, s.size(), stderr);
    std::fflush(stderr);
}

static bool poly_readline(std::string &line)
{
    if (!std::getline(std::cin, line))
        return false;
    if (!line.empty() && line.back() == '\r')
        line.pop_back();
    return true;
}

static int poly_argc()
{
    return static_cast<int>(g_args.size());
}

static std::string poly_arg(int i)
{
    if (i < 0 || i >= static_cast<int>(g_args.size()))
        return std::string();
    return g_args[static_cast<size_t>(i)];
}

// Scalar double math wrappers (double precision, unlike scriptmath's float defaults).
static double m_sin(double x) { return std::sin(x); }
static double m_cos(double x) { return std::cos(x); }
static double m_tan(double x) { return std::tan(x); }
static double m_asin(double x) { return std::asin(x); }
static double m_acos(double x) { return std::acos(x); }
static double m_atan(double x) { return std::atan(x); }
static double m_sinh(double x) { return std::sinh(x); }
static double m_cosh(double x) { return std::cosh(x); }
static double m_tanh(double x) { return std::tanh(x); }
static double m_asinh(double x) { return std::asinh(x); }
static double m_acosh(double x) { return std::acosh(x); }
static double m_atanh(double x) { return std::atanh(x); }
static double m_exp(double x) { return std::exp(x); }
static double m_log(double x) { return std::log(x); }
static double m_log10(double x) { return std::log10(x); }
static double m_log2(double x) { return std::log2(x); }
static double m_sqrt(double x) { return std::sqrt(x); }
static double m_cbrt(double x) { return std::cbrt(x); }
static double m_pow(double x, double y) { return std::pow(x, y); }
static double m_fabs(double x) { return std::fabs(x); }
static double m_floor(double x) { return std::floor(x); }
static double m_ceil(double x) { return std::ceil(x); }
static double m_fmod(double x, double y) { return std::fmod(x, y); }
static bool m_isfinite(double x) { return std::isfinite(x) ? true : false; }

static void MessageCallback(const asSMessageInfo *msg, void *)
{
    const char *type = "ERR";
    if (msg->type == asMSGTYPE_WARNING) type = "WARN";
    else if (msg->type == asMSGTYPE_INFORMATION) type = "INFO";
    std::fprintf(stderr, "%s (%d, %d): %s: %s\n", msg->section, msg->row, msg->col, type, msg->message);
}

static bool read_file(const char *path, std::string &out)
{
    FILE *f = std::fopen(path, "rb");
    if (!f) return false;
    char buf[8192];
    size_t n;
    while ((n = std::fread(buf, 1, sizeof(buf), f)) > 0)
        out.append(buf, n);
    std::fclose(f);
    return true;
}

static void reg(asIScriptEngine *engine, const char *decl, const asSFuncPtr &ptr)
{
    int r = engine->RegisterGlobalFunction(decl, ptr, asCALL_CDECL);
    if (r < 0)
        std::fprintf(stderr, "Failed to register %s (code %d)\n", decl, r);
}

int main(int argc, char **argv)
{
#ifdef _WIN32
    _setmode(_fileno(stdout), _O_BINARY);
    _setmode(_fileno(stderr), _O_BINARY);
#endif
    for (int i = 1; i < argc; ++i)
        g_args.push_back(argv[i]);

    std::string source;
    if (!read_file("calc.as", source)) {
        std::fprintf(stderr, "Unable to read calc.as from current directory\n");
        return 1;
    }

    asIScriptEngine *engine = asCreateScriptEngine();
    if (!engine) {
        std::fprintf(stderr, "Failed to create AngelScript engine\n");
        return 1;
    }
    engine->SetEngineProperty(asEP_USE_CHARACTER_LITERALS, 1);
    engine->SetMessageCallback(asFUNCTION(MessageCallback), 0, asCALL_CDECL);

    RegisterStdString(engine);

    reg(engine, "void poly_print(const string &in)", asFUNCTION(poly_print));
    reg(engine, "void poly_eprint(const string &in)", asFUNCTION(poly_eprint));
    reg(engine, "bool poly_readline(string &out line)", asFUNCTION(poly_readline));
    reg(engine, "int poly_argc()", asFUNCTION(poly_argc));
    reg(engine, "string poly_arg(int)", asFUNCTION(poly_arg));

    reg(engine, "double m_sin(double)", asFUNCTION(m_sin));
    reg(engine, "double m_cos(double)", asFUNCTION(m_cos));
    reg(engine, "double m_tan(double)", asFUNCTION(m_tan));
    reg(engine, "double m_asin(double)", asFUNCTION(m_asin));
    reg(engine, "double m_acos(double)", asFUNCTION(m_acos));
    reg(engine, "double m_atan(double)", asFUNCTION(m_atan));
    reg(engine, "double m_sinh(double)", asFUNCTION(m_sinh));
    reg(engine, "double m_cosh(double)", asFUNCTION(m_cosh));
    reg(engine, "double m_tanh(double)", asFUNCTION(m_tanh));
    reg(engine, "double m_asinh(double)", asFUNCTION(m_asinh));
    reg(engine, "double m_acosh(double)", asFUNCTION(m_acosh));
    reg(engine, "double m_atanh(double)", asFUNCTION(m_atanh));
    reg(engine, "double m_exp(double)", asFUNCTION(m_exp));
    reg(engine, "double m_log(double)", asFUNCTION(m_log));
    reg(engine, "double m_log10(double)", asFUNCTION(m_log10));
    reg(engine, "double m_log2(double)", asFUNCTION(m_log2));
    reg(engine, "double m_sqrt(double)", asFUNCTION(m_sqrt));
    reg(engine, "double m_cbrt(double)", asFUNCTION(m_cbrt));
    reg(engine, "double m_pow(double, double)", asFUNCTION(m_pow));
    reg(engine, "double m_fabs(double)", asFUNCTION(m_fabs));
    reg(engine, "double m_floor(double)", asFUNCTION(m_floor));
    reg(engine, "double m_ceil(double)", asFUNCTION(m_ceil));
    reg(engine, "double m_fmod(double, double)", asFUNCTION(m_fmod));
    reg(engine, "bool m_isfinite(double)", asFUNCTION(m_isfinite));

    asIScriptModule *mod = engine->GetModule("calc", asGM_ALWAYS_CREATE);
    int r = mod->AddScriptSection("calc.as", source.c_str(), source.size());
    if (r < 0) {
        std::fprintf(stderr, "Failed to add script section\n");
        return 1;
    }
    r = mod->Build();
    if (r < 0) {
        std::fprintf(stderr, "Failed to build calc.as\n");
        return 1;
    }
    asIScriptFunction *func = mod->GetFunctionByDecl("int main()");
    if (!func) {
        std::fprintf(stderr, "No int main() found in calc.as\n");
        return 1;
    }
    asIScriptContext *ctx = engine->CreateContext();
    if (!ctx) {
        std::fprintf(stderr, "Failed to create script context\n");
        return 1;
    }
    r = ctx->Prepare(func);
    if (r < 0) {
        std::fprintf(stderr, "Failed to prepare script main()\n");
        return 1;
    }
    r = ctx->Execute();
    int exit_code = 1;
    if (r == asEXECUTION_FINISHED) {
        exit_code = static_cast<int>(ctx->GetReturnDWord());
    } else {
        std::fprintf(stderr, "Script execution failed (code %d)\n", r);
        if (r == asEXECUTION_EXCEPTION) {
            std::fprintf(stderr, "Exception: %s\n", ctx->GetExceptionString());
        }
    }
    ctx->Release();
    engine->ShutDownAndRelease();
    return exit_code;
}
