#!/usr/bin/env Rscript
# Polycalc engineering calculator - base R implementation (no packages).

options(warn = -1)

CONSTANTS <- list(
  pi = pi,
  e = exp(1),
  tau = 2 * pi,
  phi = (1 + sqrt(5)) / 2
)

FUNCTIONS <- c(
  "sqrt", "cbrt", "abs", "ln", "log", "log2", "exp",
  "sin", "cos", "tan", "asin", "acos", "atan",
  "sinh", "cosh", "tanh", "asinh", "acosh", "atanh",
  "floor", "ceil", "round"
)

# ---------------------------------------------------------------------------
# Errors and numeric guards
# ---------------------------------------------------------------------------

fail <- function(kind) {
  stop(structure(
    class = c("calc_error", "error", "condition"),
    list(message = kind, call = NULL, kind = kind)
  ))
}

finite <- function(x) {
  if (!is.finite(x)) fail("overflow")
  if (x == 0) 0 else x
}

# ---------------------------------------------------------------------------
# Tokenizer
# ---------------------------------------------------------------------------

is_digit <- function(ch) grepl("^[0-9]$", ch)
is_alpha <- function(ch) grepl("^[A-Za-z]$", ch)
is_ident_char <- function(ch) grepl("^[A-Za-z0-9_]$", ch)

tokenize <- function(src) {
  chars <- strsplit(src, "", fixed = TRUE)[[1]]
  n <- length(chars)
  tokens <- list()

  add <- function(kind, value) {
    tokens[[length(tokens) + 1L]] <<- list(kind = kind, value = value)
  }

  i <- 1L
  while (i <= n) {
    ch <- chars[[i]]

    if (ch %in% c(" ", "\t", "\r", "\n", "\f", "\v")) {
      i <- i + 1L
      next
    }

    if (is_digit(ch) || (ch == "." && i < n && is_digit(chars[[i + 1L]]))) {
      start <- i
      while (i <= n && is_digit(chars[[i]])) i <- i + 1L
      if (i <= n && chars[[i]] == ".") {
        i <- i + 1L
        while (i <= n && is_digit(chars[[i]])) i <- i + 1L
      }
      # An exponent is consumed only when followed by an optional sign and
      # at least one digit; otherwise "e" is left as the constant.
      if (i <= n && chars[[i]] %in% c("e", "E")) {
        j <- i + 1L
        if (j <= n && chars[[j]] %in% c("+", "-")) j <- j + 1L
        if (j <= n && is_digit(chars[[j]])) {
          i <- j + 1L
          while (i <= n && is_digit(chars[[i]])) i <- i + 1L
        }
      }
      add("NUMBER", paste(chars[start:(i - 1L)], collapse = ""))
      next
    }

    if (is_alpha(ch) || ch == "_") {
      start <- i
      i <- i + 1L
      while (i <= n && is_ident_char(chars[[i]])) i <- i + 1L
      add("IDENT", paste(chars[start:(i - 1L)], collapse = ""))
      next
    }

    if (ch %in% c("+", "-", "*", "/", "^")) {
      add("OP", ch)
      i <- i + 1L
      next
    }
    if (ch == "(") {
      add("LPAREN", ch)
      i <- i + 1L
      next
    }
    if (ch == ")") {
      add("RPAREN", ch)
      i <- i + 1L
      next
    }
    if (ch == "!") {
      add("BANG", ch)
      i <- i + 1L
      next
    }
    if (ch == "%") {
      add("PERCENT", ch)
      i <- i + 1L
      next
    }

    fail("syntax")
  }

  add("EOF", "")
  tokens
}

# ---------------------------------------------------------------------------
# Operations
# ---------------------------------------------------------------------------

calc_factorial <- function(x) {
  if (x < 0 || x != floor(x)) fail("domain")
  if (x > 170) fail("overflow")
  result <- 1
  if (x >= 2) {
    for (k in 2:x) result <- result * k
  }
  finite(result)
}

calc_power <- function(base, exponent) {
  if (base == 0 && exponent < 0) fail("domain")
  if (base < 0 && exponent != floor(exponent)) fail("domain")
  result <- suppressWarnings(base^exponent)
  if (is.nan(result)) fail("domain")
  finite(result)
}

round_half_away <- function(x) {
  magnitude <- floor(abs(x))
  if (abs(x) - magnitude >= 0.5) magnitude <- magnitude + 1
  finite(if (x < 0) -magnitude else magnitude)
}

call_function <- function(name, x, deg) {
  to_rad <- function(v) v * pi / 180
  to_deg <- function(v) v * 180 / pi

  switch(name,
    sqrt = {
      if (x < 0) fail("domain")
      finite(sqrt(x))
    },
    cbrt = finite(sign(x) * abs(x)^(1 / 3)),
    abs = finite(abs(x)),
    ln = {
      if (x <= 0) fail("domain")
      finite(log(x))
    },
    log = {
      if (x <= 0) fail("domain")
      finite(log10(x))
    },
    log2 = {
      if (x <= 0) fail("domain")
      finite(log2(x))
    },
    exp = finite(exp(x)),
    sin = finite(sin(if (deg) to_rad(x) else x)),
    cos = finite(cos(if (deg) to_rad(x) else x)),
    tan = finite(tan(if (deg) to_rad(x) else x)),
    asin = {
      if (x < -1 || x > 1) fail("domain")
      result <- asin(x)
      finite(if (deg) to_deg(result) else result)
    },
    acos = {
      if (x < -1 || x > 1) fail("domain")
      result <- acos(x)
      finite(if (deg) to_deg(result) else result)
    },
    atan = {
      result <- atan(x)
      finite(if (deg) to_deg(result) else result)
    },
    sinh = finite(sinh(x)),
    cosh = finite(cosh(x)),
    tanh = finite(tanh(x)),
    asinh = finite(asinh(x)),
    acosh = {
      if (x < 1) fail("domain")
      finite(acosh(x))
    },
    atanh = {
      if (x <= -1 || x >= 1) fail("domain")
      finite(atanh(x))
    },
    floor = finite(floor(x)),
    ceil = finite(ceiling(x)),
    round = round_half_away(x),
    fail("syntax")
  )
}

# ---------------------------------------------------------------------------
# Recursive-descent parser / evaluator
# ---------------------------------------------------------------------------

evaluate <- function(expr, ans = 0, deg = FALSE) {
  tokens <- tokenize(expr)
  pos <- 1L

  peek <- function() tokens[[pos]]

  advance <- function() {
    tok <- tokens[[pos]]
    pos <<- pos + 1L
    tok
  }

  parse_add <- function() {
    value <- parse_mul()
    repeat {
      tok <- peek()
      if (tok$kind == "OP" && tok$value %in% c("+", "-")) {
        op <- advance()$value
        rhs <- parse_mul()
        value <- if (op == "+") finite(value + rhs) else finite(value - rhs)
      } else {
        break
      }
    }
    value
  }

  parse_mul <- function() {
    value <- parse_unary()
    repeat {
      tok <- peek()
      if (tok$kind == "OP" && tok$value %in% c("*", "/")) {
        op <- advance()$value
        rhs <- parse_unary()
        if (op == "*") {
          value <- finite(value * rhs)
        } else {
          if (rhs == 0) fail("division by zero")
          value <- finite(value / rhs)
        }
      } else if (tok$kind == "IDENT" && tok$value == "mod") {
        advance()
        rhs <- parse_unary()
        if (rhs == 0) fail("division by zero")
        # fmod semantics: remainder takes the sign of the dividend.
        value <- finite(value - rhs * trunc(value / rhs))
      } else if (tok$kind == "LPAREN" ||
                 (tok$kind == "IDENT" && tok$value != "mod")) {
        # Implicit multiplication.
        rhs <- parse_unary()
        value <- finite(value * rhs)
      } else {
        break
      }
    }
    value
  }

  parse_unary <- function() {
    tok <- peek()
    if (tok$kind == "OP" && tok$value %in% c("+", "-")) {
      advance()
      value <- parse_unary()
      return(if (tok$value == "-") finite(-value) else value)
    }
    parse_power()
  }

  parse_power <- function() {
    base <- parse_postfix()
    tok <- peek()
    if (tok$kind == "OP" && tok$value == "^") {
      advance()
      exponent <- parse_unary()
      return(calc_power(base, exponent))
    }
    base
  }

  parse_postfix <- function() {
    value <- parse_primary()
    repeat {
      tok <- peek()
      if (tok$kind == "BANG") {
        advance()
        value <- calc_factorial(value)
      } else if (tok$kind == "PERCENT") {
        advance()
        value <- finite(value / 100)
      } else {
        break
      }
    }
    value
  }

  parse_primary <- function() {
    tok <- peek()
    if (tok$kind == "NUMBER") {
      advance()
      value <- suppressWarnings(as.numeric(tok$value))
      if (is.na(value)) fail("syntax")
      return(finite(value))
    }
    if (tok$kind == "LPAREN") {
      advance()
      value <- parse_add()
      if (peek()$kind != "RPAREN") fail("syntax")
      advance()
      return(value)
    }
    if (tok$kind == "IDENT") {
      name <- tok$value
      if (name == "ans") {
        advance()
        return(finite(ans))
      }
      if (name %in% names(CONSTANTS)) {
        advance()
        return(CONSTANTS[[name]])
      }
      if (name %in% FUNCTIONS) {
        advance()
        if (peek()$kind != "LPAREN") fail("syntax")
        advance()
        arg <- parse_add()
        if (peek()$kind != "RPAREN") fail("syntax")
        advance()
        return(call_function(name, arg, deg))
      }
      fail("syntax")
    }
    fail("syntax")
  }

  if (peek()$kind == "EOF") fail("syntax")
  value <- parse_add()
  if (peek()$kind != "EOF") fail("syntax")
  finite(value)
}

# ---------------------------------------------------------------------------
# Formatting and CLI
# ---------------------------------------------------------------------------

format_number <- function(value) {
  if (value == 0) return("0")
  sprintf("%.17g", value)
}

run_stdin <- function(deg, ans) {
  lines <- readLines(file("stdin"), warn = FALSE)
  for (raw in lines) {
    line <- trimws(raw)
    if (line == "") break

    if (startsWith(line, "#")) {
      parts <- strsplit(line, "[[:space:]]+")[[1]]
      directive <- tolower(parts[[1]])
      if (directive == "#deg") {
        deg <- TRUE
      } else if (directive == "#rad") {
        deg <- FALSE
      } else if (directive == "#ans" && length(parts) >= 2) {
        value <- suppressWarnings(as.numeric(parts[[2]]))
        if (!is.na(value) && is.finite(value)) ans <- value
      }
      next
    }

    result <- tryCatch(
      suppressWarnings(evaluate(line, ans, deg)),
      calc_error = function(e) e
    )
    if (inherits(result, "calc_error")) {
      cat("Error: ", result$kind, "\n", sep = "")
    } else {
      cat(format_number(result), "\n", sep = "")
      ans <- result
    }
  }
  0L
}

print_cli_error <- function(kind) {
  cat("Error: ", kind, "\n", sep = "", file = stderr())
  1L
}

main <- function(args) {
  deg <- FALSE
  ans <- 0
  positional <- character(0)
  i <- 1L
  n <- length(args)

  while (i <= n) {
    arg <- args[[i]]
    if (arg == "--deg") {
      deg <- TRUE
    } else if (arg == "--rad") {
      deg <- FALSE
    } else if (arg == "--ans") {
      if (i == n) return(print_cli_error("syntax"))
      i <- i + 1L
      value <- suppressWarnings(as.numeric(args[[i]]))
      if (is.na(value) || !is.finite(value)) return(print_cli_error("syntax"))
      ans <- if (value == 0) 0 else value
    } else if (arg %in% c("--help", "-h")) {
      cat("Usage: Rscript --vanilla calc.R [--deg] [--rad] [--ans N] <expr>\n")
      return(0L)
    } else {
      positional <- c(positional, arg)
    }
    i <- i + 1L
  }

  if (length(positional) == 0L) {
    return(run_stdin(deg, ans))
  }

  expr <- paste(positional, collapse = " ")
  result <- tryCatch(
    suppressWarnings(evaluate(expr, ans, deg)),
    calc_error = function(e) e
  )
  if (inherits(result, "calc_error")) {
    return(print_cli_error(result$kind))
  }
  cat(format_number(result), "\n", sep = "")
  0L
}

quit(save = "no", status = main(commandArgs(trailingOnly = TRUE)))
