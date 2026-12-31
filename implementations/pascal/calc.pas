program calc;

{ Polycalc engineering calculator — Free Pascal implementation.
  Standard RTL (SysUtils, Math) only; no third-party units. }

{$mode objfpc}{$H+}

uses
  SysUtils, Math;

const
  CONST_PI  = 3.14159265358979323846;
  CONST_E   = 2.71828182845904523536;
  CONST_TAU = 6.28318530717958647692;
  CONST_PHI = 1.61803398874989484820;
  DEG_TO_RAD = CONST_PI / 180.0;
  RAD_TO_DEG = 180.0 / CONST_PI;

type
  ECalcError = class(Exception)
  private
    FKind: string;
  public
    constructor Create(const AKind: string);
    property Kind: string read FKind;
  end;

  TTokenKind = (
    tkNumber, tkIdent, tkMod,
    tkPlus, tkMinus, tkStar, tkSlash, tkCaret,
    tkLParen, tkRParen, tkBang, tkPercent,
    tkEOF
  );

  TToken = record
    Kind: TTokenKind;
    Text: string;
    Value: Double;
  end;

  TTokenList = array of TToken;

  TStringArray = array of string;

  TParser = class
  private
    FTokens: TTokenList;
    FPos: Integer;
    FAns: Double;
    FDeg: Boolean;
    function Peek: TToken;
    function Advance: TToken;
    function ParseAdd: Double;
    function ParseMul: Double;
    function ParseUnary: Double;
    function ParsePower: Double;
    function ParsePostfix: Double;
    function ParsePrimary: Double;
    function CallFunction(const Name: string; X: Double): Double;
  public
    constructor Create(const ATokens: TTokenList; AAns: Double; ADeg: Boolean);
    function Parse: Double;
  end;

var
  CalcFormat: TFormatSettings;

{ --------------------------------------------------------------------------
  Error handling and numeric helpers
  -------------------------------------------------------------------------- }

constructor ECalcError.Create(const AKind: string);
begin
  inherited Create('Error: ' + AKind);
  FKind := AKind;
end;

procedure Fail(const Kind: string);
begin
  raise ECalcError.Create(Kind);
end;

function EnsureFinite(X: Double): Double;
begin
  if IsNaN(X) or IsInfinite(X) then
    Fail('overflow');
  Result := X;
end;

function IsOddInteger(X: Double): Boolean;
var
  N: Int64;
begin
  { Every representable Double with magnitude >= 2^53 is an even integer. }
  if Abs(X) >= 9007199254740992.0 then
  begin
    Result := False;
    Exit;
  end;
  N := Trunc(X);
  Result := (N mod 2) <> 0;
end;

function PowerChecked(Base, Exponent: Double): Double;
begin
  if (Base = 0.0) and (Exponent < 0.0) then
    Fail('domain');
  if (Base = 0.0) and (Exponent = 0.0) then
  begin
    Result := 1.0; { 0^0 = 1 by specification }
    Exit;
  end;
  if (Base < 0.0) and (Frac(Exponent) <> 0.0) then
    Fail('domain');
  if Base < 0.0 then
  begin
    { Negative base with an integer exponent: evaluate the magnitude and
      restore the sign according to the exponent's parity. }
    Result := EnsureFinite(Power(-Base, Exponent));
    if IsOddInteger(Exponent) then
      Result := -Result;
  end
  else
    Result := EnsureFinite(Power(Base, Exponent));
end;

function ModChecked(A, B: Double): Double;
begin
  if B = 0.0 then
    Fail('division by zero');
  Result := EnsureFinite(FMod(A, B));
end;

function FactorialChecked(X: Double): Double;
var
  I, N: Integer;
  R: Double;
begin
  if IsNaN(X) or IsInfinite(X) then
    Fail('overflow');
  if (X < 0.0) or (Frac(X) <> 0.0) then
    Fail('domain');
  if X > 170.0 then
    Fail('overflow');
  N := Trunc(X);
  R := 1.0;
  for I := 2 to N do
    R := R * I;
  Result := EnsureFinite(R);
end;

function RoundHalfAway(X: Double): Double;
begin
  { FPC's Round uses banker's rounding; the specification requires halves
    to round away from zero. }
  if X >= 0.0 then
    Result := Floor(X + 0.5)
  else
    Result := -Floor(-X + 0.5);
end;

function Cbrt(X: Double): Double;
begin
  if X = 0.0 then
    Result := 0.0
  else if X < 0.0 then
    Result := -Exp(Ln(-X) / 3.0)
  else
    Result := Exp(Ln(X) / 3.0);
end;

function Asinh(X: Double): Double;
begin
  if X = 0.0 then
    Result := 0.0
  else if Abs(X) > 1.0e8 then
  begin
    if X > 0.0 then
      Result := Ln(X) + Ln(2.0)
    else
      Result := -(Ln(-X) + Ln(2.0));
  end
  else if X > 0.0 then
    Result := Ln(X + Sqrt(X * X + 1.0))
  else
    Result := -Ln(-X + Sqrt(X * X + 1.0));
end;

function Acosh(X: Double): Double;
begin
  if X < 1.0 then
    Fail('domain');
  if X = 1.0 then
    Result := 0.0
  else if X > 1.0e8 then
    Result := Ln(X) + Ln(2.0)
  else
    Result := Ln(X + Sqrt(X * X - 1.0));
end;

function Atanh(X: Double): Double;
begin
  if (X <= -1.0) or (X >= 1.0) then
    Fail('domain');
  if X = 0.0 then
    Result := 0.0
  else
    Result := 0.5 * Ln((1.0 + X) / (1.0 - X));
end;

{ --------------------------------------------------------------------------
  Tokenizer
  -------------------------------------------------------------------------- }

function IsDigit(C: Char): Boolean; inline;
begin
  Result := (C >= '0') and (C <= '9');
end;

function IsIdentStart(C: Char): Boolean; inline;
begin
  Result := ((C >= 'A') and (C <= 'Z')) or
            ((C >= 'a') and (C <= 'z')) or
            (C = '_');
end;

function IsIdentChar(C: Char): Boolean; inline;
begin
  Result := IsIdentStart(C) or IsDigit(C);
end;

function Tokenize(const Src: string): TTokenList;
var
  Tokens: TTokenList;
  Count, I, N, Start, J, DotPos: Integer;
  Ch: Char;
  Text, Normalized: string;
  Value: Double;

  procedure Push(Kind: TTokenKind; const TokenText: string; TokenValue: Double);
  begin
    if Count >= Length(Tokens) then
      SetLength(Tokens, Count * 2 + 16);
    Tokens[Count].Kind := Kind;
    Tokens[Count].Text := TokenText;
    Tokens[Count].Value := TokenValue;
    Inc(Count);
  end;

begin
  Tokens := nil;
  Count := 0;
  I := 1;
  N := Length(Src);

  while I <= N do
  begin
    Ch := Src[I];

    if Ch in [' ', #9, #10, #13, #12, #11] then
    begin
      Inc(I);
      Continue;
    end;

    { Number: digits with optional fraction and optional exponent.
      'e'/'E' starts an exponent only when followed by an optional sign and
      at least one digit; otherwise the number ends before it and the 'e'
      becomes the constant e via implicit multiplication (2e = 2*e). }
    if IsDigit(Ch) or ((Ch = '.') and (I < N) and IsDigit(Src[I + 1])) then
    begin
      Start := I;
      while (I <= N) and IsDigit(Src[I]) do
        Inc(I);
      if (I <= N) and (Src[I] = '.') then
      begin
        Inc(I);
        while (I <= N) and IsDigit(Src[I]) do
          Inc(I);
      end;
      if (I <= N) and (Src[I] in ['e', 'E']) then
      begin
        J := I + 1;
        if (J <= N) and (Src[J] in ['+', '-']) then
          Inc(J);
        if (J <= N) and IsDigit(Src[J]) then
        begin
          I := J + 1;
          while (I <= N) and IsDigit(Src[I]) do
            Inc(I);
        end;
      end;

      Text := Copy(Src, Start, I - Start);

      { Normalize forms such as ".5", "3." and "3.e2" for StrToFloat. }
      Normalized := Text;
      if Normalized[1] = '.' then
        Normalized := '0' + Normalized;
      DotPos := Pos('.', Normalized);
      if (DotPos > 0) and
         ((DotPos = Length(Normalized)) or
          (Normalized[DotPos + 1] in ['e', 'E'])) then
        Insert('0', Normalized, DotPos + 1);

      if not TryStrToFloat(Normalized, Value, CalcFormat) then
        Fail('overflow');
      Push(tkNumber, Text, EnsureFinite(Value));
      Continue;
    end;

    if IsIdentStart(Ch) then
    begin
      Start := I;
      while (I <= N) and IsIdentChar(Src[I]) do
        Inc(I);
      Text := Copy(Src, Start, I - Start);
      if Text = 'mod' then
        Push(tkMod, Text, 0.0)
      else
        Push(tkIdent, Text, 0.0);
      Continue;
    end;

    case Ch of
      '+': Push(tkPlus, '+', 0.0);
      '-': Push(tkMinus, '-', 0.0);
      '*': Push(tkStar, '*', 0.0);
      '/': Push(tkSlash, '/', 0.0);
      '^': Push(tkCaret, '^', 0.0);
      '(': Push(tkLParen, '(', 0.0);
      ')': Push(tkRParen, ')', 0.0);
      '!': Push(tkBang, '!', 0.0);
      '%': Push(tkPercent, '%', 0.0);
    else
      Fail('syntax');
    end;
    Inc(I);
  end;

  Push(tkEOF, '', 0.0);
  Result := Tokens;
end;

{ --------------------------------------------------------------------------
  Recursive-descent parser / evaluator
  -------------------------------------------------------------------------- }

function IsFunctionName(const Name: string): Boolean;
const
  FUNCTIONS: array[0..21] of string = (
    'sqrt', 'cbrt', 'abs', 'ln', 'log', 'log2', 'exp',
    'sin', 'cos', 'tan', 'asin', 'acos', 'atan',
    'sinh', 'cosh', 'tanh', 'asinh', 'acosh', 'atanh',
    'floor', 'ceil', 'round'
  );
var
  I: Integer;
begin
  for I := Low(FUNCTIONS) to High(FUNCTIONS) do
    if FUNCTIONS[I] = Name then
    begin
      Result := True;
      Exit;
    end;
  Result := False;
end;

constructor TParser.Create(const ATokens: TTokenList; AAns: Double;
  ADeg: Boolean);
begin
  inherited Create;
  FTokens := ATokens;
  FPos := 0;
  FAns := AAns;
  FDeg := ADeg;
end;

function TParser.Peek: TToken;
begin
  Result := FTokens[FPos];
end;

function TParser.Advance: TToken;
begin
  Result := FTokens[FPos];
  Inc(FPos);
end;

function TParser.Parse: Double;
begin
  if Peek.Kind = tkEOF then
    Fail('syntax');
  Result := ParseAdd;
  if Peek.Kind <> tkEOF then
    Fail('syntax');
  Result := EnsureFinite(Result);
end;

function TParser.ParseAdd: Double;
var
  Tok: TToken;
  Rhs: Double;
begin
  Result := ParseMul;
  while Peek.Kind in [tkPlus, tkMinus] do
  begin
    Tok := Advance;
    Rhs := ParseMul;
    if Tok.Kind = tkPlus then
      Result := EnsureFinite(Result + Rhs)
    else
      Result := EnsureFinite(Result - Rhs);
  end;
end;

function TParser.ParseMul: Double;
var
  Tok: TToken;
  Rhs: Double;
begin
  Result := ParseUnary;
  while True do
  begin
    Tok := Peek;
    case Tok.Kind of
      tkStar:
        begin
          Advance;
          Rhs := ParseUnary;
          Result := EnsureFinite(Result * Rhs);
        end;
      tkSlash:
        begin
          Advance;
          Rhs := ParseUnary;
          if Rhs = 0.0 then
            Fail('division by zero');
          Result := EnsureFinite(Result / Rhs);
        end;
      tkMod:
        begin
          Advance;
          Rhs := ParseUnary;
          Result := ModChecked(Result, Rhs);
        end;
      tkLParen, tkIdent:
        begin
          { Implicit multiplication: 2pi, 2(3+4), (1+2)(3+4), 2sin(pi/2). }
          Rhs := ParseUnary;
          Result := EnsureFinite(Result * Rhs);
        end;
    else
      Break;
    end;
  end;
end;

function TParser.ParseUnary: Double;
var
  Tok: TToken;
begin
  Result := 0.0;
  Tok := Peek;
  if Tok.Kind = tkPlus then
  begin
    Advance;
    { Parentheses are required: inside its own body a bare function name
      denotes the result variable in Pascal. }
    Result := ParseUnary();
  end
  else if Tok.Kind = tkMinus then
  begin
    Advance;
    Result := EnsureFinite(-ParseUnary());
  end
  else
    Result := ParsePower;
end;

function TParser.ParsePower: Double;
var
  Base: Double;
begin
  Base := ParsePostfix;
  if Peek.Kind = tkCaret then
  begin
    Advance;
    { The exponent may start with unary signs and is right-associative. }
    Result := PowerChecked(Base, ParseUnary);
  end
  else
    Result := Base;
end;

function TParser.ParsePostfix: Double;
var
  Tok: TToken;
begin
  Result := ParsePrimary;
  while True do
  begin
    Tok := Peek;
    if Tok.Kind = tkBang then
    begin
      Advance;
      Result := FactorialChecked(Result);
    end
    else if Tok.Kind = tkPercent then
    begin
      Advance;
      Result := EnsureFinite(Result / 100.0);
    end
    else
      Break;
  end;
end;

function TParser.ParsePrimary: Double;
var
  Tok: TToken;
  Name: string;
  Arg: Double;
begin
  Result := 0.0;
  Tok := Peek;
  case Tok.Kind of
    tkNumber:
      begin
        Advance;
        Result := Tok.Value;
      end;
    tkLParen:
      begin
        Advance;
        Result := ParseAdd;
        if Peek.Kind <> tkRParen then
          Fail('syntax');
        Advance;
      end;
    tkIdent:
      begin
        Advance;
        Name := Tok.Text;
        if Name = 'ans' then
          Result := EnsureFinite(FAns)
        else if Name = 'pi' then
          Result := CONST_PI
        else if Name = 'e' then
          Result := CONST_E
        else if Name = 'tau' then
          Result := CONST_TAU
        else if Name = 'phi' then
          Result := CONST_PHI
        else if IsFunctionName(Name) then
        begin
          if Peek.Kind <> tkLParen then
            Fail('syntax');
          Advance;
          Arg := ParseAdd;
          if Peek.Kind <> tkRParen then
            Fail('syntax');
          Advance;
          Result := CallFunction(Name, Arg);
        end
        else
          Fail('syntax');
      end;
  else
    Fail('syntax');
  end;
end;

function TParser.CallFunction(const Name: string; X: Double): Double;
var
  Rad: Double;
begin
  Result := 0.0;
  if Name = 'sqrt' then
  begin
    if X < 0.0 then
      Fail('domain');
    Result := EnsureFinite(Sqrt(X));
  end
  else if Name = 'cbrt' then
    Result := EnsureFinite(Cbrt(X))
  else if Name = 'abs' then
    Result := EnsureFinite(Abs(X))
  else if Name = 'ln' then
  begin
    if X <= 0.0 then
      Fail('domain');
    Result := EnsureFinite(Ln(X));
  end
  else if Name = 'log' then
  begin
    if X <= 0.0 then
      Fail('domain');
    Result := EnsureFinite(Log10(X));
  end
  else if Name = 'log2' then
  begin
    if X <= 0.0 then
      Fail('domain');
    Result := EnsureFinite(Log2(X));
  end
  else if Name = 'exp' then
    Result := EnsureFinite(Exp(X))
  else if Name = 'sin' then
  begin
    Rad := X;
    if FDeg then
      Rad := Rad * DEG_TO_RAD;
    Result := EnsureFinite(Sin(Rad));
  end
  else if Name = 'cos' then
  begin
    Rad := X;
    if FDeg then
      Rad := Rad * DEG_TO_RAD;
    Result := EnsureFinite(Cos(Rad));
  end
  else if Name = 'tan' then
  begin
    Rad := X;
    if FDeg then
      Rad := Rad * DEG_TO_RAD;
    Result := EnsureFinite(Tan(Rad));
  end
  else if Name = 'asin' then
  begin
    if (X < -1.0) or (X > 1.0) then
      Fail('domain');
    Result := ArcSin(X);
    if FDeg then
      Result := Result * RAD_TO_DEG;
    Result := EnsureFinite(Result);
  end
  else if Name = 'acos' then
  begin
    if (X < -1.0) or (X > 1.0) then
      Fail('domain');
    Result := ArcCos(X);
    if FDeg then
      Result := Result * RAD_TO_DEG;
    Result := EnsureFinite(Result);
  end
  else if Name = 'atan' then
  begin
    Result := ArcTan(X);
    if FDeg then
      Result := Result * RAD_TO_DEG;
    Result := EnsureFinite(Result);
  end
  else if Name = 'sinh' then
    Result := EnsureFinite(Sinh(X))
  else if Name = 'cosh' then
    Result := EnsureFinite(Cosh(X))
  else if Name = 'tanh' then
    Result := EnsureFinite(Tanh(X))
  else if Name = 'asinh' then
    Result := EnsureFinite(Asinh(X))
  else if Name = 'acosh' then
    Result := EnsureFinite(Acosh(X))
  else if Name = 'atanh' then
    Result := EnsureFinite(Atanh(X))
  else if Name = 'floor' then
    Result := EnsureFinite(Floor(X))
  else if Name = 'ceil' then
    Result := EnsureFinite(Ceil(X))
  else if Name = 'round' then
    Result := EnsureFinite(RoundHalfAway(X))
  else
    Fail('syntax');
end;

function Evaluate(const Expr: string; Ans: Double; Deg: Boolean): Double;
var
  Tokens: TTokenList;
  Parser: TParser;
begin
  Tokens := Tokenize(Expr);
  Parser := TParser.Create(Tokens, Ans, Deg);
  try
    try
      Result := Parser.Parse;
    except
      { FPC's floating-point unit raises EOverflow instead of returning
        infinity; translate runtime FP exceptions into Polycalc errors. }
      on EOverflow do
        Fail('overflow');
      on EZeroDivide do
        Fail('division by zero');
      on EInvalidOp do
        Fail('domain');
    end;
  finally
    Parser.Free;
  end;
  Result := EnsureFinite(Result);
  if Result = 0.0 then
    Result := 0.0; { normalize negative zero }
end;

{ --------------------------------------------------------------------------
  Formatting and CLI
  -------------------------------------------------------------------------- }

procedure InitFormatSettings;
begin
  CalcFormat := DefaultFormatSettings;
  CalcFormat.DecimalSeparator := '.';
  CalcFormat.ThousandSeparator := #0;
end;

function FormatNumber(Value: Double): string;
var
  V: Double;
begin
  V := Value;
  if V = 0.0 then
    V := 0.0;
  Result := FloatToStrF(V, ffGeneral, 17, 0, CalcFormat);
end;

function ParseAnsValue(const S: string; out Value: Double): Boolean;
var
  Text: string;
begin
  Result := False;
  Text := Trim(S);
  if Text = '' then
    Exit;
  if not TryStrToFloat(Text, Value, CalcFormat) then
    Exit;
  if IsNaN(Value) or IsInfinite(Value) then
    Exit;
  Result := True;
end;

function SplitWhitespace(const S: string): TStringArray;
var
  Parts: TStringArray;
  Count, I, N, Start: Integer;

  procedure PushPart(const Part: string);
  begin
    if Count >= Length(Parts) then
      SetLength(Parts, Count * 2 + 4);
    Parts[Count] := Part;
    Inc(Count);
  end;

begin
  Parts := nil;
  Count := 0;
  I := 1;
  N := Length(S);
  while I <= N do
  begin
    while (I <= N) and (S[I] <= ' ') do
      Inc(I);
    if I > N then
      Break;
    Start := I;
    while (I <= N) and (S[I] > ' ') do
      Inc(I);
    PushPart(Copy(S, Start, I - Start));
  end;
  SetLength(Parts, Count);
  Result := Parts;
end;

procedure RunStdin(Deg: Boolean; Ans: Double);
var
  Line, Trimmed, Directive: string;
  Parts: TStringArray;
  Value, ResultValue: Double;
begin
  while not EOF(Input) do
  begin
    ReadLn(Input, Line);
    Trimmed := Trim(Line);
    if Trimmed = '' then
      Break;

    if Trimmed[1] = '#' then
    begin
      Parts := SplitWhitespace(Trimmed);
      if Length(Parts) = 0 then
        Continue;
      Directive := LowerCase(Parts[0]);
      if Directive = '#deg' then
        Deg := True
      else if Directive = '#rad' then
        Deg := False
      else if (Directive = '#ans') and (Length(Parts) >= 2) then
      begin
        if ParseAnsValue(Parts[1], Value) then
          Ans := Value;
      end;
      Continue;
    end;

    try
      ResultValue := Evaluate(Trimmed, Ans, Deg);
      Ans := ResultValue;
      WriteLn(FormatNumber(ResultValue));
    except
      on E: ECalcError do
        WriteLn('Error: ', E.Kind);
    end;
    Flush(Output);
  end;
end;

procedure Run;
var
  I, ArgCount, PosCount: Integer;
  Arg, Expr: string;
  Deg: Boolean;
  Ans, Value: Double;
  PosArgs: TStringArray;
begin
  Deg := False;
  Ans := 0.0;
  PosArgs := nil;
  PosCount := 0;

  I := 1;
  ArgCount := ParamCount;
  while I <= ArgCount do
  begin
    Arg := ParamStr(I);
    if Arg = '--deg' then
      Deg := True
    else if Arg = '--rad' then
      Deg := False
    else if Arg = '--ans' then
    begin
      Inc(I);
      if I > ArgCount then
        Fail('syntax');
      if not ParseAnsValue(ParamStr(I), Ans) then
        Fail('syntax');
    end
    else if (Arg = '--help') or (Arg = '-h') then
    begin
      WriteLn('Usage: calc [--deg|--rad] [--ans N] <expr>');
      Flush(Output);
      Exit;
    end
    else
    begin
      if PosCount >= Length(PosArgs) then
        SetLength(PosArgs, PosCount * 2 + 4);
      PosArgs[PosCount] := Arg;
      Inc(PosCount);
    end;
    Inc(I);
  end;

  if PosCount = 0 then
  begin
    RunStdin(Deg, Ans);
    Exit;
  end;

  Expr := PosArgs[0];
  for I := 1 to PosCount - 1 do
    Expr := Expr + ' ' + PosArgs[I];

  Value := Evaluate(Expr, Ans, Deg);
  WriteLn(FormatNumber(Value));
  Flush(Output);
end;

begin
  InitFormatSettings;
  try
    Run;
  except
    on E: ECalcError do
    begin
      WriteLn(ErrOutput, 'Error: ', E.Kind);
      Flush(ErrOutput);
      Halt(1);
    end;
  end;
end.
