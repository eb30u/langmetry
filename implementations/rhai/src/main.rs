use rhai::{Array, Dynamic, Engine, Scope};
use std::io::{self, BufRead, Write};
use std::process::ExitCode;

fn format_number(x: f64) -> String {
    if x == 0.0 {
        return "0".to_string();
    }

    x.to_string()
}

fn register_natives(engine: &mut Engine) {
    engine.register_fn("char_code", |c: char| c as u32 as i64);
    engine.register_fn("format_number", |x: f64| format_number(x));
    engine.register_fn("calc_abs", |x: f64| x.abs());
    engine.register_fn("calc_sqrt", |x: f64| x.sqrt());
    engine.register_fn("calc_cbrt", |x: f64| x.cbrt());
    engine.register_fn("calc_ln", |x: f64| x.ln());
    engine.register_fn("calc_log10", |x: f64| x.log10());
    engine.register_fn("calc_log2", |x: f64| x.log2());
    engine.register_fn("calc_exp", |x: f64| x.exp());
    engine.register_fn("calc_sin", |x: f64| x.sin());
    engine.register_fn("calc_cos", |x: f64| x.cos());
    engine.register_fn("calc_tan", |x: f64| x.tan());
    engine.register_fn("calc_asin", |x: f64| x.asin());
    engine.register_fn("calc_acos", |x: f64| x.acos());
    engine.register_fn("calc_atan", |x: f64| x.atan());
    engine.register_fn("calc_sinh", |x: f64| x.sinh());
    engine.register_fn("calc_cosh", |x: f64| x.cosh());
    engine.register_fn("calc_tanh", |x: f64| x.tanh());
    engine.register_fn("calc_asinh", |x: f64| x.asinh());
    engine.register_fn("calc_acosh", |x: f64| x.acosh());
    engine.register_fn("calc_atanh", |x: f64| x.atanh());
    engine.register_fn("calc_floor", |x: f64| x.floor());
    engine.register_fn("calc_ceil", |x: f64| x.ceil());
    engine.register_fn("calc_round", |x: f64| x.round());
    engine.register_fn("calc_pow", |a: f64, b: f64| a.powf(b));
    engine.register_fn("calc_fmod", |a: f64, b: f64| a % b);
    engine.register_fn("calc_to_radians", |x: f64| x.to_radians());
    engine.register_fn("calc_to_degrees", |x: f64| x.to_degrees());
    engine.register_fn("calc_is_finite", |x: f64| x.is_finite());
}

fn is_ascii_blank(line: &str) -> bool {
    line.chars()
        .all(|c| matches!(c, ' ' | '\t' | '\n' | '\r' | '\x0b' | '\x0c'))
}

// Worker thread native stack reserve: 64 MiB (64x the ~1 MiB default main-thread stack).
// Virtual reserve on Windows is committed on demand (only touched pages consume RAM).
const WORKER_STACK_BYTES: usize = 64 * 1024 * 1024;

fn main() -> ExitCode {
    let handle = match std::thread::Builder::new()
        .name("polycalc-engine".to_string())
        .stack_size(WORKER_STACK_BYTES)
        .spawn(run)
    {
        Ok(handle) => handle,
        Err(e) => {
            eprintln!("failed to start calculator worker thread: {e}");
            return ExitCode::from(1);
        }
    };

    match handle.join() {
        Ok(code) => code,
        Err(_) => {
            eprintln!("calculator worker thread panicked");
            ExitCode::from(1)
        }
    }
}

fn run() -> ExitCode {
    let mut engine = Engine::new();
    engine.set_max_call_levels(512);
    engine.set_max_operations(2_000_000);
    register_natives(&mut engine);

    let ast = match engine.compile(include_str!("../calc.rhai")) {
        Ok(ast) => ast,
        Err(e) => {
            eprintln!("{e}");
            return ExitCode::from(1);
        }
    };

    let mut scope = Scope::new();
    let args: Array = std::env::args().skip(1).map(Dynamic::from).collect();

    let startup: Array = match engine.call_fn(&mut scope, &ast, "process_cli", (args,)) {
        Ok(value) => value,
        Err(e) => {
            eprintln!("{e}");
            return ExitCode::from(1);
        }
    };

    let mode = startup[0].clone().cast::<String>();
    if mode == "stdin" {
        let mut deg = startup[4].clone().cast::<bool>();
        let mut ans = startup[5].clone().cast::<f64>();

        let stdin = io::stdin();
        let stdout = io::stdout();
        let input = stdin.lock();
        let mut out = stdout.lock();

        for line_result in input.lines() {
            let line = match line_result {
                Ok(value) => value,
                Err(_) => break,
            };

            if is_ascii_blank(&line) {
                break;
            }

            let result: Array =
                match engine.call_fn(&mut scope, &ast, "process_line", (line, deg, ans)) {
                    Ok(value) => value,
                    Err(_) => {
                        let _ = writeln!(out, "Error: syntax");
                        continue;
                    }
                };

            let output = result[0].clone().cast::<String>();
            let silent = result[1].clone().cast::<bool>();
            deg = result[2].clone().cast::<bool>();
            ans = result[3].clone().cast::<f64>();

            if !silent {
                let _ = writeln!(out, "{}", output);
            }
        }

        let _ = out.flush();
        return ExitCode::SUCCESS;
    }

    let stdout = startup[1].clone().cast::<String>();
    let stderr = startup[2].clone().cast::<String>();
    let code = startup[3].clone().cast::<i64>();

    if !stdout.is_empty() {
        println!("{}", stdout);
    }
    if !stderr.is_empty() {
        eprintln!("{}", stderr);
    }

    if code == 0 {
        ExitCode::SUCCESS
    } else {
        ExitCode::from(1)
    }
}
