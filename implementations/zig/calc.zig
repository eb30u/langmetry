const std = @import("std");
const Io = std.Io;

/// Errors reported by the evaluator. Each maps to one of the exact error
/// strings required by the Polycalc spec.
const CalcError = error{
    Syntax,
    DivisionByZero,
    Domain,
    Overflow,
};

fn errorKind(err: anyerror) []const u8 {
    return switch (err) {
        error.Syntax => "syntax",
        error.DivisionByZero => "division by zero",
        error.Domain => "domain",
        error.Overflow => "overflow",
        else => "overflow",
    };
}

// ---------------------------------------------------------------------------
// Tokenizer
// ---------------------------------------------------------------------------

const TokenKind = enum {
    number,
    ident,
    plus,
    minus,
    star,
    slash,
    caret,
    bang,
    percent,
    lparen,
    rparen,
    eof,
};

const Token = struct {
    kind: TokenKind,
    number: f64 = 0,
    text: []const u8 = "",
};

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn isIdentStart(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z') or c == '_';
}

fn isIdentContinue(c: u8) bool {
    return isIdentStart(c) or isDigit(c);
}

fn isWhitespace(c: u8) bool {
    return c == ' ' or c == '\t' or c == '\r' or c == '\n' or c == 0x0b or c == 0x0c;
}

fn tokenize(allocator: std.mem.Allocator, src: []const u8) ![]Token {
    var tokens: std.ArrayList(Token) = .empty;
    var i: usize = 0;

    while (i < src.len) {
        const c = src[i];

        if (isWhitespace(c)) {
            i += 1;
            continue;
        }

        // Decimal number with optional fractional part and exponent.
        // e/E starts an exponent only when followed by an optional sign and
        // at least one digit; otherwise the number ends before the e, which
        // is then tokenized as the constant e.
        if (isDigit(c) or (c == '.' and i + 1 < src.len and isDigit(src[i + 1]))) {
            const start = i;
            while (i < src.len and isDigit(src[i])) : (i += 1) {}
            if (i < src.len and src[i] == '.') {
                i += 1;
                while (i < src.len and isDigit(src[i])) : (i += 1) {}
            }
            if (i < src.len and (src[i] == 'e' or src[i] == 'E')) {
                var j = i + 1;
                if (j < src.len and (src[j] == '+' or src[j] == '-')) {
                    j += 1;
                }
                if (j < src.len and isDigit(src[j])) {
                    i = j + 1;
                    while (i < src.len and isDigit(src[i])) : (i += 1) {}
                }
            }
            const text = src[start..i];
            const value = std.fmt.parseFloat(f64, text) catch return error.Syntax;
            try tokens.append(allocator, .{ .kind = .number, .number = value, .text = text });
            continue;
        }

        if (isIdentStart(c)) {
            const start = i;
            while (i < src.len and isIdentContinue(src[i])) : (i += 1) {}
            try tokens.append(allocator, .{ .kind = .ident, .text = src[start..i] });
            continue;
        }

        const kind: TokenKind = switch (c) {
            '+' => .plus,
            '-' => .minus,
            '*' => .star,
            '/' => .slash,
            '^' => .caret,
            '!' => .bang,
            '%' => .percent,
            '(' => .lparen,
            ')' => .rparen,
            else => return error.Syntax,
        };
        try tokens.append(allocator, .{ .kind = kind });
        i += 1;
    }

    try tokens.append(allocator, .{ .kind = .eof });
    return try tokens.toOwnedSlice(allocator);
}

// ---------------------------------------------------------------------------
// Functions and math helpers
// ---------------------------------------------------------------------------

const Function = enum {
    sqrt,
    cbrt,
    abs,
    ln,
    log,
    log2,
    exp,
    sin,
    cos,
    tan,
    asin,
    acos,
    atan,
    sinh,
    cosh,
    tanh,
    asinh,
    acosh,
    atanh,
    floor,
    ceil,
    round,
};

fn lookupFunction(name: []const u8) ?Function {
    const table = .{
        .{ "sqrt", Function.sqrt },
        .{ "cbrt", Function.cbrt },
        .{ "abs", Function.abs },
        .{ "ln", Function.ln },
        .{ "log", Function.log },
        .{ "log2", Function.log2 },
        .{ "exp", Function.exp },
        .{ "sin", Function.sin },
        .{ "cos", Function.cos },
        .{ "tan", Function.tan },
        .{ "asin", Function.asin },
        .{ "acos", Function.acos },
        .{ "atan", Function.atan },
        .{ "sinh", Function.sinh },
        .{ "cosh", Function.cosh },
        .{ "tanh", Function.tanh },
        .{ "asinh", Function.asinh },
        .{ "acosh", Function.acosh },
        .{ "atanh", Function.atanh },
        .{ "floor", Function.floor },
        .{ "ceil", Function.ceil },
        .{ "round", Function.round },
    };
    inline for (table) |entry| {
        if (std.mem.eql(u8, name, entry[0])) return entry[1];
    }
    return null;
}

fn callFunction(function: Function, x: f64, deg: bool) CalcError!f64 {
    const deg_to_rad: f64 = std.math.pi / 180.0;
    const rad_to_deg: f64 = 180.0 / std.math.pi;

    switch (function) {
        .sqrt => {
            if (x < 0) return error.Domain;
            return @sqrt(x);
        },
        .cbrt => return std.math.cbrt(x),
        .abs => return @abs(x),
        .ln => {
            if (x <= 0) return error.Domain;
            return @log(x);
        },
        .log => {
            if (x <= 0) return error.Domain;
            return std.math.log10(x);
        },
        .log2 => {
            if (x <= 0) return error.Domain;
            return std.math.log2(x);
        },
        .exp => return @exp(x),
        .sin => return @sin(if (deg) x * deg_to_rad else x),
        .cos => return @cos(if (deg) x * deg_to_rad else x),
        .tan => return @tan(if (deg) x * deg_to_rad else x),
        .asin => {
            if (x < -1 or x > 1) return error.Domain;
            const value = std.math.asin(x);
            return if (deg) value * rad_to_deg else value;
        },
        .acos => {
            if (x < -1 or x > 1) return error.Domain;
            const value = std.math.acos(x);
            return if (deg) value * rad_to_deg else value;
        },
        .atan => {
            const value = std.math.atan(x);
            return if (deg) value * rad_to_deg else value;
        },
        .sinh => return std.math.sinh(x),
        .cosh => return std.math.cosh(x),
        .tanh => return std.math.tanh(x),
        .asinh => return std.math.asinh(x),
        .acosh => {
            if (x < 1) return error.Domain;
            return std.math.acosh(x);
        },
        .atanh => {
            if (x <= -1 or x >= 1) return error.Domain;
            return std.math.atanh(x);
        },
        .floor => return @floor(x),
        .ceil => return @ceil(x),
        .round => return @round(x),
    }
}

fn power(base: f64, exponent: f64) CalcError!f64 {
    if (exponent == 0) return 1.0; // Includes 0^0 = 1.
    if (base == 0) {
        if (exponent < 0) return error.Domain;
        return 0.0;
    }
    if (base < 0) {
        if (exponent != @floor(exponent)) return error.Domain;
        const magnitude = std.math.pow(f64, -base, exponent);
        return if (@mod(exponent, 2.0) != 0) -magnitude else magnitude;
    }
    return std.math.pow(f64, base, exponent);
}

fn factorial(x: f64) CalcError!f64 {
    if (x < 0 or x != @floor(x)) return error.Domain;
    if (x > 170) return error.Overflow;

    const n: usize = @intFromFloat(x);
    var result: f64 = 1.0;
    var k: usize = 2;
    while (k <= n) : (k += 1) {
        result *= @floatFromInt(k);
    }
    return result;
}

// ---------------------------------------------------------------------------
// Recursive-descent parser and evaluator
// ---------------------------------------------------------------------------

const Parser = struct {
    tokens: []const Token,
    pos: usize = 0,
    ans: f64,
    deg: bool,

    fn peek(self: *const Parser) Token {
        return self.tokens[self.pos];
    }

    fn advance(self: *Parser) Token {
        const token = self.tokens[self.pos];
        self.pos += 1;
        return token;
    }

    fn parse(self: *Parser) CalcError!f64 {
        if (self.peek().kind == .eof) return error.Syntax;
        const value = try self.parseAdd();
        if (self.peek().kind != .eof) return error.Syntax;
        return value;
    }

    fn parseAdd(self: *Parser) CalcError!f64 {
        var value = try self.parseMul();
        while (true) {
            switch (self.peek().kind) {
                .plus => {
                    _ = self.advance();
                    const rhs = try self.parseMul();
                    value += rhs;
                },
                .minus => {
                    _ = self.advance();
                    const rhs = try self.parseMul();
                    value -= rhs;
                },
                else => break,
            }
        }
        return value;
    }

    fn parseMul(self: *Parser) CalcError!f64 {
        var value = try self.parseUnary();
        while (true) {
            switch (self.peek().kind) {
                .star => {
                    _ = self.advance();
                    const rhs = try self.parseUnary();
                    value *= rhs;
                },
                .slash => {
                    _ = self.advance();
                    const rhs = try self.parseUnary();
                    if (rhs == 0) return error.DivisionByZero;
                    value /= rhs;
                },
                .ident => {
                    if (std.mem.eql(u8, self.peek().text, "mod")) {
                        _ = self.advance();
                        const rhs = try self.parseUnary();
                        if (rhs == 0) return error.DivisionByZero;
                        value = @rem(value, rhs);
                    } else {
                        // Implicit multiplication before a constant or function.
                        const rhs = try self.parseUnary();
                        value *= rhs;
                    }
                },
                .lparen => {
                    // Implicit multiplication before a parenthesized expression.
                    const rhs = try self.parseUnary();
                    value *= rhs;
                },
                else => break,
            }
        }
        return value;
    }

    fn parseUnary(self: *Parser) CalcError!f64 {
        switch (self.peek().kind) {
            .plus => {
                _ = self.advance();
                return self.parseUnary();
            },
            .minus => {
                _ = self.advance();
                const value = try self.parseUnary();
                return -value;
            },
            else => return self.parsePower(),
        }
    }

    fn parsePower(self: *Parser) CalcError!f64 {
        const base = try self.parsePostfix();
        if (self.peek().kind != .caret) return base;
        _ = self.advance();
        const exponent = try self.parseUnary();
        return power(base, exponent);
    }

    fn parsePostfix(self: *Parser) CalcError!f64 {
        var value = try self.parsePrimary();
        while (true) {
            switch (self.peek().kind) {
                .bang => {
                    _ = self.advance();
                    value = try factorial(value);
                },
                .percent => {
                    _ = self.advance();
                    value /= 100.0;
                },
                else => break,
            }
        }
        return value;
    }

    fn parsePrimary(self: *Parser) CalcError!f64 {
        const token = self.peek();
        switch (token.kind) {
            .number => {
                _ = self.advance();
                return token.number;
            },
            .lparen => {
                _ = self.advance();
                const value = try self.parseAdd();
                if (self.peek().kind != .rparen) return error.Syntax;
                _ = self.advance();
                return value;
            },
            .ident => {
                _ = self.advance();
                if (std.mem.eql(u8, token.text, "ans")) return self.ans;
                if (std.mem.eql(u8, token.text, "pi")) return std.math.pi;
                if (std.mem.eql(u8, token.text, "e")) return std.math.e;
                if (std.mem.eql(u8, token.text, "tau")) return std.math.tau;
                if (std.mem.eql(u8, token.text, "phi")) return std.math.phi;
                if (lookupFunction(token.text)) |function| {
                    if (self.peek().kind != .lparen) return error.Syntax;
                    _ = self.advance();
                    const arg = try self.parseAdd();
                    if (self.peek().kind != .rparen) return error.Syntax;
                    _ = self.advance();
                    return callFunction(function, arg, self.deg);
                }
                return error.Syntax;
            },
            else => return error.Syntax,
        }
    }
};

fn evaluate(
    allocator: std.mem.Allocator,
    expr: []const u8,
    ans: f64,
    deg: bool,
) !f64 {
    const tokens = try tokenize(allocator, expr);
    var parser: Parser = .{
        .tokens = tokens,
        .ans = ans,
        .deg = deg,
    };
    const value = try parser.parse();
    if (!std.math.isFinite(value)) return error.Overflow;
    if (value == 0) return 0.0; // Normalize negative zero.
    return value;
}

fn parseAns(text: []const u8) CalcError!f64 {
    const trimmed = std.mem.trim(u8, text, " \t\r\n\x0b\x0c");
    if (trimmed.len == 0) return error.Syntax;
    const value = std.fmt.parseFloat(f64, trimmed) catch return error.Syntax;
    if (!std.math.isFinite(value)) return error.Overflow;
    if (value == 0) return 0.0;
    return value;
}

// ---------------------------------------------------------------------------
// CLI and stdin mode
// ---------------------------------------------------------------------------

const CliOptions = struct {
    expr: ?[]const u8 = null,
    ans: f64 = 0.0,
    deg: bool = false,
};

fn printError(io: Io, err: anyerror) !void {
    var stderr_buffer: [256]u8 = undefined;
    var stderr_file_writer: Io.File.Writer = .init(.stderr(), io, &stderr_buffer);
    const stderr = &stderr_file_writer.interface;
    try stderr.print("Error: {s}\n", .{errorKind(err)});
    try stderr.flush();
}

fn printUsage(writer: *Io.Writer) !void {
    try writer.writeAll(
        "Usage: calc [--deg|--rad] [--ans <number>] [expression]\n" ++
            "Evaluate a Polycalc expression. With no expression, read expressions from stdin until EOF or a blank line.\n",
    );
}

fn runStdin(
    io: Io,
    allocator: std.mem.Allocator,
    stdout: *Io.Writer,
    options: CliOptions,
) !u8 {
    var stdin_buffer: [64 * 1024]u8 = undefined;
    var stdin_file_reader: Io.File.Reader = .init(.stdin(), io, &stdin_buffer);
    const stdin = &stdin_file_reader.interface;

    var ans = options.ans;
    var deg = options.deg;

    while (try stdin.takeDelimiter('\n')) |raw_line| {
        const line = std.mem.trim(u8, raw_line, " \t\r\n\x0b\x0c");
        if (line.len == 0) break;

        if (line[0] == '#') {
            if (std.mem.eql(u8, line, "#deg")) {
                deg = true;
            } else if (std.mem.eql(u8, line, "#rad")) {
                deg = false;
            } else if (std.mem.startsWith(u8, line, "#ans")) {
                if (line.len == 4 or isWhitespace(line[4])) {
                    const rest = std.mem.trim(u8, line["#ans".len..], " \t\r\n\x0b\x0c");
                    if (parseAns(rest)) |value| {
                        ans = value;
                    } else |_| {}
                }
            }
            continue;
        }

        const value = evaluate(allocator, line, ans, deg) catch |err| {
            try stdout.print("Error: {s}\n", .{errorKind(err)});
            try stdout.flush();
            continue;
        };
        ans = value;
        try stdout.print("{d}\n", .{value});
        try stdout.flush();
    }

    try stdout.flush();
    return 0;
}

pub fn main(init: std.process.Init) !u8 {
    const arena = init.arena.allocator();
    const args = try init.minimal.args.toSlice(arena);
    const io = init.io;

    var stdout_buffer: [4096]u8 = undefined;
    var stdout_file_writer: Io.File.Writer = .init(.stdout(), io, &stdout_buffer);
    const stdout = &stdout_file_writer.interface;

    var options: CliOptions = .{};
    var i: usize = 1;
    while (i < args.len) : (i += 1) {
        const arg = args[i];
        if (std.mem.eql(u8, arg, "--deg")) {
            options.deg = true;
        } else if (std.mem.eql(u8, arg, "--rad")) {
            options.deg = false;
        } else if (std.mem.eql(u8, arg, "--ans")) {
            if (i + 1 >= args.len) {
                try printError(io, error.Syntax);
                return 1;
            }
            i += 1;
            options.ans = parseAns(args[i]) catch |err| {
                try printError(io, err);
                return 1;
            };
        } else if (std.mem.eql(u8, arg, "--help") or std.mem.eql(u8, arg, "-h")) {
            try printUsage(stdout);
            try stdout.flush();
            return 0;
        } else if (options.expr == null) {
            options.expr = arg;
        } else {
            try printError(io, error.Syntax);
            return 1;
        }
    }

    if (options.expr) |expr| {
        const value = evaluate(arena, expr, options.ans, options.deg) catch |err| {
            try printError(io, err);
            return 1;
        };
        try stdout.print("{d}\n", .{value});
        try stdout.flush();
        return 0;
    }

    return runStdin(io, arena, stdout, options);
}
