1;
% Polycalc — GNU Octave 11.3.0 implementation (spec v1, V3.5 acceptance).
% All tokenizer, parser, evaluator, CLI and stdin logic lives in this file.

% ---------------------------------------------------------------------------
% Error helpers
% ---------------------------------------------------------------------------

function pc_fail(kind)
  if strcmp(kind, 'division by zero')
    error('poly:division', 'division by zero');
  elseif strcmp(kind, 'domain')
    error('poly:domain', 'domain');
  elseif strcmp(kind, 'overflow')
    error('poly:overflow', 'overflow');
  else
    error('poly:syntax', 'syntax');
  end
end

function pc_check_finite(v)
  if isnan(v) || isinf(v)
    pc_fail('overflow');
  end
end

% ---------------------------------------------------------------------------
% Tokenizer
% ---------------------------------------------------------------------------

function [kinds, texts] = pc_tokenize(src)
  kinds = {};
  texts = {};
  i = 1;
  n = length(src);
  while i <= n
    ch = src(i);
    if ch == ' ' || ch == char(9) || ch == char(10) || ch == char(13) || ch == char(12) || ch == char(11)
      i = i + 1;
      continue;
    end

    if (ch >= '0' && ch <= '9') || (ch == '.' && i < n && src(i + 1) >= '0' && src(i + 1) <= '9')
      start = i;
      while i <= n && src(i) >= '0' && src(i) <= '9'
        i = i + 1;
      end
      if i <= n && src(i) == '.'
        i = i + 1;
        while i <= n && src(i) >= '0' && src(i) <= '9'
          i = i + 1;
        end
      end
      % e/E starts an exponent only when followed by optional sign + digit.
      if i <= n && (src(i) == 'e' || src(i) == 'E')
        j = i + 1;
        if j <= n && (src(j) == '+' || src(j) == '-')
          j = j + 1;
        end
        if j <= n && src(j) >= '0' && src(j) <= '9'
          i = j + 1;
          while i <= n && src(i) >= '0' && src(i) <= '9'
            i = i + 1;
          end
        end
      end
      kinds{end + 1} = 'NUMBER';
      texts{end + 1} = src(start:i - 1);
      continue;
    end

    if (ch >= 'a' && ch <= 'z') || (ch >= 'A' && ch <= 'Z') || ch == '_'
      start = i;
      i = i + 1;
      while i <= n && ((src(i) >= 'a' && src(i) <= 'z') || (src(i) >= 'A' && src(i) <= 'Z') || (src(i) >= '0' && src(i) <= '9') || src(i) == '_')
        i = i + 1;
      end
      kinds{end + 1} = 'IDENT';
      texts{end + 1} = src(start:i - 1);
      continue;
    end

    if ch == '+' || ch == '-' || ch == '*' || ch == '/' || ch == '^'
      kinds{end + 1} = 'OP';
      texts{end + 1} = ch;
      i = i + 1;
      continue;
    end
    if ch == '('
      kinds{end + 1} = 'LPAREN';
      texts{end + 1} = '(';
      i = i + 1;
      continue;
    end
    if ch == ')'
      kinds{end + 1} = 'RPAREN';
      texts{end + 1} = ')';
      i = i + 1;
      continue;
    end
    if ch == '!'
      kinds{end + 1} = 'BANG';
      texts{end + 1} = '!';
      i = i + 1;
      continue;
    end
    if ch == '%'
      kinds{end + 1} = 'PERCENT';
      texts{end + 1} = '%';
      i = i + 1;
      continue;
    end
    pc_fail('syntax');
  end
  kinds{end + 1} = 'EOF';
  texts{end + 1} = '';
end

% ---------------------------------------------------------------------------
% Numeric helpers
% ---------------------------------------------------------------------------

function v = pc_parse_number(text)
  v = str2double(text);
  if isnan(v)
    pc_fail('syntax');
  end
  if isinf(v)
    pc_fail('overflow');
  end
end

function r = pc_factorial(x)
  if x < 0 || x ~= floor(x)
    pc_fail('domain');
  end
  if x > 170
    pc_fail('overflow');
  end
  r = 1;
  n = x;
  for k = 2:n
    r = r * k;
  end
  pc_check_finite(r);
end

function r = pc_power(base, exponent)
  if exponent == 0
    % Includes 0^0 = 1 per spec.
    r = 1;
    return;
  end
  if base == 0
    if exponent < 0
      pc_fail('domain');
    end
    r = 0;
    return;
  end
  if base < 0
    if exponent ~= floor(exponent)
      pc_fail('domain');
    end
    mag = (-base) ^ exponent;
    pc_check_finite(mag);
    if mod(abs(exponent), 2) == 1
      r = -mag;
    else
      r = mag;
    end
    return;
  end
  r = base ^ exponent;
  pc_check_finite(r);
end

function r = pc_is_function(name)
  switch name
    case {'sqrt', 'cbrt', 'abs', 'ln', 'log', 'log2', 'exp', ...
          'sin', 'cos', 'tan', 'asin', 'acos', 'atan', ...
          'sinh', 'cosh', 'tanh', 'asinh', 'acosh', 'atanh', ...
          'floor', 'ceil', 'round'}
      r = true;
    otherwise
      r = false;
  end
end

function val = pc_call_function(name, x, deg)
  switch name
    case 'sqrt'
      if x < 0
        pc_fail('domain');
      end
      val = sqrt(x);
    case 'cbrt'
      val = nthroot(x, 3);
    case 'abs'
      val = abs(x);
    case 'ln'
      if x <= 0
        pc_fail('domain');
      end
      val = log(x);
    case 'log'
      if x <= 0
        pc_fail('domain');
      end
      val = log10(x);
    case 'log2'
      if x <= 0
        pc_fail('domain');
      end
      val = log2(x);
    case 'exp'
      val = exp(x);
    case 'sin'
      if deg
        x = x * pi / 180;
      end
      val = sin(x);
    case 'cos'
      if deg
        x = x * pi / 180;
      end
      val = cos(x);
    case 'tan'
      if deg
        x = x * pi / 180;
      end
      val = tan(x);
    case 'asin'
      if x < -1 || x > 1
        pc_fail('domain');
      end
      val = asin(x);
      if deg
        val = val * 180 / pi;
      end
    case 'acos'
      if x < -1 || x > 1
        pc_fail('domain');
      end
      val = acos(x);
      if deg
        val = val * 180 / pi;
      end
    case 'atan'
      val = atan(x);
      if deg
        val = val * 180 / pi;
      end
    case 'sinh'
      val = sinh(x);
    case 'cosh'
      val = cosh(x);
    case 'tanh'
      val = tanh(x);
    case 'asinh'
      val = asinh(x);
    case 'acosh'
      if x < 1
        pc_fail('domain');
      end
      val = acosh(x);
    case 'atanh'
      if x <= -1 || x >= 1
        pc_fail('domain');
      end
      val = atanh(x);
    case 'floor'
      val = floor(x);
    case 'ceil'
      val = ceil(x);
    case 'round'
      % Octave round rounds halves away from zero: round(2.5)=3, round(-2.5)=-3.
      val = round(x);
    otherwise
      pc_fail('syntax');
  end
  pc_check_finite(val);
end

% ---------------------------------------------------------------------------
% Recursive-descent parser / evaluator
% ---------------------------------------------------------------------------

function [val, pos] = pc_parse_primary(kinds, texts, pos, ctx)
  kind = kinds{pos};
  text = texts{pos};
  if strcmp(kind, 'NUMBER')
    val = pc_parse_number(text);
    pos = pos + 1;
    return;
  end
  if strcmp(kind, 'LPAREN')
    pos = pos + 1;
    [val, pos] = pc_parse_add(kinds, texts, pos, ctx);
    if ~strcmp(kinds{pos}, 'RPAREN')
      pc_fail('syntax');
    end
    pos = pos + 1;
    return;
  end
  if strcmp(kind, 'IDENT')
    name = text;
    if strcmp(name, 'ans')
      val = ctx.ans;
      pos = pos + 1;
      return;
    elseif strcmp(name, 'pi')
      val = pi;
      pos = pos + 1;
      return;
    elseif strcmp(name, 'e')
      val = exp(1);
      pos = pos + 1;
      return;
    elseif strcmp(name, 'tau')
      val = 2 * pi;
      pos = pos + 1;
      return;
    elseif strcmp(name, 'phi')
      val = (1 + sqrt(5)) / 2;
      pos = pos + 1;
      return;
    elseif pc_is_function(name)
      pos = pos + 1;
      if ~strcmp(kinds{pos}, 'LPAREN')
        pc_fail('syntax');
      end
      pos = pos + 1;
      [arg, pos] = pc_parse_add(kinds, texts, pos, ctx);
      if ~strcmp(kinds{pos}, 'RPAREN')
        pc_fail('syntax');
      end
      pos = pos + 1;
      val = pc_call_function(name, arg, ctx.deg);
      return;
    else
      pc_fail('syntax');
    end
  end
  pc_fail('syntax');
end

function [val, pos] = pc_parse_postfix(kinds, texts, pos, ctx)
  [val, pos] = pc_parse_primary(kinds, texts, pos, ctx);
  while true
    kind = kinds{pos};
    if strcmp(kind, 'BANG')
      pos = pos + 1;
      val = pc_factorial(val);
    elseif strcmp(kind, 'PERCENT')
      pos = pos + 1;
      val = val / 100;
      pc_check_finite(val);
    else
      break;
    end
  end
end

function [val, pos] = pc_parse_power(kinds, texts, pos, ctx)
  [base, pos] = pc_parse_postfix(kinds, texts, pos, ctx);
  if strcmp(kinds{pos}, 'OP') && strcmp(texts{pos}, '^')
    pos = pos + 1;
    [exponent, pos] = pc_parse_unary(kinds, texts, pos, ctx);
    val = pc_power(base, exponent);
  else
    val = base;
  end
end

function [val, pos] = pc_parse_unary(kinds, texts, pos, ctx)
  kind = kinds{pos};
  if strcmp(kind, 'OP') && (strcmp(texts{pos}, '+') || strcmp(texts{pos}, '-'))
    op = texts{pos};
    pos = pos + 1;
    [val, pos] = pc_parse_unary(kinds, texts, pos, ctx);
    if strcmp(op, '-')
      val = -val;
    end
    return;
  end
  [val, pos] = pc_parse_power(kinds, texts, pos, ctx);
end

function [val, pos] = pc_parse_mul(kinds, texts, pos, ctx)
  [val, pos] = pc_parse_unary(kinds, texts, pos, ctx);
  while true
    kind = kinds{pos};
    text = texts{pos};
    if strcmp(kind, 'OP') && (strcmp(text, '*') || strcmp(text, '/'))
      op = text;
      pos = pos + 1;
      [rhs, pos] = pc_parse_unary(kinds, texts, pos, ctx);
      if strcmp(op, '*')
        val = val * rhs;
      else
        if rhs == 0
          pc_fail('division by zero');
        end
        val = val / rhs;
      end
      pc_check_finite(val);
    elseif strcmp(kind, 'IDENT') && strcmp(text, 'mod')
      pos = pos + 1;
      [rhs, pos] = pc_parse_unary(kinds, texts, pos, ctx);
      if rhs == 0
        pc_fail('division by zero');
      end
      % fmod semantics: remainder has the sign of the dividend.
      val = rem(val, rhs);
      pc_check_finite(val);
    elseif strcmp(kind, 'LPAREN') || (strcmp(kind, 'IDENT') && ~strcmp(text, 'mod'))
      % Implicit multiplication behaves like '*'.
      [rhs, pos] = pc_parse_unary(kinds, texts, pos, ctx);
      val = val * rhs;
      pc_check_finite(val);
    else
      break;
    end
  end
end

function [val, pos] = pc_parse_add(kinds, texts, pos, ctx)
  [val, pos] = pc_parse_mul(kinds, texts, pos, ctx);
  while strcmp(kinds{pos}, 'OP') && (strcmp(texts{pos}, '+') || strcmp(texts{pos}, '-'))
    op = texts{pos};
    pos = pos + 1;
    [rhs, pos] = pc_parse_mul(kinds, texts, pos, ctx);
    if strcmp(op, '+')
      val = val + rhs;
    else
      val = val - rhs;
    end
    pc_check_finite(val);
  end
end

function [ok, val, kind] = pc_eval(expr, deg, ansv)
  ok = false;
  val = 0;
  kind = 'syntax';
  try
    [kinds, texts] = pc_tokenize(expr);
    ctx = struct('ans', ansv, 'deg', deg);
    pos = 1;
    [val, pos] = pc_parse_add(kinds, texts, pos, ctx);
    if ~strcmp(kinds{pos}, 'EOF')
      pc_fail('syntax');
    end
    if isnan(val) || isinf(val)
      pc_fail('overflow');
    end
    ok = true;
  catch err
    id = err.identifier;
    if strcmp(id, 'poly:division')
      kind = 'division by zero';
    elseif strcmp(id, 'poly:domain')
      kind = 'domain';
    elseif strcmp(id, 'poly:overflow')
      kind = 'overflow';
    else
      kind = 'syntax';
    end
  end
end

function [ok, val, kind] = pc_parse_ans(text)
  ok = false;
  val = 0;
  kind = 'syntax';
  t = strtrim(text);
  if isempty(t)
    return;
  end
  v = str2double(t);
  if isnan(v)
    kind = 'syntax';
    return;
  end
  if isinf(v)
    kind = 'overflow';
    return;
  end
  ok = true;
  val = v;
end

function s = pc_format(x)
  if x == 0
    % Also normalizes negative zero to "0".
    s = '0';
  else
    s = sprintf('%.17g', x);
  end
end

% ---------------------------------------------------------------------------
% Main entry: CLI flags / single-shot expression or stdin batch mode
% ---------------------------------------------------------------------------

args = argv();
deg = false;
ansv = 0;
has_expr = false;
expr = '';
argerr = '';
i = 1;
while i <= numel(args)
  a = args{i};
  if strcmp(a, '--deg')
    deg = true;
  elseif strcmp(a, '--rad')
    deg = false;
  elseif strcmp(a, '--ans')
    if i >= numel(args)
      argerr = 'syntax';
      break;
    end
    i = i + 1;
    [ok, v, k] = pc_parse_ans(args{i});
    if ~ok
      argerr = k;
      break;
    end
    ansv = v;
  elseif strcmp(a, '--help')
    fprintf(1, 'Usage: calc.m [--deg|--rad] [--ans N] [expr]\n');
    exit(0);
  else
    if has_expr
      argerr = 'syntax';
      break;
    end
    has_expr = true;
    expr = a;
  end
  i = i + 1;
end

if ~isempty(argerr)
  fprintf(2, 'Error: %s\n', argerr);
  exit(1);
end

if has_expr
  [ok, val, kind] = pc_eval(expr, deg, ansv);
  if ~ok
    fprintf(2, 'Error: %s\n', kind);
    exit(1);
  end
  fprintf(1, '%s\n', pc_format(val));
  exit(0);
end

% Stdin mode: one expression per line; blank line or EOF ends the batch.
while true
  line = fgetl(0);
  if ~ischar(line)
    break;
  end
  t = strtrim(line);
  if isempty(t)
    break;
  end
  if t(1) == '#'
    if strcmp(t, '#deg')
      deg = true;
    elseif strcmp(t, '#rad')
      deg = false;
    elseif numel(t) >= 4 && strcmp(t(1:4), '#ans')
      rest = strtrim(t(5:end));
      [ok, v, k] = pc_parse_ans(rest);
      if ok
        ansv = v;
      end
    end
    continue;
  end
  [ok, val, kind] = pc_eval(t, deg, ansv);
  if ok
    ansv = val;
    fprintf(1, '%s\n', pc_format(val));
  else
    fprintf(1, 'Error: %s\n', kind);
  end
end
exit(0);
