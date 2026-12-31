MODULE calc;

IMPORT Out, In, Math, extArgs, extErr, extTrap;

CONST
  MaxLine = 8192;
  MaxTokens = 2048;
  MaxNodes = 4096;

  (* Token kinds *)
  tkEnd = 0; tkNumber = 1; tkIdent = 2; tkPlus = 3; tkMinus = 4;
  tkStar = 5; tkSlash = 6; tkCaret = 7; tkLParen = 8; tkRParen = 9;
  tkBang = 10; tkPercent = 11; tkMod = 12;

  (* Operator codes *)
  opAdd = 1; opSub = 2; opMul = 3; opDiv = 4; opMod = 5; opPow = 6;
  opNeg = 7; opPos = 8; opFact = 9; opPercent = 10;

  (* Node kinds *)
  nkNum = 0; nkConst = 1; nkBin = 2; nkUnary = 3; nkPostfix = 4; nkFunc = 5;

  (* Function ids *)
  fSqrt = 1; fCbrt = 2; fAbs = 3; fLn = 4; fLog = 5; fLog2 = 6;
  fExp = 7; fSin = 8; fCos = 9; fTan = 10; fAsin = 11; fAcos = 12;
  fAtan = 13; fSinh = 14; fCosh = 15; fTanh = 16; fAsinh = 17;
  fAcosh = 18; fAtanh = 19; fFloor = 20; fCeil = 21; fRound = 22;

  (* Error kinds *)
  errSyntax = 1; errDivZero = 2; errDomain = 3; errOverflow = 4;

  (* Precedence levels *)
  precAdd = 1; precMul = 2; precUnary = 3; precPow = 4;

  pi = 3.14159265358979323846;
  econst = 2.71828182845904523536;
  tau = 6.28318530717958647692;
  phi = 1.61803398874989484820;
  ln2 = 0.69314718055994530942;
  ln10 = 2.30258509299404568402;

TYPE
  Node = RECORD
    kind: INTEGER;
    left, right: INTEGER;
    val: REAL;
    op: INTEGER;
    func: INTEGER
  END;

VAR
  line: ARRAY MaxLine OF CHAR;
  argBuf: ARRAY MaxLine OF CHAR;

  tokens: ARRAY MaxTokens OF INTEGER;
  tokNum: ARRAY MaxTokens OF REAL;
  tokStart: ARRAY MaxTokens OF INTEGER;
  tokLen: ARRAY MaxTokens OF INTEGER;
  tokCount: INTEGER;
  tokOK: BOOLEAN;

  nodes: ARRAY MaxNodes OF Node;
  nodeCount: INTEGER;
  cur: INTEGER;
  parseOK: BOOLEAN;
  evalOK: BOOLEAN;
  errKind: INTEGER;

  degMode: BOOLEAN;
  ansVal: REAL;

(* ---------- String and character helpers ---------- *)

PROCEDURE StrLen(s: ARRAY OF CHAR): INTEGER;
VAR i, n: INTEGER;
BEGIN
  n := LEN(s); i := 0;
  WHILE (i < n) & (s[i] # 0X) DO i := i + 1 END;
  RETURN i
END StrLen;

PROCEDURE IsDigit(ch: CHAR): BOOLEAN;
BEGIN
  RETURN (ch >= "0") & (ch <= "9")
END IsDigit;

PROCEDURE IsAlpha(ch: CHAR): BOOLEAN;
BEGIN
  RETURN ((ch >= "a") & (ch <= "z")) OR ((ch >= "A") & (ch <= "Z"))
END IsAlpha;

PROCEDURE IsAlnum(ch: CHAR): BOOLEAN;
BEGIN
  RETURN IsAlpha(ch) OR IsDigit(ch)
END IsAlnum;

PROCEDURE IsSpace(ch: CHAR): BOOLEAN;
BEGIN
  RETURN (ch = " ") OR (ch = 09X) OR (ch = 0DX) OR (ch = 0AX)
END IsSpace;

PROCEDURE MatchRange(s: ARRAY OF CHAR; a, b: INTEGER; lit: ARRAY OF CHAR): BOOLEAN;
VAR i, n, m: INTEGER;
  ok: BOOLEAN;
BEGIN
  m := b - a; n := StrLen(lit);
  ok := (m = n);
  IF ok THEN
    i := 0;
    WHILE ok & (i < n) DO
      IF s[a + i] # lit[i] THEN ok := FALSE END;
      i := i + 1
    END
  END;
  RETURN ok
END MatchRange;

PROCEDURE StrCopy(dst: ARRAY OF CHAR; VAR out: ARRAY OF CHAR; VAR truncated: BOOLEAN);
VAR i, n: INTEGER;
BEGIN
  n := StrLen(dst); i := 0;
  WHILE (i < n) & (i < LEN(out) - 1) DO
    out[i] := dst[i]; i := i + 1
  END;
  out[i] := 0X;
  truncated := i < n
END StrCopy;

PROCEDURE TrimBounds(s: ARRAY OF CHAR; VAR a, b: INTEGER);
VAR n: INTEGER;
BEGIN
  n := StrLen(s);
  a := 0;
  WHILE (a < n) & IsSpace(s[a]) DO a := a + 1 END;
  b := n;
  WHILE (b > a) & IsSpace(s[b - 1]) DO b := b - 1 END
END TrimBounds;

(* ---------- Number parsing ---------- *)

PROCEDURE ScalePow10(x: REAL; exp: INTEGER): REAL;
VAR r: REAL; k: INTEGER;
BEGIN
  r := x; k := exp;
  WHILE k > 300 DO
    r := r * 1.0E300;
    k := k - 300
  END;
  WHILE k < -300 DO
    r := r * 1.0E-300;
    k := k + 300
  END;
  IF k # 0 THEN r := r * Math.power(10.0, FLT(k)) END;
  RETURN r
END ScalePow10;

PROCEDURE ParseRealInString(s: ARRAY OF CHAR; start, stop: INTEGER;
                            VAR val: REAL; VAR ok: BOOLEAN);
VAR
  i, sig, fracDigits, dropped, expPart, expSign, totalExp: INTEGER;
  neg, sawDigit, sawExpDigit, expOK, valid: BOOLEAN;
  m, d: REAL;
BEGIN
  ok := FALSE; val := 0.0;
  i := start; neg := FALSE;
  WHILE (i < stop) & IsSpace(s[i]) DO i := i + 1 END;
  IF i < stop THEN
    IF s[i] = "-" THEN neg := TRUE; i := i + 1
    ELSIF s[i] = "+" THEN i := i + 1
    END
  END;
  m := 0.0; sig := 0; fracDigits := 0; dropped := 0; sawDigit := FALSE;

  (* Integer part *)
  WHILE (i < stop) & IsDigit(s[i]) DO
    sawDigit := TRUE;
    IF sig < 18 THEN
      m := m * 10.0 + FLT(ORD(s[i]) - ORD("0"));
      IF ~((sig = 0) & (s[i] = "0")) THEN sig := sig + 1 END
    ELSE
      dropped := dropped + 1
    END;
    i := i + 1
  END;

  (* Fractional part *)
  IF (i < stop) & (s[i] = ".") THEN
    i := i + 1;
    WHILE (i < stop) & IsDigit(s[i]) DO
      sawDigit := TRUE;
      IF sig < 18 THEN
        fracDigits := fracDigits + 1;
        m := m * 10.0 + FLT(ORD(s[i]) - ORD("0"));
        IF ~((sig = 0) & (s[i] = "0")) THEN sig := sig + 1 END
      END;
      i := i + 1
    END
  END;

  IF sawDigit THEN
    expPart := 0; expSign := 1; expOK := TRUE;
    IF (i < stop) & ((s[i] = "e") OR (s[i] = "E")) THEN
      i := i + 1;
      IF (i < stop) & ((s[i] = "+") OR (s[i] = "-")) THEN
        IF s[i] = "-" THEN expSign := -1 END;
        i := i + 1
      END;
      sawExpDigit := FALSE;
      WHILE (i < stop) & IsDigit(s[i]) DO
        sawExpDigit := TRUE;
        IF expPart < 100000 THEN
          expPart := expPart * 10 + (ORD(s[i]) - ORD("0"));
          IF expPart > 100000 THEN expPart := 100000 END
        END;
        i := i + 1
      END;
      IF ~sawExpDigit THEN expOK := FALSE END
    END;

    valid := expOK;
    IF valid THEN
      WHILE (i < stop) & IsSpace(s[i]) DO i := i + 1 END;
      IF i # stop THEN valid := FALSE END
    END;
    IF valid THEN
      totalExp := expPart * expSign - fracDigits + dropped;
      d := ScalePow10(m, totalExp);
      IF neg THEN d := -d END;
      val := d;
      ok := TRUE
    END
  END
END ParseRealInString;

(* ---------- Tokenizer ---------- *)

PROCEDURE AddTok(kind, start, len: INTEGER);
BEGIN
  IF tokCount < MaxTokens THEN
    tokens[tokCount] := kind;
    tokStart[tokCount] := start;
    tokLen[tokCount] := len;
    tokCount := tokCount + 1
  ELSE
    tokOK := FALSE
  END
END AddTok;

PROCEDURE Tokenize(): BOOLEAN;
VAR
  i, n, start, j: INTEGER;
  ch: CHAR;
  val: REAL;
  ok, numOK: BOOLEAN;
BEGIN
  tokCount := 0; tokOK := TRUE; ok := TRUE;
  n := StrLen(line); i := 0;
  WHILE (i < n) & ok & tokOK DO
    ch := line[i];
    IF IsSpace(ch) THEN
      i := i + 1
    ELSIF IsDigit(ch) OR ((ch = ".") & (i + 1 < n) & IsDigit(line[i + 1])) THEN
      start := i;
      WHILE (i < n) & IsDigit(line[i]) DO i := i + 1 END;
      IF (i < n) & (line[i] = ".") THEN
        i := i + 1;
        WHILE (i < n) & IsDigit(line[i]) DO i := i + 1 END
      END;
      IF (i < n) & ((line[i] = "e") OR (line[i] = "E")) THEN
        j := i + 1;
        IF (j < n) & ((line[j] = "+") OR (line[j] = "-")) THEN j := j + 1 END;
        IF (j < n) & IsDigit(line[j]) THEN
          i := j;
          WHILE (i < n) & IsDigit(line[i]) DO i := i + 1 END
        END
      END;
      ParseRealInString(line, start, i, val, numOK);
      IF ~numOK THEN ok := FALSE
      ELSE
        IF tokCount < MaxTokens THEN tokNum[tokCount] := val END;
        AddTok(tkNumber, start, i - start)
      END
    ELSIF IsAlpha(ch) THEN
      start := i;
      WHILE (i < n) & (IsAlnum(line[i]) OR (line[i] = "_")) DO i := i + 1 END;
      IF MatchRange(line, start, i, "mod") THEN
        AddTok(tkMod, start, i - start)
      ELSE
        AddTok(tkIdent, start, i - start)
      END
    ELSE
      IF ch = "+" THEN AddTok(tkPlus, i, 1)
      ELSIF ch = "-" THEN AddTok(tkMinus, i, 1)
      ELSIF ch = "*" THEN AddTok(tkStar, i, 1)
      ELSIF ch = "/" THEN AddTok(tkSlash, i, 1)
      ELSIF ch = "^" THEN AddTok(tkCaret, i, 1)
      ELSIF ch = "(" THEN AddTok(tkLParen, i, 1)
      ELSIF ch = ")" THEN AddTok(tkRParen, i, 1)
      ELSIF ch = "!" THEN AddTok(tkBang, i, 1)
      ELSIF ch = "%" THEN AddTok(tkPercent, i, 1)
      ELSE ok := FALSE
      END;
      i := i + 1
    END
  END;
  IF ok & tokOK THEN
    AddTok(tkEnd, n, 0)
  END;
  RETURN ok & tokOK
END Tokenize;

(* ---------- Error and math helpers ---------- *)

PROCEDURE SetErr(kind: INTEGER);
BEGIN
  IF evalOK THEN
    evalOK := FALSE;
    errKind := kind
  END
END SetErr;

PROCEDURE IsFinite(x: REAL): BOOLEAN;
BEGIN
  RETURN (x = x) & ((x - x) = 0.0)
END IsFinite;

PROCEDURE CheckRes(x: REAL): REAL;
VAR r: REAL;
BEGIN
  r := x;
  IF ~IsFinite(r) THEN
    SetErr(errOverflow);
    r := 0.0
  END;
  RETURN r
END CheckRes;

PROCEDURE FloorReal(x: REAL): REAL;
BEGIN
  RETURN Math.round(x - 0.5)
END FloorReal;

PROCEDURE CeilReal(x: REAL): REAL;
BEGIN
  RETURN -Math.round(-x - 0.5)
END CeilReal;

PROCEDURE RoundAway(x: REAL): REAL;
VAR r: REAL;
BEGIN
  IF x >= 0.0 THEN r := Math.round(x)
  ELSE r := -Math.round(-x)
  END;
  RETURN r
END RoundAway;

PROCEDURE FMod(x, y: REAL): REAL;
VAR
  ax, ay, t, res: REAL;
  neg: BOOLEAN;
BEGIN
  IF x < 0.0 THEN neg := TRUE; ax := -x ELSE neg := FALSE; ax := x END;
  IF y < 0.0 THEN ay := -y ELSE ay := y END;
  IF ax < ay THEN
    IF neg THEN res := -ax ELSE res := ax END
  ELSE
    t := ay;
    WHILE t <= ax / 2.0 DO t := t * 2.0 END;
    WHILE t >= ay DO
      IF ax >= t THEN ax := ax - t END;
      t := t / 2.0
    END;
    IF neg THEN res := -ax ELSE res := ax END
  END;
  RETURN res
END FMod;

PROCEDURE PowerOp(a, b: REAL): REAL;
VAR r: REAL;
BEGIN
  r := 0.0;
  IF b = 0.0 THEN r := 1.0
  ELSIF a = 0.0 THEN
    IF b < 0.0 THEN SetErr(errDomain) END;
    r := 0.0
  ELSIF (a < 0.0) & (b # FloorReal(b)) THEN
    SetErr(errDomain);
    r := 0.0
  ELSE
    r := CheckRes(Math.power(a, b))
  END;
  RETURN r
END PowerOp;

PROCEDURE FactorialOp(x: REAL): REAL;
VAR
  n, i: INTEGER;
  r: REAL;
BEGIN
  r := 0.0;
  IF x < 0.0 THEN SetErr(errDomain)
  ELSIF x # FloorReal(x) THEN SetErr(errDomain)
  ELSIF x > 170.0 THEN SetErr(errOverflow)
  ELSE
    n := FLOOR(x);
    r := 1.0; i := 2;
    WHILE i <= n DO
      r := r * FLT(i);
      i := i + 1
    END;
    r := CheckRes(r)
  END;
  RETURN r
END FactorialOp;

PROCEDURE ApplyFunc(f: INTEGER; x: REAL): REAL;
VAR
  r, ax, y: REAL;
BEGIN
  r := 0.0;
  CASE f OF
    fSqrt:
      IF x < 0.0 THEN SetErr(errDomain)
      ELSE r := Math.sqrt(x)
      END
    | fCbrt:
      IF x = 0.0 THEN r := 0.0
      ELSE
        ax := ABS(x);
        y := Math.exp(Math.ln(ax) / 3.0);
        IF y # 0.0 THEN
          y := y - (y - ax / (y * y)) / 3.0
        END;
        IF x < 0.0 THEN r := -y ELSE r := y END
      END
    | fAbs:
      r := ABS(x)
    | fLn:
      IF x <= 0.0 THEN SetErr(errDomain)
      ELSE r := Math.ln(x)
      END
    | fLog:
      IF x <= 0.0 THEN SetErr(errDomain)
      ELSE r := Math.ln(x) / ln10
      END
    | fLog2:
      IF x <= 0.0 THEN SetErr(errDomain)
      ELSE r := Math.ln(x) / ln2
      END
    | fExp:
      r := Math.exp(x)
    | fSin:
      IF degMode THEN x := x * pi / 180.0 END;
      r := Math.sin(x)
    | fCos:
      IF degMode THEN x := x * pi / 180.0 END;
      r := Math.cos(x)
    | fTan:
      IF degMode THEN x := x * pi / 180.0 END;
      r := Math.tan(x)
    | fAsin:
      IF (x < -1.0) OR (x > 1.0) THEN SetErr(errDomain)
      ELSE
        r := Math.arcsin(x);
        IF degMode THEN r := r * 180.0 / pi END
      END
    | fAcos:
      IF (x < -1.0) OR (x > 1.0) THEN SetErr(errDomain)
      ELSE
        r := Math.arccos(x);
        IF degMode THEN r := r * 180.0 / pi END
      END
    | fAtan:
      r := Math.arctan(x);
      IF degMode THEN r := r * 180.0 / pi END
    | fSinh:
      r := Math.sinh(x)
    | fCosh:
      r := Math.cosh(x)
    | fTanh:
      r := Math.tanh(x)
    | fAsinh:
      ax := ABS(x);
      IF ax > 1.0E150 THEN y := Math.ln(ax) + ln2
      ELSE y := Math.ln(ax + Math.sqrt(ax * ax + 1.0))
      END;
      IF x < 0.0 THEN r := -y ELSE r := y END
    | fAcosh:
      IF x < 1.0 THEN SetErr(errDomain)
      ELSE
        IF x > 1.0E150 THEN r := Math.ln(x) + ln2
        ELSE r := Math.ln(x + Math.sqrt(x * x - 1.0))
        END
      END
    | fAtanh:
      IF (x <= -1.0) OR (x >= 1.0) THEN SetErr(errDomain)
      ELSE r := 0.5 * Math.ln((1.0 + x) / (1.0 - x))
      END
    | fFloor:
      r := FloorReal(x)
    | fCeil:
      r := CeilReal(x)
    | fRound:
      r := RoundAway(x)
    | 99:
      SetErr(errDomain)
  END;
  IF evalOK THEN r := CheckRes(r) END;
  RETURN r
END ApplyFunc;

PROCEDURE Eval(idx: INTEGER): REAL;
VAR
  k, op, f, l, r: INTEGER;
  a, b, res: REAL;
BEGIN
  res := 0.0;
  IF evalOK THEN
    k := nodes[idx].kind;
    IF k = nkNum THEN
      res := CheckRes(nodes[idx].val)
    ELSIF k = nkConst THEN
      res := CheckRes(nodes[idx].val)
    ELSIF k = nkUnary THEN
      a := Eval(nodes[idx].left);
      IF evalOK THEN
        op := nodes[idx].op;
        IF op = opNeg THEN res := CheckRes(-a)
        ELSE res := CheckRes(a)
        END
      END
    ELSIF k = nkPostfix THEN
      a := Eval(nodes[idx].left);
      IF evalOK THEN
        op := nodes[idx].op;
        IF op = opFact THEN res := FactorialOp(a)
        ELSE res := CheckRes(a / 100.0)
        END
      END
    ELSIF k = nkBin THEN
      l := nodes[idx].left;
      r := nodes[idx].right;
      op := nodes[idx].op;
      a := Eval(l);
      IF evalOK THEN
        b := Eval(r);
        IF evalOK THEN
          IF op = opAdd THEN res := CheckRes(a + b)
          ELSIF op = opSub THEN res := CheckRes(a - b)
          ELSIF op = opMul THEN res := CheckRes(a * b)
          ELSIF op = opDiv THEN
            IF b = 0.0 THEN SetErr(errDivZero)
            ELSE res := CheckRes(a / b)
            END
          ELSIF op = opMod THEN
            IF b = 0.0 THEN SetErr(errDivZero)
            ELSE res := CheckRes(FMod(a, b))
            END
          ELSIF op = opPow THEN
            res := PowerOp(a, b)
          ELSE
            SetErr(errSyntax)
          END
        END
      END
    ELSIF k = nkFunc THEN
      a := Eval(nodes[idx].left);
      IF evalOK THEN
        f := nodes[idx].func;
        res := ApplyFunc(f, a)
      END
    ELSE
      SetErr(errSyntax)
    END
  END;
  RETURN res
END Eval;

(* ---------- Result formatting ---------- *)

PROCEDURE PrintPosInt(n: INTEGER);
VAR
  buf: ARRAY 12 OF CHAR;
  i: INTEGER;
BEGIN
  IF n <= 0 THEN Out.Char("0")
  ELSE
    i := 0;
    WHILE n > 0 DO
      buf[i] := CHR(ORD("0") + (n MOD 10));
      n := n DIV 10;
      i := i + 1
    END;
    WHILE i > 0 DO
      i := i - 1;
      Out.Char(buf[i])
    END
  END
END PrintPosInt;

PROCEDURE PrintReal(x: REAL);
VAR
  neg: BOOLEAN;
  ax, d: REAL;
  k, i, f, nd, e, expo: INTEGER;
  digits: ARRAY 16 OF CHAR;
BEGIN
  IF x = 0.0 THEN Out.Char("0")
  ELSE
    IF x < 0.0 THEN neg := TRUE; ax := -x ELSE neg := FALSE; ax := x END;
    k := FLOOR(Math.log(ax, 10.0));
    d := ax;
    e := k;
    WHILE e > 300 DO d := d / 1.0E300; e := e - 300 END;
    WHILE e < -300 DO d := d * 1.0E300; e := e + 300 END;
    IF e > 0 THEN d := d / Math.power(10.0, FLT(e))
    ELSIF e < 0 THEN d := d * Math.power(10.0, FLT(-e))
    END;
    IF d >= 10.0 THEN d := d / 10.0; k := k + 1
    ELSIF d < 1.0 THEN d := d * 10.0; k := k - 1
    END;
    i := 0;
    WHILE i < 15 DO
      f := FLOOR(d);
      IF f > 9 THEN f := 9 END;
      IF f < 0 THEN f := 0 END;
      digits[i] := CHR(ORD("0") + f);
      d := (d - FLT(f)) * 10.0;
      i := i + 1
    END;
    nd := 15;
    WHILE (nd > 1) & (digits[nd - 1] = "0") DO nd := nd - 1 END;
    IF neg THEN Out.Char("-") END;
    IF (k >= -4) & (k < 15) THEN
      IF k >= 0 THEN
        IF nd <= k + 1 THEN
          i := 0;
          WHILE i < nd DO Out.Char(digits[i]); i := i + 1 END;
          i := nd;
          WHILE i <= k DO Out.Char("0"); i := i + 1 END
        ELSE
          i := 0;
          WHILE i <= k DO Out.Char(digits[i]); i := i + 1 END;
          Out.Char(".");
          WHILE i < nd DO Out.Char(digits[i]); i := i + 1 END
        END
      ELSE
        Out.String("0.");
        i := 1;
        WHILE i < -k DO Out.Char("0"); i := i + 1 END;
        i := 0;
        WHILE i < nd DO Out.Char(digits[i]); i := i + 1 END
      END
    ELSE
      Out.Char(digits[0]);
      IF nd > 1 THEN
        Out.Char(".");
        i := 1;
        WHILE i < nd DO Out.Char(digits[i]); i := i + 1 END
      END;
      Out.Char("e");
      IF k < 0 THEN Out.Char("-"); expo := -k ELSE Out.Char("+"); expo := k END;
      PrintPosInt(expo)
    END
  END
END PrintReal;

PROCEDURE EmitError(kind: INTEGER; toStderr: BOOLEAN);
VAR
  name: ARRAY 24 OF CHAR;
BEGIN
  IF kind = errDivZero THEN name := "division by zero"
  ELSIF kind = errDomain THEN name := "domain"
  ELSIF kind = errOverflow THEN name := "overflow"
  ELSE name := "syntax"
  END;
  IF toStderr THEN
    extErr.String("Error: ");
    extErr.String(name);
    extErr.Ln
  ELSE
    Out.String("Error: ");
    Out.String(name);
    Out.Ln
  END
END EmitError;

(* ---------- Parser ---------- *)

PROCEDURE NewNode(kind, left, right, op, func: INTEGER; val: REAL): INTEGER;
VAR res: INTEGER;
BEGIN
  res := 0;
  IF nodeCount >= MaxNodes THEN
    parseOK := FALSE
  ELSE
    nodes[nodeCount].kind := kind;
    nodes[nodeCount].left := left;
    nodes[nodeCount].right := right;
    nodes[nodeCount].val := val;
    nodes[nodeCount].op := op;
    nodes[nodeCount].func := func;
    res := nodeCount;
    nodeCount := nodeCount + 1
  END;
  RETURN res
END NewNode;

PROCEDURE TokIs(idx: INTEGER; lit: ARRAY OF CHAR): BOOLEAN;
VAR ok: BOOLEAN;
BEGIN
  ok := FALSE;
  IF (idx >= 0) & (idx < tokCount) THEN
    ok := MatchRange(line, tokStart[idx], tokStart[idx] + tokLen[idx], lit)
  END;
  RETURN ok
END TokIs;

PROCEDURE FuncIdForToken(idx: INTEGER): INTEGER;
VAR id: INTEGER;
BEGIN
  id := 0;
  IF TokIs(idx, "sqrt") THEN id := fSqrt
  ELSIF TokIs(idx, "cbrt") THEN id := fCbrt
  ELSIF TokIs(idx, "abs") THEN id := fAbs
  ELSIF TokIs(idx, "ln") THEN id := fLn
  ELSIF TokIs(idx, "log") THEN id := fLog
  ELSIF TokIs(idx, "log2") THEN id := fLog2
  ELSIF TokIs(idx, "exp") THEN id := fExp
  ELSIF TokIs(idx, "sin") THEN id := fSin
  ELSIF TokIs(idx, "cos") THEN id := fCos
  ELSIF TokIs(idx, "tan") THEN id := fTan
  ELSIF TokIs(idx, "asin") THEN id := fAsin
  ELSIF TokIs(idx, "acos") THEN id := fAcos
  ELSIF TokIs(idx, "atan") THEN id := fAtan
  ELSIF TokIs(idx, "sinh") THEN id := fSinh
  ELSIF TokIs(idx, "cosh") THEN id := fCosh
  ELSIF TokIs(idx, "tanh") THEN id := fTanh
  ELSIF TokIs(idx, "asinh") THEN id := fAsinh
  ELSIF TokIs(idx, "acosh") THEN id := fAcosh
  ELSIF TokIs(idx, "atanh") THEN id := fAtanh
  ELSIF TokIs(idx, "floor") THEN id := fFloor
  ELSIF TokIs(idx, "ceil") THEN id := fCeil
  ELSIF TokIs(idx, "round") THEN id := fRound
  END;
  RETURN id
END FuncIdForToken;

PROCEDURE ParseExpr(minPrec: INTEGER): INTEGER;
VAR
  left, right, t, prec, op, f, tokIdx: INTEGER;
  val: REAL;
  isConst, done: BOOLEAN;
BEGIN
  left := 0;
  IF parseOK THEN
    isConst := FALSE; val := 0.0;
    t := tokens[cur];
    IF (t = tkPlus) OR (t = tkMinus) THEN
      cur := cur + 1;
      left := ParseExpr(precUnary);
      IF parseOK THEN
        IF t = tkMinus THEN
          left := NewNode(nkUnary, left, -1, opNeg, 0, 0.0)
        ELSE
          left := NewNode(nkUnary, left, -1, opPos, 0, 0.0)
        END
      END
    ELSIF t = tkNumber THEN
      val := tokNum[cur];
      cur := cur + 1;
      left := NewNode(nkNum, -1, -1, 0, 0, val)
    ELSIF t = tkLParen THEN
      cur := cur + 1;
      left := ParseExpr(0);
      IF parseOK THEN
        IF tokens[cur] = tkRParen THEN cur := cur + 1
        ELSE parseOK := FALSE
        END
      END
    ELSIF t = tkIdent THEN
      tokIdx := cur;
      IF TokIs(tokIdx, "pi") THEN val := pi; isConst := TRUE
      ELSIF TokIs(tokIdx, "e") THEN val := econst; isConst := TRUE
      ELSIF TokIs(tokIdx, "tau") THEN val := tau; isConst := TRUE
      ELSIF TokIs(tokIdx, "phi") THEN val := phi; isConst := TRUE
      ELSIF TokIs(tokIdx, "ans") THEN val := ansVal; isConst := TRUE
      END;
      IF isConst THEN
        cur := cur + 1;
        left := NewNode(nkConst, -1, -1, 0, 0, val)
      ELSE
        f := FuncIdForToken(tokIdx);
        IF f = 0 THEN parseOK := FALSE
        ELSE
          cur := cur + 1;
          IF tokens[cur] # tkLParen THEN parseOK := FALSE
          ELSE
            cur := cur + 1;
            right := ParseExpr(0);
            IF parseOK THEN
              IF tokens[cur] # tkRParen THEN parseOK := FALSE
              ELSE
                cur := cur + 1;
                left := NewNode(nkFunc, right, -1, 0, f, 0.0)
              END
            END
          END
        END
      END
    ELSE
      parseOK := FALSE
    END;

    IF parseOK THEN
      (* Postfix operators: factorial and percent *)
      done := FALSE;
      WHILE ~done & parseOK DO
        IF tokens[cur] = tkBang THEN
          left := NewNode(nkPostfix, left, -1, opFact, 0, 0.0);
          IF parseOK THEN cur := cur + 1 END
        ELSIF tokens[cur] = tkPercent THEN
          left := NewNode(nkPostfix, left, -1, opPercent, 0, 0.0);
          IF parseOK THEN cur := cur + 1 END
        ELSE
          done := TRUE
        END
      END;

      (* Binary operators, implicit multiplication, and power *)
      done := FALSE;
      WHILE ~done & parseOK DO
        t := tokens[cur];
        IF t = tkPlus THEN prec := precAdd; op := opAdd
        ELSIF t = tkMinus THEN prec := precAdd; op := opSub
        ELSIF t = tkStar THEN prec := precMul; op := opMul
        ELSIF t = tkSlash THEN prec := precMul; op := opDiv
        ELSIF t = tkMod THEN prec := precMul; op := opMod
        ELSIF t = tkCaret THEN prec := precPow; op := opPow
        ELSIF (t = tkIdent) OR (t = tkLParen) THEN prec := precMul; op := opMul
        ELSE prec := 0; op := 0
        END;
        IF (prec = 0) OR (prec < minPrec) THEN
          done := TRUE
        ELSE
          IF t = tkCaret THEN
            cur := cur + 1;
            right := ParseExpr(precPow)
          ELSIF (t = tkIdent) OR (t = tkLParen) THEN
            right := ParseExpr(precMul + 1)
          ELSE
            cur := cur + 1;
            right := ParseExpr(prec + 1)
          END;
          IF parseOK THEN
            left := NewNode(nkBin, left, right, op, 0, 0.0)
          END
        END
      END
    END
  END;
  RETURN left
END ParseExpr;

PROCEDURE EvaluateLine(): BOOLEAN;
VAR
  root: INTEGER;
  val: REAL;
  ok: BOOLEAN;
BEGIN
  ok := FALSE;
  parseOK := Tokenize();
  IF parseOK THEN
    cur := 0; nodeCount := 0;
    root := ParseExpr(0);
    IF parseOK THEN
      IF tokens[cur] # tkEnd THEN
        errKind := errSyntax
      ELSE
        evalOK := TRUE; errKind := 0;
        val := Eval(root);
        IF evalOK THEN
          ansVal := val;
          ok := TRUE
        END
      END
    ELSE
      errKind := errSyntax
    END
  ELSE
    errKind := errSyntax
  END;
  RETURN ok
END EvaluateLine;

(* ---------- CLI and stdin ---------- *)

PROCEDURE ProcessDirective(): BOOLEAN;
VAR
  a, b, i: INTEGER;
  ok, isDir: BOOLEAN;
  val: REAL;
BEGIN
  isDir := FALSE;
  TrimBounds(line, a, b);
  IF (a < b) & (line[a] = "#") THEN
    isDir := TRUE;
    IF MatchRange(line, a, b, "#deg") THEN degMode := TRUE
    ELSIF MatchRange(line, a, b, "#rad") THEN degMode := FALSE
    ELSIF (b - a >= 4) & MatchRange(line, a, a + 4, "#ans") THEN
      i := a + 4;
      WHILE (i < b) & IsSpace(line[i]) DO i := i + 1 END;
      IF i < b THEN
        ParseRealInString(line, i, b, val, ok);
        IF ok THEN ansVal := val END
      END
    END
  END;
  RETURN isDir
END ProcessDirective;

PROCEDURE StdinMode();
VAR
  a, b: INTEGER;
  done: BOOLEAN;
BEGIN
  done := FALSE;
  WHILE ~done DO
    In.Line(line);
    TrimBounds(line, a, b);
    IF a >= b THEN done := TRUE
    ELSIF line[a] = "#" THEN
      IF ProcessDirective() THEN (* directive produces no output *) END
    ELSE
      IF EvaluateLine() THEN
        PrintReal(ansVal);
        Out.Ln
      ELSE
        EmitError(errKind, FALSE)
      END
    END
  END
END StdinMode;

PROCEDURE NoopTrap(exception: INTEGER; file: ARRAY OF CHAR; lineNo: INTEGER);
BEGIN
  (* OBNC exits with EXIT_FAILURE after the handler returns *)
END NoopTrap;

PROCEDURE FailSingle(kind: INTEGER);
BEGIN
  EmitError(kind, TRUE);
  ASSERT(FALSE)
END FailSingle;

PROCEDURE Run();
VAR
  i, count, res: INTEGER;
  arg: ARRAY MaxLine OF CHAR;
  exprSeen, truncated, ok, done: BOOLEAN;
  val: REAL;
BEGIN
  degMode := FALSE; ansVal := 0.0; exprSeen := FALSE; done := FALSE;
  count := extArgs.count;
  i := 0;
    WHILE (i < count) & ~done DO
      extArgs.Get(i, arg, res);
      IF res # 0 THEN
        FailSingle(errSyntax)
      END;
      IF (StrLen(arg) = 5) & MatchRange(arg, 0, 5, "--deg") THEN
        degMode := TRUE
      ELSIF (StrLen(arg) = 5) & MatchRange(arg, 0, 5, "--rad") THEN
        degMode := FALSE
      ELSIF (StrLen(arg) = 5) & MatchRange(arg, 0, 5, "--ans") THEN
        IF i + 1 >= count THEN
          FailSingle(errSyntax)
        END;
        i := i + 1;
        extArgs.Get(i, arg, res);
        IF res # 0 THEN FailSingle(errSyntax) END;
        ParseRealInString(arg, 0, StrLen(arg), val, ok);
        IF ~ok THEN FailSingle(errSyntax) END;
        ansVal := val
      ELSIF (StrLen(arg) = 6) & MatchRange(arg, 0, 6, "--help") THEN
        Out.String("usage: calc [--deg|--rad] [--ans N] <expr>");
        Out.Ln;
        done := TRUE
      ELSE
        IF exprSeen THEN FailSingle(errSyntax) END;
        StrCopy(arg, line, truncated);
        IF truncated THEN FailSingle(errSyntax) END;
        exprSeen := TRUE
      END;
      i := i + 1
    END;
    IF ~done THEN
      IF exprSeen THEN
        IF EvaluateLine() THEN
          PrintReal(ansVal);
          Out.Ln
        ELSE
          FailSingle(errKind)
        END
      ELSE
        StdinMode()
      END
    END
END Run;

BEGIN
  extTrap.SetHandler(NoopTrap);
  Run()
END calc.
