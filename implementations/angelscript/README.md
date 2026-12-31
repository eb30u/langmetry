# Polycalc — AngelScript 2.39.0

AngelScript implementation of the Polycalc expression evaluator.

- `calc.as` — the complete calculator: hand-written tokenizer, recursive-descent parser/evaluator, all 22 functions, constants, implicit multiplication, postfix operators, RAD/DEG, `ans`, exact error kinds, and number formatting.
- `host.cpp` — thin C++ embedding host. It creates the AngelScript engine, registers the `std::string` add-on, exposes process I/O (`poly_print`, `poly_eprint`, `poly_readline`, `poly_arg`, `poly_argc`) and scalar double math wrappers (`m_*`), then compiles and runs `calc.as` from the current directory. It contains no expression logic.

## Build

Requires the local `g++` toolchain and the prebuilt AngelScript library at `.tools/v35/angelscript/build/libangelscript.a`. From this directory:

```powershell
. 'D:\Polycalc\env.ps1'
g++ -O2 -std=c++17 -I ../../.tools/v35/angelscript/sdk/angelscript/include -I ../../.tools/v35/angelscript/sdk/add_on/scriptstdstring -I ../../.tools/v35/angelscript/sdk/add_on/scriptmath host.cpp ../../.tools/v35/angelscript/build/libangelscript.a -o calc_host.exe -static-libgcc -static-libstdc++ -lws2_32
```

## Run

```powershell
./calc_host.exe "2 + 3"
./calc_host.exe --deg "sin(30)"
./calc_host.exe --ans 5 "ans + 2"
Get-Content expressions.txt | ./calc_host.exe
```

Single-shot errors print `Error: <kind>` to stderr and exit 1. With no expression argument, the host reads expressions from stdin until EOF or a blank line, printing one result or `Error: <kind>` per line to stdout and exiting 0.
