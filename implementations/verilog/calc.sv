// Polycalc scientific calculator implemented independently in SystemVerilog
// (Icarus Verilog 12.0, -g2012). Hand-written tokenizer and recursive-descent
// parser/evaluator. All tokenization, parsing, evaluation, error classification
// and number formatting run here; run.py only bridges process I/O.

module calc;

  localparam int MAXTOK = 8192;
  localparam int MAXARGS = 1024;
  localparam int MAXBUF = 16384;

  localparam int TK_END = 0, TK_NUM = 1, TK_ID = 2, TK_OP = 3,
                TK_LP = 4, TK_RP = 5, TK_BANG = 6, TK_PCT = 7;

  localparam real PI_VAL = 3.14159265358979323846;
  localparam real E_VAL = 2.71828182845904523536;
  localparam real TAU_VAL = 6.28318530717958647692;
  localparam real PHI_VAL = 1.61803398874989484820;
  localparam real LN2_VAL = 0.69314718055994530942;
  localparam real DBL_MAX = 1.7976931348623157e+308;

  // Error codes: 0 ok, 1 syntax, 2 division by zero, 3 domain, 4 overflow
  integer errc;
  integer tp;
  integer tk_n;
  integer tk_kind [0:MAXTOK-1];
  integer tk_op [0:MAXTOK-1];
  real tk_num [0:MAXTOK-1];
  string tk_txt [0:MAXTOK-1];

  bit deg_mode;
  real ans_val;
  bit is_cli;      // 1 = single-shot (errors to stderr+exit 1), 0 = stdin stream
  integer got_data;

  function automatic string err_name(input integer code);
    case (code)
      2: return "division by zero";
      3: return "domain";
      4: return "overflow";
      default: return "syntax";
    endcase
  endfunction

  function automatic void fail(input integer code);
    if (errc == 0) errc = code;
  endfunction

  function automatic real chk(input real x);
    if ((x != x) || (x > DBL_MAX) || (x < -DBL_MAX)) begin
      fail(4);
      return 0.0;
    end
    return x;
  endfunction

  function automatic bit is_space(input byte c);
    return (c == 8'd32 || c == 8'd9 || c == 8'd10 || c == 8'd13 || c == 8'd11 || c == 8'd12);
  endfunction

  function automatic bit is_digit(input byte c);
    return (c >= 8'd48 && c <= 8'd57);
  endfunction

  function automatic bit is_alpha(input byte c);
    return ((c >= 8'd97 && c <= 8'd122) || (c >= 8'd65 && c <= 8'd90) || c == 8'd95);
  endfunction

  function automatic bit is_alnum(input byte c);
    return (is_alpha(c) || is_digit(c));
  endfunction

  function automatic string trim_str(input string s);
    integer a, b, n;
    begin
      n = s.len();
      a = 0;
      b = n - 1;
      while (a < n && is_space(s[a])) a = a + 1;
      while (b >= a && is_space(s[b])) b = b - 1;
      if (a > b) return "";
      return s.substr(a, b);
    end
  endfunction

  function automatic string lower_str(input string s);
    string out;
    byte c;
    integer i, n;
    begin
      out = "";
      n = s.len();
      for (i = 0; i < n; i = i + 1) begin
        c = s[i];
        if (c >= 8'd65 && c <= 8'd90) c = c + 32;
        out = {out, $sformatf("%c", c)};
      end
      return out;
    end
  endfunction

  // Read one line from file descriptor; strips CR/LF.
  // Sets got_data=1 when bytes were read (including a blank line).
  function automatic string read_line_fd(input integer fd);
    reg [8*MAXBUF-1:0] raw;
    integer n, k;
    string out;
    begin
      raw = '0;
      n = $fgets(raw, fd);
      got_data = (n > 0);
      out = "";
      if (n > 0) begin
        for (k = 0; k < n; k = k + 1) begin
          out = {out, $sformatf("%c", raw[8*(n-1-k) +: 8])};
        end
        while (out.len() > 0 && (out[out.len()-1] == 10 || out[out.len()-1] == 13)) begin
          out = out.substr(0, out.len()-2);
        end
      end
      return out;
    end
  endfunction

  function automatic int func_id(input string name);
    if (name == "sqrt") return 1;
    if (name == "cbrt") return 2;
    if (name == "abs") return 3;
    if (name == "ln") return 4;
    if (name == "log") return 5;
    if (name == "log2") return 6;
    if (name == "exp") return 7;
    if (name == "sin") return 8;
    if (name == "cos") return 9;
    if (name == "tan") return 10;
    if (name == "asin") return 11;
    if (name == "acos") return 12;
    if (name == "atan") return 13;
    if (name == "sinh") return 14;
    if (name == "cosh") return 15;
    if (name == "tanh") return 16;
    if (name == "asinh") return 17;
    if (name == "acosh") return 18;
    if (name == "atanh") return 19;
    if (name == "floor") return 20;
    if (name == "ceil") return 21;
    if (name == "round") return 22;
    return 0;
  endfunction

  function automatic void tokenize(input string s);
    integer i, n, j, start;
    byte c;
    real v;
    string txt;
    begin
      errc = 0;
      tk_n = 0;
      i = 0;
      n = s.len();
      while (i < n && errc == 0) begin
        c = s[i];
        if (is_space(c)) begin
          i = i + 1;
        end else if (is_digit(c) || (c == "." && i + 1 < n && is_digit(s[i+1]))) begin
          start = i;
          while (i < n && is_digit(s[i])) i = i + 1;
          if (i < n && s[i] == ".") begin
            i = i + 1;
            while (i < n && is_digit(s[i])) i = i + 1;
          end
          if (i < n && (s[i] == "e" || s[i] == "E")) begin
            j = i + 1;
            if (j < n && (s[j] == "+" || s[j] == "-")) j = j + 1;
            if (j < n && is_digit(s[j])) begin
              i = j;
              while (i < n && is_digit(s[i])) i = i + 1;
            end
          end
          if (tk_n >= MAXTOK) fail(1);
          else begin
            txt = s.substr(start, i - 1);
            tk_kind[tk_n] = TK_NUM;
            tk_txt[tk_n] = txt;
            if ($sscanf(txt, "%g", v) != 1) begin
              tk_num[tk_n] = 0.0;
              fail(1);
            end else begin
              tk_num[tk_n] = v;
            end
            tk_n = tk_n + 1;
          end
        end else if (is_alpha(c)) begin
          start = i;
          while (i < n && is_alnum(s[i])) i = i + 1;
          if (tk_n >= MAXTOK) fail(1);
          else begin
            tk_kind[tk_n] = TK_ID;
            tk_txt[tk_n] = s.substr(start, i - 1);
            tk_n = tk_n + 1;
          end
        end else if (c == "+" || c == "-" || c == "*" || c == "/" || c == "^") begin
          if (tk_n >= MAXTOK) fail(1);
          else begin
            tk_kind[tk_n] = TK_OP;
            tk_op[tk_n] = c;
            tk_n = tk_n + 1;
          end
          i = i + 1;
        end else if (c == "(" || c == ")" || c == "!" || c == "%") begin
          if (tk_n >= MAXTOK) fail(1);
          else begin
            case (c)
              "(": tk_kind[tk_n] = TK_LP;
              ")": tk_kind[tk_n] = TK_RP;
              "!": tk_kind[tk_n] = TK_BANG;
              default: tk_kind[tk_n] = TK_PCT;
            endcase
            tk_n = tk_n + 1;
          end
          i = i + 1;
        end else begin
          fail(1);
        end
      end
      if (tk_n >= MAXTOK) fail(1);
      else begin
        tk_kind[tk_n] = TK_END;
        tk_txt[tk_n] = "";
        tk_n = tk_n + 1;
      end
    end
  endfunction

  function automatic real factorial_op(input real x);
    real r;
    integer i, n;
    begin
      if (errc != 0) return 0.0;
      if (x < 0.0 || x != $floor(x)) begin
        fail(3);
        return 0.0;
      end
      if (x > 170.0) begin
        fail(4);
        return 0.0;
      end
      n = $floor(x);
      r = 1.0;
      for (i = 2; i <= n; i = i + 1) r = r * i;
      return chk(r);
    end
  endfunction

  function automatic real power_op(input real a, input real b);
    real m, res;
    begin
      if (errc != 0) return 0.0;
      if (b == 0.0) return 1.0;
      if (a == 0.0) begin
        if (b < 0.0) begin
          fail(3);
          return 0.0;
        end
        return 0.0;
      end
      if (a < 0.0) begin
        if (b != $floor(b)) begin
          fail(3);
          return 0.0;
        end
        m = $pow(-a, b);
        res = chk(m);
        if (errc != 0) return 0.0;
        if ($floor(b / 2.0) * 2.0 != b) res = -res;
        return chk(res);
      end
      res = $pow(a, b);
      return chk(res);
    end
  endfunction

  // Exact fmod with dividend sign, computed without quotient overflow.
  function automatic real fmod_op(input real a, input real b);
    real r, d, d2;
    begin
      if (errc != 0) return 0.0;
      if (b == 0.0) begin
        fail(2);
        return 0.0;
      end
      r = (a < 0.0) ? -a : a;
      d = (b < 0.0) ? -b : b;
      if (r < d) return a;
      // Scale d by powers of two to just below r without overflow.
      d2 = d;
      while (d2 <= r / 2.0) d2 = d2 * 2.0;
      while (d2 >= d) begin
        if (r >= d2) r = r - d2;
        d2 = d2 / 2.0;
      end
      if (a < 0.0) r = -r;
      return chk(r);
    end
  endfunction

  function automatic real call_func(input integer fid, input real x);
    real rad, r;
    begin
      if (errc != 0) return 0.0;
      r = 0.0;
      case (fid)
        1: begin // sqrt
          if (x < 0.0) fail(3); else r = $sqrt(x);
        end
        2: begin // cbrt
          if (x < 0.0) r = -$pow(-x, 1.0 / 3.0); else r = $pow(x, 1.0 / 3.0);
        end
        3: r = (x < 0.0) ? -x : x;
        4: begin
          if (x <= 0.0) fail(3); else r = $ln(x);
        end
        5: begin
          if (x <= 0.0) fail(3); else r = $log10(x);
        end
        6: begin
          if (x <= 0.0) fail(3); else r = $ln(x) / LN2_VAL;
        end
        7: r = $exp(x);
        8: begin
          rad = deg_mode ? (x * PI_VAL / 180.0) : x;
          r = $sin(rad);
        end
        9: begin
          rad = deg_mode ? (x * PI_VAL / 180.0) : x;
          r = $cos(rad);
        end
        10: begin
          rad = deg_mode ? (x * PI_VAL / 180.0) : x;
          r = $tan(rad);
        end
        11: begin
          if (x < -1.0 || x > 1.0) fail(3);
          else begin
            r = $asin(x);
            if (deg_mode) r = r * 180.0 / PI_VAL;
          end
        end
        12: begin
          if (x < -1.0 || x > 1.0) fail(3);
          else begin
            r = $acos(x);
            if (deg_mode) r = r * 180.0 / PI_VAL;
          end
        end
        13: begin
          r = $atan(x);
          if (deg_mode) r = r * 180.0 / PI_VAL;
        end
        14: r = $sinh(x);
        15: r = $cosh(x);
        16: r = $tanh(x);
        17: r = $asinh(x);
        18: begin
          if (x < 1.0) fail(3); else r = $acosh(x);
        end
        19: begin
          if (x <= -1.0 || x >= 1.0) fail(3); else r = $atanh(x);
        end
        20: r = $floor(x);
        21: r = $ceil(x);
        22: r = (x >= 0.0) ? $floor(x + 0.5) : $ceil(x - 0.5);
        default: fail(1);
      endcase
      if (errc != 0) return 0.0;
      return chk(r);
    end
  endfunction

  function automatic real parse_primary();
    real v;
    integer fid;
    string name;
    begin
      if (errc != 0) return 0.0;
      if (tk_kind[tp] == TK_NUM) begin
        v = chk(tk_num[tp]);
        tp = tp + 1;
        return v;
      end else if (tk_kind[tp] == TK_LP) begin
        tp = tp + 1;
        v = parse_add();
        if (errc != 0) return 0.0;
        if (tk_kind[tp] != TK_RP) begin
          fail(1);
          return 0.0;
        end
        tp = tp + 1;
        return v;
      end else if (tk_kind[tp] == TK_ID) begin
        name = tk_txt[tp];
        if (name == "ans") begin
          tp = tp + 1;
          return chk(ans_val);
        end
        if (name == "pi") begin
          tp = tp + 1;
          return PI_VAL;
        end
        if (name == "e") begin
          tp = tp + 1;
          return E_VAL;
        end
        if (name == "tau") begin
          tp = tp + 1;
          return TAU_VAL;
        end
        if (name == "phi") begin
          tp = tp + 1;
          return PHI_VAL;
        end
        fid = func_id(name);
        if (fid == 0) begin
          fail(1);
          return 0.0;
        end
        tp = tp + 1;
        if (tk_kind[tp] != TK_LP) begin
          fail(1);
          return 0.0;
        end
        tp = tp + 1;
        v = parse_add();
        if (errc != 0) return 0.0;
        if (tk_kind[tp] != TK_RP) begin
          fail(1);
          return 0.0;
        end
        tp = tp + 1;
        return call_func(fid, v);
      end
      fail(1);
      return 0.0;
    end
  endfunction

  function automatic real parse_postfix();
    real v;
    begin
      v = parse_primary();
      while (errc == 0 && (tk_kind[tp] == TK_BANG || tk_kind[tp] == TK_PCT)) begin
        if (tk_kind[tp] == TK_BANG) v = factorial_op(v);
        else v = chk(v / 100.0);
        tp = tp + 1;
      end
      return v;
    end
  endfunction

  function automatic real parse_power();
    real b, e;
    begin
      b = parse_postfix();
      if (errc != 0) return 0.0;
      if (tk_kind[tp] == TK_OP && tk_op[tp] == "^") begin
        tp = tp + 1;
        e = parse_unary();
        if (errc != 0) return 0.0;
        return power_op(b, e);
      end
      return b;
    end
  endfunction

  function automatic real parse_unary();
    real v;
    byte opch;
    begin
      if (errc != 0) return 0.0;
      if (tk_kind[tp] == TK_OP && (tk_op[tp] == "+" || tk_op[tp] == "-")) begin
        opch = tk_op[tp];
        tp = tp + 1;
        v = parse_unary();
        if (errc != 0) return 0.0;
        if (opch == "-") return chk(-v);
        return v;
      end
      return parse_power();
    end
  endfunction

  function automatic real parse_mul();
    real v, rhs;
    integer opkind; // 1 mul, 2 div, 3 mod, 4 implicit mul
    bit loop_done;
    begin
      v = parse_unary();
      loop_done = 0;
      while (errc == 0 && !loop_done) begin
        opkind = 0;
        if (tk_kind[tp] == TK_OP && (tk_op[tp] == "*" || tk_op[tp] == "/")) begin
          opkind = (tk_op[tp] == "*") ? 1 : 2;
          tp = tp + 1;
        end else if (tk_kind[tp] == TK_ID && tk_txt[tp] == "mod") begin
          opkind = 3;
          tp = tp + 1;
        end else if (tk_kind[tp] == TK_LP || tk_kind[tp] == TK_ID) begin
          opkind = 4;
        end
        if (opkind == 0) loop_done = 1;
        else begin
          rhs = parse_unary();
          if (errc == 0) begin
            case (opkind)
              1, 4: v = chk(v * rhs);
              2: begin
                if (rhs == 0.0) fail(2); else v = chk(v / rhs);
              end
              3: v = fmod_op(v, rhs);
            endcase
          end
        end
      end
      return v;
    end
  endfunction

  function automatic real parse_add();
    real v, rhs;
    byte opch;
    begin
      v = parse_mul();
      while (errc == 0 && tk_kind[tp] == TK_OP && (tk_op[tp] == "+" || tk_op[tp] == "-")) begin
        opch = tk_op[tp];
        tp = tp + 1;
        rhs = parse_mul();
        if (errc != 0) return 0.0;
        if (opch == "+") v = chk(v + rhs);
        else v = chk(v - rhs);
      end
      return v;
    end
  endfunction

  bit ev_ok;
  bit pr_ok;

  function automatic real eval_line(input string line_str);
    real v;
    begin
      ev_ok = 0;
      tokenize(line_str);
      v = 0.0;
      if (errc == 0) begin
        tp = 0;
        if (tk_kind[0] == TK_END) begin
          fail(1);
        end else begin
          v = parse_add();
          if (errc == 0 && tk_kind[tp] != TK_END) fail(1);
          if (errc == 0) ev_ok = 1;
        end
      end
      return v;
    end
  endfunction

  function automatic string fmt_num(input real v);
    if (v == 0.0) return "0";
    return $sformatf("%.17g", v);
  endfunction

  // Parse a strict standalone real number for --ans / #ans.
  function automatic real parse_real_str(input string s);
    string t;
    integer i, n, ndig, j;
    real v;
    begin
      pr_ok = 0;
      v = 0.0;
      t = trim_str(s);
      n = t.len();
      i = 0;
      if (i < n && (t[i] == "+" || t[i] == "-")) i = i + 1;
      ndig = 0;
      while (i < n && is_digit(t[i])) begin
        i = i + 1;
        ndig = ndig + 1;
      end
      if (i < n && t[i] == ".") begin
        i = i + 1;
        while (i < n && is_digit(t[i])) begin
          i = i + 1;
          ndig = ndig + 1;
        end
      end
      if (ndig == 0) return 0.0;
      if (i < n && (t[i] == "e" || t[i] == "E")) begin
        i = i + 1;
        if (i < n && (t[i] == "+" || t[i] == "-")) i = i + 1;
        j = 0;
        while (i < n && is_digit(t[i])) begin
          i = i + 1;
          j = j + 1;
        end
        if (j == 0) return 0.0;
      end
      if (i != n) return 0.0;
      if ($sscanf(t, "%g", v) == 1) pr_ok = 1;
      return v;
    end
  endfunction

  function automatic void directive_line(input string s);
    string t, w1;
    integer i, n, pos, vstart, vend;
    real v;
    begin
      t = trim_str(s);
      n = t.len();
      i = 0;
      while (i < n && !is_space(t[i])) i = i + 1;
      w1 = lower_str(t.substr(0, i - 1));
      if (w1 == "#deg") deg_mode = 1'b1;
      else if (w1 == "#rad") deg_mode = 1'b0;
      else if (w1 == "#ans") begin
        vstart = i;
        while (vstart < n && is_space(t[vstart])) vstart = vstart + 1;
        vend = vstart;
        while (vend < n && !is_space(t[vend])) vend = vend + 1;
        if (vstart < vend) begin
          v = parse_real_str(t.substr(vstart, vend - 1));
          if (pr_ok) ans_val = v;
        end
      end
    end
  endfunction

  function automatic void run_stdin();
    integer fd;
    string line, t;
    real v;
    bit ok, done;
    begin
      fd = $fopen("/dev/stdin", "r");
      if (fd == 0) begin
        $finish(0);
        return;
      end
      done = 0;
      while (!done && !$feof(fd)) begin
        line = read_line_fd(fd);
        if (!got_data && $feof(fd)) done = 1;
        else begin
          t = trim_str(line);
          if (t.len() == 0) done = 1;
          else if (t[0] == "#") directive_line(t);
          else begin
            v = eval_line(t);
            ok = ev_ok;
            if (ok) begin
              ans_val = v;
              $display("%s", fmt_num(v));
            end else begin
              $display("Error: %s", err_name(errc));
            end
          end
        end
      end
      $fclose(fd);
      $finish(0);
    end
  endfunction

  string args_arr [0:MAXARGS-1];

  initial begin
    string argfile, line, expr, a;
    integer fd, nargs, i;
    real v, av;
    bit ok, seen;
    is_cli = $value$plusargs("ARGFILE=%s", argfile);
    deg_mode = 1'b0;
    ans_val = 0.0;
    if (is_cli) begin
      nargs = 0;
      fd = $fopen(argfile, "r");
      if (fd != 0) begin
        while (!$feof(fd) && nargs < MAXARGS) begin
          line = read_line_fd(fd);
          if (got_data) begin
            args_arr[nargs] = line;
            nargs = nargs + 1;
          end
        end
        $fclose(fd);
      end
      expr = "";
      seen = 0;
      i = 0;
      while (i < nargs) begin
        a = args_arr[i];
        if (a == "--deg") deg_mode = 1'b1;
        else if (a == "--rad") deg_mode = 1'b0;
        else if (a == "--ans") begin
          if (i + 1 >= nargs) begin
            $display("Error: syntax");
            $finish_and_return(1);
          end
          i = i + 1;
          av = parse_real_str(args_arr[i]);
          if (!pr_ok) begin
            $display("Error: syntax");
            $finish_and_return(1);
          end
          ans_val = av;
        end else if (a == "--help" || a == "-h") begin
          $display("Usage: calc [--deg|--rad] [--ans N] <expr>");
          $finish(0);
        end else begin
          if (!seen) expr = a;
          else expr = {expr, " ", a};
          seen = 1;
        end
        i = i + 1;
      end
      if (!seen) begin
        run_stdin();
      end else begin
        v = eval_line(expr);
        ok = ev_ok;
        if (!ok) begin
          $display("Error: %s", err_name(errc));
          $finish_and_return(1);
        end else begin
          $display("%s", fmt_num(v));
          $finish(0);
        end
      end
    end else begin
      run_stdin();
    end
    $finish(0);
  end

endmodule
