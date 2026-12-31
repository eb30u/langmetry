// Polycalc — single-file std-only Rust implementation (no external crates).
// Build: rustc -O calc.rs -o calc.exe   (or -o calc on Unix)

use std::env;
use std::f64::consts::{E, PI, TAU};
use std::io::{self, BufRead, Write};
use std::process;

const PHI: f64 = 1.618033988749895;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum CalcError {
    Syntax,
    DivisionByZero,
    Domain,
    Overflow,
}

impl CalcError {
    fn kind(self) -> &'static str {
        match self {
            CalcError::Syntax => "syntax",
            CalcError::DivisionByZero => "division by zero",
            CalcError::Domain => "domain",
            CalcError::Overflow => "overflow",
        }
    }
}

#[derive(Debug, Clone, PartialEq)]
enum Tok {
    Num(f64),
    Ident(String),
    Plus,
    Minus,
    Star,
    Slash,
    Caret,
    LParen,
    RParen,
    Bang,
    Percent,
}

fn tokenize(input: &str) -> Result<Vec<Tok>, CalcError> {
    let chars: Vec<char> = input.chars().collect();
    let len = chars.len();
    let mut i = 0usize;
    let mut toks: Vec<Tok> = Vec::new();

    while i < len {
        let c = chars[i];
        if c.is_whitespace() {
            i += 1;
            continue;
        }
        match c {
            '+' => {
                toks.push(Tok::Plus);
                i += 1;
            }
            '-' => {
                toks.push(Tok::Minus);
                i += 1;
            }
            '*' => {
                toks.push(Tok::Star);
                i += 1;
            }
            '/' => {
                toks.push(Tok::Slash);
                i += 1;
            }
            '^' => {
                toks.push(Tok::Caret);
                i += 1;
            }
            '(' => {
                toks.push(Tok::LParen);
                i += 1;
            }
            ')' => {
                toks.push(Tok::RParen);
                i += 1;
            }
            '!' => {
                toks.push(Tok::Bang);
                i += 1;
            }
            '%' => {
                toks.push(Tok::Percent);
                i += 1;
            }
            '0'..='9' | '.' => {
                let start = i;
                if c == '.' {
                    if i + 1 >= len || !chars[i + 1].is_ascii_digit() {
                        return Err(CalcError::Syntax);
                    }
                    i += 1;
                    while i < len && chars[i].is_ascii_digit() {
                        i += 1;
                    }
                } else {
                    while i < len && chars[i].is_ascii_digit() {
                        i += 1;
                    }
                    if i < len && chars[i] == '.' {
                        i += 1;
                        while i < len && chars[i].is_ascii_digit() {
                            i += 1;
                        }
                    }
                }
                // Exponent only if e/E followed by optional sign and at least one digit.
                if i < len && (chars[i] == 'e' || chars[i] == 'E') {
                    let mut j = i + 1;
                    if j < len && (chars[j] == '+' || chars[j] == '-') {
                        j += 1;
                    }
                    if j < len && chars[j].is_ascii_digit() {
                        i = j;
                        while i < len && chars[i].is_ascii_digit() {
                            i += 1;
                        }
                    }
                }
                let mut s: String = chars[start..i].iter().collect();
                if s.starts_with('.') {
                    s.insert(0, '0');
                }
                s = s.replace(".e", ".0e").replace(".E", ".0E");
                if s.ends_with('.') {
                    s.push('0');
                }
                let n: f64 = s.parse().map_err(|_| CalcError::Syntax)?;
                toks.push(Tok::Num(n));
            }
            'a'..='z' | 'A'..='Z' => {
                let start = i;
                while i < len && chars[i].is_ascii_alphabetic() {
                    i += 1;
                }
                let mut name: String = chars[start..i].iter().collect();
                // `log2` is the only identifier containing a digit.
                if name == "log" && i < len && chars[i] == '2' {
                    name.push('2');
                    i += 1;
                }
                toks.push(Tok::Ident(name));
            }
            _ => return Err(CalcError::Syntax),
        }
    }
    Ok(toks)
}

fn is_function(name: &str) -> bool {
    matches!(
        name,
        "sqrt"
            | "cbrt"
            | "abs"
            | "ln"
            | "log"
            | "log2"
            | "exp"
            | "sin"
            | "cos"
            | "tan"
            | "asin"
            | "acos"
            | "atan"
            | "sinh"
            | "cosh"
            | "tanh"
            | "asinh"
            | "acosh"
            | "atanh"
            | "floor"
            | "ceil"
            | "round"
    )
}

fn finite(v: f64) -> Result<f64, CalcError> {
    if v.is_finite() {
        Ok(v)
    } else {
        Err(CalcError::Overflow)
    }
}

fn factorial(x: f64) -> Result<f64, CalcError> {
    if x < 0.0 || x.fract() != 0.0 {
        return Err(CalcError::Domain);
    }
    if x > 170.0 {
        return Err(CalcError::Overflow);
    }
    let n = x as u32;
    let mut r = 1.0f64;
    let mut k = 2u32;
    while k <= n {
        r *= k as f64;
        if !r.is_finite() {
            return Err(CalcError::Overflow);
        }
        k += 1;
    }
    Ok(r)
}

fn apply_pow(base: f64, exp: f64) -> Result<f64, CalcError> {
    if base == 0.0 && exp < 0.0 {
        return Err(CalcError::Domain);
    }
    if base < 0.0 && exp.fract() != 0.0 {
        return Err(CalcError::Domain);
    }
    finite(base.powf(exp))
}

fn apply_function(name: &str, x: f64, deg: bool) -> Result<f64, CalcError> {
    match name {
        "sqrt" => {
            if x < 0.0 {
                Err(CalcError::Domain)
            } else {
                finite(x.sqrt())
            }
        }
        "cbrt" => finite(x.cbrt()),
        "abs" => finite(x.abs()),
        "ln" => {
            if x <= 0.0 {
                Err(CalcError::Domain)
            } else {
                finite(x.ln())
            }
        }
        "log" => {
            if x <= 0.0 {
                Err(CalcError::Domain)
            } else {
                finite(x.log10())
            }
        }
        "log2" => {
            if x <= 0.0 {
                Err(CalcError::Domain)
            } else {
                finite(x.log2())
            }
        }
        "exp" => finite(x.exp()),
        "sin" => {
            let r = if deg { x.to_radians().sin() } else { x.sin() };
            finite(r)
        }
        "cos" => {
            let r = if deg { x.to_radians().cos() } else { x.cos() };
            finite(r)
        }
        "tan" => {
            let r = if deg { x.to_radians().tan() } else { x.tan() };
            finite(r)
        }
        "asin" => {
            if x < -1.0 || x > 1.0 {
                Err(CalcError::Domain)
            } else {
                let r = x.asin();
                finite(if deg { r.to_degrees() } else { r })
            }
        }
        "acos" => {
            if x < -1.0 || x > 1.0 {
                Err(CalcError::Domain)
            } else {
                let r = x.acos();
                finite(if deg { r.to_degrees() } else { r })
            }
        }
        "atan" => {
            let r = x.atan();
            finite(if deg { r.to_degrees() } else { r })
        }
        "sinh" => finite(x.sinh()),
        "cosh" => finite(x.cosh()),
        "tanh" => finite(x.tanh()),
        "asinh" => finite(x.asinh()),
        "acosh" => {
            if x < 1.0 {
                Err(CalcError::Domain)
            } else {
                finite(x.acosh())
            }
        }
        "atanh" => {
            if x <= -1.0 || x >= 1.0 {
                Err(CalcError::Domain)
            } else {
                finite(x.atanh())
            }
        }
        "floor" => finite(x.floor()),
        "ceil" => finite(x.ceil()),
        "round" => finite(x.round()),
        _ => Err(CalcError::Syntax),
    }
}

struct Parser {
    toks: Vec<Tok>,
    pos: usize,
    deg: bool,
    ans: f64,
}

impl Parser {
    fn new(toks: Vec<Tok>, deg: bool, ans: f64) -> Self {
        Parser {
            toks,
            pos: 0,
            deg,
            ans,
        }
    }

    fn peek(&self) -> Option<&Tok> {
        self.toks.get(self.pos)
    }

    fn prev_can_end_value(&self) -> bool {
        if self.pos == 0 {
            return false;
        }
        matches!(
            self.toks[self.pos - 1],
            Tok::Num(_) | Tok::RParen | Tok::Ident(_)
        )
    }

    fn parse_expr(&mut self) -> Result<f64, CalcError> {
        let mut val = self.parse_term()?;
        loop {
            match self.peek() {
                Some(Tok::Plus) => {
                    self.pos += 1;
                    let rhs = self.parse_term()?;
                    val = finite(val + rhs)?;
                }
                Some(Tok::Minus) => {
                    self.pos += 1;
                    let rhs = self.parse_term()?;
                    val = finite(val - rhs)?;
                }
                _ => break,
            }
        }
        Ok(val)
    }

    fn parse_term(&mut self) -> Result<f64, CalcError> {
        let mut val = self.parse_unary()?;
        loop {
            match self.peek() {
                Some(Tok::Star) => {
                    self.pos += 1;
                    let rhs = self.parse_unary()?;
                    val = finite(val * rhs)?;
                }
                Some(Tok::Slash) => {
                    self.pos += 1;
                    let rhs = self.parse_unary()?;
                    if rhs == 0.0 {
                        return Err(CalcError::DivisionByZero);
                    }
                    val = finite(val / rhs)?;
                }
                Some(Tok::Ident(s)) if s == "mod" => {
                    self.pos += 1;
                    let rhs = self.parse_unary()?;
                    if rhs == 0.0 {
                        return Err(CalcError::DivisionByZero);
                    }
                    val = finite(val % rhs)?;
                }
                Some(Tok::LParen) | Some(Tok::Ident(_)) => {
                    if !self.prev_can_end_value() {
                        break;
                    }
                    // Implicit multiplication behaves like `*`.
                    let rhs = self.parse_unary()?;
                    val = finite(val * rhs)?;
                }
                _ => break,
            }
        }
        Ok(val)
    }

    fn parse_unary(&mut self) -> Result<f64, CalcError> {
        match self.peek() {
            Some(Tok::Plus) => {
                self.pos += 1;
                self.parse_unary()
            }
            Some(Tok::Minus) => {
                self.pos += 1;
                let v = self.parse_unary()?;
                finite(-v)
            }
            _ => self.parse_power(),
        }
    }

    fn parse_power(&mut self) -> Result<f64, CalcError> {
        let base = self.parse_postfix()?;
        if let Some(Tok::Caret) = self.peek() {
            self.pos += 1;
            // Right-associative, and right operand may start with unary signs.
            let exp = self.parse_unary()?;
            apply_pow(base, exp)
        } else {
            Ok(base)
        }
    }

    fn parse_postfix(&mut self) -> Result<f64, CalcError> {
        let mut val = self.parse_primary()?;
        loop {
            match self.peek() {
                Some(Tok::Bang) => {
                    self.pos += 1;
                    val = factorial(val)?;
                }
                Some(Tok::Percent) => {
                    self.pos += 1;
                    val = finite(val / 100.0)?;
                }
                _ => break,
            }
        }
        Ok(val)
    }

    fn parse_primary(&mut self) -> Result<f64, CalcError> {
        let tok = self.peek().cloned().ok_or(CalcError::Syntax)?;
        match tok {
            Tok::Num(n) => {
                self.pos += 1;
                finite(n)
            }
            Tok::Ident(name) => {
                self.pos += 1;
                match name.as_str() {
                    "pi" => Ok(PI),
                    "e" => Ok(E),
                    "tau" => Ok(TAU),
                    "phi" => Ok(PHI),
                    "ans" => Ok(self.ans),
                    _ if is_function(&name) => {
                        match self.peek() {
                            Some(Tok::LParen) => {
                                self.pos += 1;
                            }
                            _ => return Err(CalcError::Syntax),
                        }
                        let arg = self.parse_expr()?;
                        match self.peek() {
                            Some(Tok::RParen) => {
                                self.pos += 1;
                            }
                            _ => return Err(CalcError::Syntax),
                        }
                        apply_function(&name, arg, self.deg)
                    }
                    _ => Err(CalcError::Syntax),
                }
            }
            Tok::LParen => {
                self.pos += 1;
                let v = self.parse_expr()?;
                match self.peek() {
                    Some(Tok::RParen) => {
                        self.pos += 1;
                        Ok(v)
                    }
                    _ => Err(CalcError::Syntax),
                }
            }
            _ => Err(CalcError::Syntax),
        }
    }
}

fn evaluate(expr: &str, deg: bool, ans: f64) -> Result<f64, CalcError> {
    let toks = tokenize(expr)?;
    if toks.is_empty() {
        return Err(CalcError::Syntax);
    }
    let mut parser = Parser::new(toks, deg, ans);
    let value = parser.parse_expr()?;
    if parser.pos != parser.toks.len() {
        return Err(CalcError::Syntax);
    }
    Ok(value)
}

fn format_result(v: f64) -> String {
    let v = if v == 0.0 { 0.0 } else { v };
    format!("{}", v)
}

fn run_stdin() -> i32 {
    let stdin = io::stdin();
    let stdout = io::stdout();
    let mut out = stdout.lock();
    let mut deg = false;
    let mut ans = 0.0f64;

    for line in stdin.lock().lines() {
        let line = match line {
            Ok(l) => l,
            Err(_) => break,
        };
        let trimmed = line.trim();
        if trimmed.is_empty() {
            break;
        }
        if trimmed.starts_with('#') {
            let mut parts = trimmed.split_whitespace();
            let cmd = parts.next().unwrap_or("");
            match cmd {
                "#deg" => deg = true,
                "#rad" => deg = false,
                "#ans" => {
                    if let Some(v) = parts.next() {
                        if let Ok(n) = v.parse::<f64>() {
                            if n.is_finite() {
                                ans = n;
                            }
                        }
                    }
                }
                _ => {}
            }
            continue;
        }
        match evaluate(trimmed, deg, ans) {
            Ok(v) => {
                let _ = writeln!(out, "{}", format_result(v));
                let _ = out.flush();
                ans = v;
            }
            Err(e) => {
                let _ = writeln!(out, "Error: {}", e.kind());
                let _ = out.flush();
            }
        }
    }
    0
}

fn usage() {
    println!("Polycalc (Rust)");
    println!("Usage: calc [--deg] [--ans <number>] \"<expr>\"");
    println!("       calc  (reads expressions from stdin; #deg, #rad, #ans <n>)");
}

fn main() {
    let args: Vec<String> = env::args().skip(1).collect();
    let mut deg = false;
    let mut ans = 0.0f64;
    let mut expr: Option<String> = None;
    let mut i = 0usize;

    while i < args.len() {
        let a = &args[i];
        if a == "--deg" {
            deg = true;
        } else if a == "--rad" {
            deg = false;
        } else if a == "--help" || a == "-h" {
            usage();
            process::exit(0);
        } else if a == "--ans" {
            i += 1;
            if i >= args.len() {
                eprintln!("Error: {}", CalcError::Syntax.kind());
                process::exit(1);
            }
            match args[i].parse::<f64>() {
                Ok(v) if v.is_finite() => ans = v,
                _ => {
                    eprintln!("Error: {}", CalcError::Syntax.kind());
                    process::exit(1);
                }
            }
        } else if let Some(rest) = a.strip_prefix("--ans=") {
            match rest.parse::<f64>() {
                Ok(v) if v.is_finite() => ans = v,
                _ => {
                    eprintln!("Error: {}", CalcError::Syntax.kind());
                    process::exit(1);
                }
            }
        } else if expr.is_none() {
            expr = Some(a.clone());
        }
        i += 1;
    }

    match expr {
        Some(e) => match evaluate(&e, deg, ans) {
            Ok(v) => {
                println!("{}", format_result(v));
                process::exit(0);
            }
            Err(err) => {
                eprintln!("Error: {}", err.kind());
                process::exit(1);
            }
        },
        None => {
            let code = run_stdin();
            process::exit(code);
        }
    }
}
