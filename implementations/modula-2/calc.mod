MODULE calc;

IMPORT FIO, Args;
FROM libm IMPORT sin, cos, tan, asin, acos, atan, exp, log, sqrt, pow,
                 floor, ceil, powl, sinh, cosh, tanh, asinh, acosh, atanh,
                 cbrt, log2, log10, fmod;
FROM libc IMPORT _Exit;
FROM LongStr IMPORT RealToFloat;
FROM wrapc IMPORT isfinite;

CONST
  MaxLine = 8192;
  MaxTok = 16384;
  MaxNodes = 4096;

  tkEnd = 0; tkNumber = 1; tkIdent = 2; tkOp = 3; tkLParen = 4;
  tkRParen = 5; tkBang = 6; tkPercent = 7;

  opAdd = 1; opSub = 2; opMul = 3; opDiv = 4; opMod = 5; opPow = 6;
  opNeg = 7; opPos = 8; opFact = 9; opPercent = 10;

  nkNum = 0; nkBin = 1; nkUnary = 2; nkPostfix = 3; nkFunc = 4;

  fSqrt = 1; fCbrt = 2; fAbs = 3; fLn = 4; fLog = 5; fLog2 = 6;
  fExp = 7; fSin = 8; fCos = 9; fTan = 10; fAsin = 11; fAcos = 12;
  fAtan = 13; fSinh = 14; fCosh = 15; fTanh = 16; fAsinh = 17;
  fAcosh = 18; fAtanh = 19; fFloor = 20; fCeil = 21; fRound = 22;

  errSyntax = 1; errDivZero = 2; errDomain = 3; errOverflow = 4;

  precAdd = 1; precMul = 2; precUnary = 3; precPow = 4;

VAR
  piV, eV, tauV, phiV: REAL;
  dblMax: REAL;
  dblMaxL: LONGREAL;

  line: ARRAY [0..MaxLine-1] OF CHAR;
  lineLen: INTEGER;
  argBuf: ARRAY [0..MaxLine-1] OF CHAR;

  tokKind: ARRAY [0..MaxTok-1] OF INTEGER;
  tokVal: ARRAY [0..MaxTok-1] OF REAL;
  tokOf: ARRAY [0..MaxTok-1] OF BOOLEAN;
  tokStart: ARRAY [0..MaxTok-1] OF INTEGER;
  tokLenA: ARRAY [0..MaxTok-1] OF INTEGER;
  tokOp: ARRAY [0..MaxTok-1] OF CHAR;
  tokCount: INTEGER;
  tokPos: INTEGER;

  ndKind: ARRAY [0..MaxNodes-1] OF INTEGER;
  ndLeft: ARRAY [0..MaxNodes-1] OF INTEGER;
  ndRight: ARRAY [0..MaxNodes-1] OF INTEGER;
  ndVal: ARRAY [0..MaxNodes-1] OF REAL;
  ndOp: ARRAY [0..MaxNodes-1] OF INTEGER;
  ndFunc: ARRAY [0..MaxNodes-1] OF INTEGER;
  nodeCount: INTEGER;

  degMode: BOOLEAN;
  ansVal: REAL;
  evalOK: BOOLEAN;
  errKind: INTEGER;

PROCEDURE StrLen(s: ARRAY OF CHAR): INTEGER;
VAR i: INTEGER;
BEGIN
  i := 0;
  WHILE (i <= VAL(INTEGER, HIGH(s))) & (s[i] # 0C) DO INC(i) END;
  RETURN i
END StrLen;

PROCEDURE StrEq(s: ARRAY OF CHAR; t: ARRAY OF CHAR): BOOLEAN;
VAR i, n, m: INTEGER;
BEGIN
  n := StrLen(s); m := StrLen(t);
  IF n # m THEN RETURN FALSE END;
  FOR i := 0 TO n-1 DO
    IF s[i] # t[i] THEN RETURN FALSE END
  END;
  RETURN TRUE
END StrEq;

PROCEDURE IsSpace(ch: CHAR): BOOLEAN;
BEGIN
  RETURN (ch = " ") OR (ch = CHR(9)) OR (ch = CHR(13)) OR (ch = CHR(10))
      OR (ch = CHR(12)) OR (ch = CHR(11))
END IsSpace;

PROCEDURE IsDigit(ch: CHAR): BOOLEAN;
BEGIN
  RETURN (ch >= "0") & (ch <= "9")
END IsDigit;

PROCEDURE IsIdentStart(ch: CHAR): BOOLEAN;
BEGIN
  RETURN ((ch >= "a") & (ch <= "z")) OR ((ch >= "A") & (ch <= "Z"))
      OR (ch = "_")
END IsIdentStart;

PROCEDURE IsIdentChar(ch: CHAR): BOOLEAN;
BEGIN
  RETURN ((ch >= "a") & (ch <= "z")) OR ((ch >= "A") & (ch <= "Z"))
      OR ((ch >= "0") & (ch <= "9")) OR (ch = "_")
END IsIdentChar;

PROCEDURE IdentIs(s: ARRAY OF CHAR): BOOLEAN;
VAR i, n: INTEGER;
BEGIN
  n := StrLen(s);
  IF n # tokLenA[tokPos] THEN RETURN FALSE END;
  FOR i := 0 TO n-1 DO
    IF line[tokStart[tokPos]+i] # s[i] THEN RETURN FALSE END
  END;
  RETURN TRUE
END IdentIs;

PROCEDURE SetErr(kind: INTEGER);
BEGIN
  IF evalOK THEN evalOK := FALSE; errKind := kind END
END SetErr;

PROCEDURE CheckRes(x: REAL): REAL;
BEGIN
  IF isfinite(x) = 0 THEN SetErr(errOverflow); RETURN 0.0 END;
  RETURN x
END CheckRes;

PROCEDURE FactorialOp(x: REAL): REAL;
VAR i, n: INTEGER; acc: LONGREAL;
BEGIN
  IF x < 0.0 THEN SetErr(errDomain); RETURN 0.0 END;
  IF x # floor(x) THEN SetErr(errDomain); RETURN 0.0 END;
  IF x > 170.0 THEN SetErr(errOverflow); RETURN 0.0 END;
  n := TRUNC(x);
  acc := 1.0;
  FOR i := 1 TO n DO acc := acc * VAL(LONGREAL, i) END;
  RETURN CheckRes(VAL(REAL, acc))
END FactorialOp;

PROCEDURE PowerOp(a, b: REAL): REAL;
VAR r: REAL;
BEGIN
  IF (a = 0.0) & (b < 0.0) THEN SetErr(errDomain); RETURN 0.0 END;
  IF (a < 0.0) & (b # floor(b)) THEN SetErr(errDomain); RETURN 0.0 END;
  r := pow(a, b);
  IF r # r THEN SetErr(errDomain); RETURN 0.0 END;
  RETURN CheckRes(r)
END PowerOp;

PROCEDURE RoundAway(x: REAL): REAL;
BEGIN
  IF x >= 0.0 THEN RETURN CheckRes(floor(x + 0.5)) END;
  RETURN CheckRes(ceil(x - 0.5))
END RoundAway;

PROCEDURE ApplyFunc(fid: INTEGER; x: REAL): REAL;
VAR r: REAL;
BEGIN
  r := 0.0;
  CASE fid OF
    fSqrt: IF x < 0.0 THEN SetErr(errDomain) ELSE r := sqrt(x) END
  | fCbrt: r := cbrt(x)
  | fAbs: r := ABS(x)
  | fLn: IF x <= 0.0 THEN SetErr(errDomain) ELSE r := log(x) END
  | fLog: IF x <= 0.0 THEN SetErr(errDomain) ELSE r := log10(x) END
  | fLog2: IF x <= 0.0 THEN SetErr(errDomain) ELSE r := log2(x) END
  | fExp: r := exp(x)
  | fSin: IF degMode THEN r := sin(x * piV / 180.0) ELSE r := sin(x) END
  | fCos: IF degMode THEN r := cos(x * piV / 180.0) ELSE r := cos(x) END
  | fTan: IF degMode THEN r := tan(x * piV / 180.0) ELSE r := tan(x) END
  | fAsin:
      IF (x < -1.0) OR (x > 1.0) THEN SetErr(errDomain)
      ELSE r := asin(x); IF degMode THEN r := r * 180.0 / piV END
      END
  | fAcos:
      IF (x < -1.0) OR (x > 1.0) THEN SetErr(errDomain)
      ELSE r := acos(x); IF degMode THEN r := r * 180.0 / piV END
      END
  | fAtan:
      r := atan(x); IF degMode THEN r := r * 180.0 / piV END
  | fSinh: r := sinh(x)
  | fCosh: r := cosh(x)
  | fTanh: r := tanh(x)
  | fAsinh: r := asinh(x)
  | fAcosh: IF x < 1.0 THEN SetErr(errDomain) ELSE r := acosh(x) END
  | fAtanh:
      IF (x <= -1.0) OR (x >= 1.0) THEN SetErr(errDomain)
      ELSE r := atanh(x) END
  | fFloor: r := floor(x)
  | fCeil: r := ceil(x)
  | fRound: r := RoundAway(x)
  ELSE SetErr(errDomain)
  END;
  IF evalOK THEN r := CheckRes(r) END;
  RETURN r
END ApplyFunc;

PROCEDURE DigVal(ch: CHAR): LONGREAL;
BEGIN
  RETURN VAL(LONGREAL, ORD(ch) - ORD("0"))
END DigVal;

PROCEDURE ConvertNumber(start, finish: INTEGER; VAR val: REAL;
                        VAR oflow: BOOLEAN);
VAR i, expVal, fracDigits, expSign, scale: INTEGER;
    mant, value: LONGREAL;
BEGIN
  mant := 0.0; fracDigits := 0; expVal := 0; expSign := 1; i := start;
  WHILE (i < finish) & IsDigit(line[i]) DO
    mant := mant * VAL(LONGREAL, 10) + DigVal(line[i]); INC(i)
  END;
  IF (i < finish) & (line[i] = ".") THEN
    INC(i);
    WHILE (i < finish) & IsDigit(line[i]) DO
      mant := mant * VAL(LONGREAL, 10) + DigVal(line[i]);
      INC(fracDigits); INC(i)
    END
  END;
  IF (i < finish) & ((line[i] = "e") OR (line[i] = "E")) THEN
    INC(i);
    IF (i < finish) & (line[i] = "+") THEN INC(i)
    ELSIF (i < finish) & (line[i] = "-") THEN expSign := -1; INC(i) END;
    WHILE (i < finish) & IsDigit(line[i]) DO
      IF expVal < 100000 THEN
        expVal := expVal * 10 + (VAL(INTEGER, ORD(line[i])) - 48)
      END;
      INC(i)
    END
  END;
  oflow := FALSE; val := 0.0;
  IF mant = 0.0 THEN RETURN END;
  scale := expSign * expVal - fracDigits;
  value := mant * powl(VAL(LONGREAL, 10), VAL(LONGREAL, scale));
  IF (value # value) OR (ABS(value) > dblMaxL) THEN oflow := TRUE
  ELSE val := VAL(REAL, value) END
END ConvertNumber;

PROCEDURE NewTok(kind: INTEGER): INTEGER;
BEGIN
  tokKind[tokCount] := kind;
  tokVal[tokCount] := 0.0;
  tokOf[tokCount] := FALSE;
  tokStart[tokCount] := 0;
  tokLenA[tokCount] := 0;
  tokOp[tokCount] := 0C;
  INC(tokCount);
  RETURN tokCount - 1
END NewTok;

PROCEDURE Tokenize(): BOOLEAN;
VAR i, j, start, t: INTEGER; ch: CHAR; v: REAL; of: BOOLEAN;
BEGIN
  tokCount := 0; i := 0;
  WHILE i < lineLen DO
    ch := line[i];
    IF IsSpace(ch) THEN
      INC(i)
    ELSIF IsDigit(ch) OR ((ch = ".") & (i + 1 < lineLen)
                         & IsDigit(line[i+1])) THEN
      start := i;
      WHILE (i < lineLen) & IsDigit(line[i]) DO INC(i) END;
      IF (i < lineLen) & (line[i] = ".") THEN
        INC(i);
        WHILE (i < lineLen) & IsDigit(line[i]) DO INC(i) END
      END;
      IF (i < lineLen) & ((line[i] = "e") OR (line[i] = "E")) THEN
        j := i + 1;
        IF (j < lineLen) & ((line[j] = "+") OR (line[j] = "-")) THEN
          INC(j)
        END;
        IF (j < lineLen) & IsDigit(line[j]) THEN
          i := j;
          WHILE (i < lineLen) & IsDigit(line[i]) DO INC(i) END
        END
      END;
      IF tokCount >= MaxTok THEN RETURN FALSE END;
      ConvertNumber(start, i, v, of);
      t := NewTok(tkNumber);
      tokVal[t] := v; tokOf[t] := of;
      tokStart[t] := start; tokLenA[t] := i - start
    ELSIF IsIdentStart(ch) THEN
      start := i;
      WHILE (i < lineLen) & IsIdentChar(line[i]) DO INC(i) END;
      IF tokCount >= MaxTok THEN RETURN FALSE END;
      t := NewTok(tkIdent);
      tokStart[t] := start; tokLenA[t] := i - start
    ELSIF (ch = "+") OR (ch = "-") OR (ch = "*") OR (ch = "/")
       OR (ch = "^") THEN
      IF tokCount >= MaxTok THEN RETURN FALSE END;
      t := NewTok(tkOp); tokOp[t] := ch; INC(i)
    ELSIF ch = "(" THEN
      IF tokCount >= MaxTok THEN RETURN FALSE END;
      t := NewTok(tkLParen); INC(i)
    ELSIF ch = ")" THEN
      IF tokCount >= MaxTok THEN RETURN FALSE END;
      t := NewTok(tkRParen); INC(i)
    ELSIF ch = "!" THEN
      IF tokCount >= MaxTok THEN RETURN FALSE END;
      t := NewTok(tkBang); INC(i)
    ELSIF ch = "%" THEN
      IF tokCount >= MaxTok THEN RETURN FALSE END;
      t := NewTok(tkPercent); INC(i)
    ELSE
      RETURN FALSE
    END
  END;
  IF tokCount >= MaxTok THEN RETURN FALSE END;
  t := NewTok(tkEnd);
  RETURN TRUE
END Tokenize;

PROCEDURE FuncIdOf(): INTEGER;
BEGIN
  IF IdentIs("sqrt") THEN RETURN fSqrt
  ELSIF IdentIs("cbrt") THEN RETURN fCbrt
  ELSIF IdentIs("abs") THEN RETURN fAbs
  ELSIF IdentIs("ln") THEN RETURN fLn
  ELSIF IdentIs("log") THEN RETURN fLog
  ELSIF IdentIs("log2") THEN RETURN fLog2
  ELSIF IdentIs("exp") THEN RETURN fExp
  ELSIF IdentIs("sin") THEN RETURN fSin
  ELSIF IdentIs("cos") THEN RETURN fCos
  ELSIF IdentIs("tan") THEN RETURN fTan
  ELSIF IdentIs("asin") THEN RETURN fAsin
  ELSIF IdentIs("acos") THEN RETURN fAcos
  ELSIF IdentIs("atan") THEN RETURN fAtan
  ELSIF IdentIs("sinh") THEN RETURN fSinh
  ELSIF IdentIs("cosh") THEN RETURN fCosh
  ELSIF IdentIs("tanh") THEN RETURN fTanh
  ELSIF IdentIs("asinh") THEN RETURN fAsinh
  ELSIF IdentIs("acosh") THEN RETURN fAcosh
  ELSIF IdentIs("atanh") THEN RETURN fAtanh
  ELSIF IdentIs("floor") THEN RETURN fFloor
  ELSIF IdentIs("ceil") THEN RETURN fCeil
  ELSIF IdentIs("round") THEN RETURN fRound
  END;
  RETURN 0
END FuncIdOf;

PROCEDURE NewNode(kind: INTEGER): INTEGER;
VAR idx: INTEGER;
BEGIN
  IF nodeCount >= MaxNodes THEN SetErr(errSyntax); RETURN 0 END;
  idx := nodeCount; INC(nodeCount);
  ndKind[idx] := kind; ndLeft[idx] := 0; ndRight[idx] := 0;
  ndVal[idx] := 0.0; ndOp[idx] := 0; ndFunc[idx] := 0;
  RETURN idx
END NewNode;

PROCEDURE ParseExpr(minPrec: INTEGER): INTEGER;
VAR node, rhs, arg, fid, prec, op: INTEGER;
    isImplicit, finished: BOOLEAN;
BEGIN
  node := 0;
  IF ~evalOK THEN RETURN 0 END;
  IF (tokKind[tokPos] = tkOp)
     & ((tokOp[tokPos] = "+") OR (tokOp[tokPos] = "-")) THEN
    IF tokOp[tokPos] = "-" THEN op := opNeg ELSE op := opPos END;
    INC(tokPos);
    rhs := ParseExpr(precUnary);
    IF evalOK THEN
      node := NewNode(nkUnary); ndOp[node] := op; ndLeft[node] := rhs
    END
  ELSIF tokKind[tokPos] = tkNumber THEN
    IF tokOf[tokPos] THEN SetErr(errOverflow) END;
    node := NewNode(nkNum); ndVal[node] := tokVal[tokPos];
    INC(tokPos)
  ELSIF tokKind[tokPos] = tkLParen THEN
    INC(tokPos);
    node := ParseExpr(0);
    IF evalOK THEN
      IF tokKind[tokPos] # tkRParen THEN SetErr(errSyntax)
      ELSE INC(tokPos) END
    END
  ELSIF tokKind[tokPos] = tkIdent THEN
    IF IdentIs("ans") THEN
      node := NewNode(nkNum); ndVal[node] := ansVal; INC(tokPos)
    ELSIF IdentIs("pi") THEN
      node := NewNode(nkNum); ndVal[node] := piV; INC(tokPos)
    ELSIF IdentIs("e") THEN
      node := NewNode(nkNum); ndVal[node] := eV; INC(tokPos)
    ELSIF IdentIs("tau") THEN
      node := NewNode(nkNum); ndVal[node] := tauV; INC(tokPos)
    ELSIF IdentIs("phi") THEN
      node := NewNode(nkNum); ndVal[node] := phiV; INC(tokPos)
    ELSE
      fid := FuncIdOf();
      IF fid = 0 THEN SetErr(errSyntax)
      ELSE
        INC(tokPos);
        IF tokKind[tokPos] # tkLParen THEN SetErr(errSyntax)
        ELSE
          INC(tokPos);
          arg := ParseExpr(0);
          IF evalOK THEN
            IF tokKind[tokPos] # tkRParen THEN SetErr(errSyntax)
            ELSE
              INC(tokPos);
              node := NewNode(nkFunc); ndFunc[node] := fid;
              ndLeft[node] := arg
            END
          END
        END
      END
    END
  ELSE
    SetErr(errSyntax)
  END;
  WHILE evalOK & ((tokKind[tokPos] = tkBang) OR (tokKind[tokPos] = tkPercent)) DO
    IF tokKind[tokPos] = tkPercent THEN op := opPercent ELSE op := opFact END;
    INC(tokPos);
    rhs := node;
    node := NewNode(nkPostfix); ndOp[node] := op; ndLeft[node] := rhs
  END;
  finished := FALSE;
  WHILE evalOK & ~finished DO
    prec := 0; op := 0; isImplicit := FALSE;
    IF tokKind[tokPos] = tkOp THEN
      IF tokOp[tokPos] = "+" THEN op := opAdd; prec := precAdd
      ELSIF tokOp[tokPos] = "-" THEN op := opSub; prec := precAdd
      ELSIF tokOp[tokPos] = "*" THEN op := opMul; prec := precMul
      ELSIF tokOp[tokPos] = "/" THEN op := opDiv; prec := precMul
      ELSIF tokOp[tokPos] = "^" THEN op := opPow; prec := precPow
      END
    ELSIF (tokKind[tokPos] = tkIdent) & IdentIs("mod") THEN
      op := opMod; prec := precMul
    ELSIF (tokKind[tokPos] = tkLParen) OR (tokKind[tokPos] = tkIdent) THEN
      op := opMul; prec := precMul; isImplicit := TRUE
    END;
    IF (prec = 0) OR (prec < minPrec) THEN
      finished := TRUE
    ELSE
      IF ~isImplicit THEN INC(tokPos) END;
      IF op = opPow THEN rhs := ParseExpr(prec)
      ELSE rhs := ParseExpr(prec + 1) END;
      IF evalOK THEN
        arg := node;
        node := NewNode(nkBin); ndOp[node] := op;
        ndLeft[node] := arg; ndRight[node] := rhs
      END
    END
  END;
  RETURN node
END ParseExpr;

PROCEDURE Eval(idx: INTEGER): REAL;
VAR k, op: INTEGER; a, b, res: REAL;
BEGIN
  res := 0.0;
  IF evalOK THEN
    k := ndKind[idx];
    IF k = nkNum THEN
      res := CheckRes(ndVal[idx])
    ELSIF k = nkUnary THEN
      a := Eval(ndLeft[idx]);
      IF evalOK THEN
        IF ndOp[idx] = opNeg THEN res := CheckRes(-a) ELSE res := a END
      END
    ELSIF k = nkPostfix THEN
      a := Eval(ndLeft[idx]);
      IF evalOK THEN
        IF ndOp[idx] = opFact THEN res := FactorialOp(a)
        ELSE res := CheckRes(a / 100.0) END
      END
    ELSIF k = nkFunc THEN
      a := Eval(ndLeft[idx]);
      IF evalOK THEN res := ApplyFunc(ndFunc[idx], a) END
    ELSIF k = nkBin THEN
      op := ndOp[idx];
      a := Eval(ndLeft[idx]);
      IF evalOK THEN b := Eval(ndRight[idx]) END;
      IF evalOK THEN
        IF op = opAdd THEN res := CheckRes(a + b)
        ELSIF op = opSub THEN res := CheckRes(a - b)
        ELSIF op = opMul THEN res := CheckRes(a * b)
        ELSIF op = opDiv THEN
          IF b = 0.0 THEN SetErr(errDivZero) ELSE res := CheckRes(a / b) END
        ELSIF op = opMod THEN
          IF b = 0.0 THEN SetErr(errDivZero)
          ELSE res := CheckRes(fmod(a, b)) END
        ELSIF op = opPow THEN res := PowerOp(a, b)
        END
      END
    END
  END;
  RETURN res
END Eval;

PROCEDURE EvaluateLine(): BOOLEAN;
VAR root: INTEGER; r: REAL;
BEGIN
  evalOK := TRUE; errKind := errSyntax; tokPos := 0; nodeCount := 0;
  IF ~Tokenize() THEN SetErr(errSyntax); RETURN FALSE END;
  IF tokKind[tokPos] = tkEnd THEN SetErr(errSyntax); RETURN FALSE END;
  root := ParseExpr(0);
  IF evalOK & (tokKind[tokPos] # tkEnd) THEN SetErr(errSyntax) END;
  IF ~evalOK THEN RETURN FALSE END;
  r := Eval(root);
  IF ~evalOK THEN RETURN FALSE END;
  ansVal := r;
  RETURN TRUE
END EvaluateLine;

PROCEDURE PrintReal(x: REAL);
VAR buf: ARRAY [0..255] OF CHAR;
BEGIN
  IF x = 0.0 THEN
    FIO.WriteString(FIO.StdOut, "0")
  ELSE
    RealToFloat(VAL(LONGREAL, x), 17, buf);
    FIO.WriteString(FIO.StdOut, buf)
  END;
  FIO.WriteChar(FIO.StdOut, CHR(10))
END PrintReal;

PROCEDURE EmitError(kind: INTEGER; toErr: BOOLEAN);
VAR f: FIO.File;
BEGIN
  IF toErr THEN f := FIO.StdErr ELSE f := FIO.StdOut END;
  FIO.WriteString(f, "Error: ");
  CASE kind OF
    errDivZero: FIO.WriteString(f, "division by zero")
  | errDomain: FIO.WriteString(f, "domain")
  | errOverflow: FIO.WriteString(f, "overflow")
  ELSE FIO.WriteString(f, "syntax")
  END;
  FIO.WriteChar(f, CHR(10))
END EmitError;

PROCEDURE TrimBounds(VAR a, b: INTEGER);
BEGIN
  a := 0;
  WHILE (a < lineLen) & IsSpace(line[a]) DO INC(a) END;
  b := lineLen;
  WHILE (b > a) & IsSpace(line[b-1]) DO DEC(b) END
END TrimBounds;

PROCEDURE ParseSignedNumber(start, finish: INTEGER;
                            VAR v: REAL; VAR ok: BOOLEAN);
VAR i, expVal, fracDigits, expSign, scale, nDigits: INTEGER;
    mant, value: LONGREAL; neg: BOOLEAN;
BEGIN
  ok := FALSE; v := 0.0;
  i := start;
  WHILE (i < finish) & IsSpace(line[i]) DO INC(i) END;
  neg := FALSE;
  IF (i < finish) & (line[i] = "-") THEN neg := TRUE; INC(i)
  ELSIF (i < finish) & (line[i] = "+") THEN INC(i) END;
  mant := 0.0; fracDigits := 0; expVal := 0; expSign := 1; nDigits := 0;
  WHILE (i < finish) & IsDigit(line[i]) DO
    mant := mant * VAL(LONGREAL, 10) + DigVal(line[i]);
    INC(nDigits); INC(i)
  END;
  IF (i < finish) & (line[i] = ".") THEN
    INC(i);
    WHILE (i < finish) & IsDigit(line[i]) DO
      mant := mant * VAL(LONGREAL, 10) + DigVal(line[i]);
      INC(fracDigits); INC(nDigits); INC(i)
    END
  END;
  IF nDigits = 0 THEN RETURN END;
  IF (i < finish) & ((line[i] = "e") OR (line[i] = "E")) THEN
    INC(i);
    IF (i < finish) & (line[i] = "+") THEN INC(i)
    ELSIF (i < finish) & (line[i] = "-") THEN expSign := -1; INC(i) END;
    IF (i >= finish) OR ~IsDigit(line[i]) THEN RETURN END;
    WHILE (i < finish) & IsDigit(line[i]) DO
      IF expVal < 100000 THEN
        expVal := expVal * 10 + (VAL(INTEGER, ORD(line[i])) - 48)
      END;
      INC(i)
    END
  END;
  WHILE (i < finish) & IsSpace(line[i]) DO INC(i) END;
  IF i # finish THEN RETURN END;
  IF mant = 0.0 THEN
    ok := TRUE; RETURN
  END;
  scale := expSign * expVal - fracDigits;
  value := mant * powl(VAL(LONGREAL, 10), VAL(LONGREAL, scale));
  IF neg THEN value := -value END;
  IF (value # value) OR (ABS(value) > dblMaxL) THEN
    v := 1.0 / 0.0;
    IF neg THEN v := -v END;
    ok := TRUE; RETURN
  END;
  v := VAL(REAL, value);
  ok := TRUE
END ParseSignedNumber;

PROCEDURE WordEq(a, b: INTEGER; s: ARRAY OF CHAR): BOOLEAN;
VAR i, n: INTEGER; ch: CHAR;
BEGIN
  n := StrLen(s);
  IF b - a # n THEN RETURN FALSE END;
  FOR i := 0 TO n-1 DO
    ch := line[a+i];
    IF (ch >= "A") & (ch <= "Z") THEN ch := CHR(ORD(ch) + 32) END;
    IF ch # s[i] THEN RETURN FALSE END
  END;
  RETURN TRUE
END WordEq;

PROCEDURE ProcessDirective(): BOOLEAN;
VAR a, b, wEnd, vStart: INTEGER; v: REAL; ok: BOOLEAN;
BEGIN
  TrimBounds(a, b);
  IF (a >= b) OR (line[a] # "#") THEN RETURN FALSE END;
  wEnd := a;
  WHILE (wEnd < b) & ~IsSpace(line[wEnd]) DO INC(wEnd) END;
  IF WordEq(a, wEnd, "#deg") THEN
    degMode := TRUE
  ELSIF WordEq(a, wEnd, "#rad") THEN
    degMode := FALSE
  ELSIF WordEq(a, wEnd, "#ans") THEN
    vStart := wEnd;
    WHILE (vStart < b) & IsSpace(line[vStart]) DO INC(vStart) END;
    IF vStart < b THEN
      ParseSignedNumber(vStart, b, v, ok);
      IF ok THEN ansVal := v END
    END
  END;
  RETURN TRUE
END ProcessDirective;

PROCEDURE StdinMode();
VAR a, b: INTEGER; done: BOOLEAN;
BEGIN
  done := FALSE;
  WHILE ~done DO
    line[0] := 0C;
    FIO.ReadString(FIO.StdIn, line);
    IF FIO.EOF(FIO.StdIn) & (line[0] = 0C) THEN
      done := TRUE
    ELSE
      lineLen := StrLen(line);
      TrimBounds(a, b);
      IF a >= b THEN
        done := TRUE
      ELSIF line[a] = "#" THEN
        IF ProcessDirective() THEN (* silent *) END
      ELSE
        IF EvaluateLine() THEN
          PrintReal(ansVal); FIO.FlushBuffer(FIO.StdOut)
        ELSE
          EmitError(errKind, FALSE); FIO.FlushBuffer(FIO.StdOut)
        END
      END
    END
  END
END StdinMode;

PROCEDURE FillLine(s: ARRAY OF CHAR);
VAR i, n: INTEGER;
BEGIN
  n := StrLen(s);
  IF n > MaxLine - 1 THEN n := MaxLine - 1 END;
  FOR i := 0 TO MaxLine-1 DO line[i] := 0C END;
  FOR i := 0 TO n-1 DO line[i] := s[i] END;
  lineLen := n
END FillLine;

PROCEDURE AppendLine(s: ARRAY OF CHAR);
VAR i, n, pos: INTEGER;
BEGIN
  n := StrLen(s);
  pos := lineLen;
  IF pos > 0 THEN
    IF pos < MaxLine - 1 THEN line[pos] := " "; INC(pos) END
  END;
  i := 0;
  WHILE (i < n) & (pos < MaxLine - 1) DO
    line[pos] := s[i]; INC(pos); INC(i)
  END;
  line[pos] := 0C;
  lineLen := pos
END AppendLine;

PROCEDURE FailSyntax();
BEGIN
  EmitError(errSyntax, TRUE);
  FIO.FlushBuffer(FIO.StdOut); FIO.FlushBuffer(FIO.StdErr);
  _Exit(1)
END FailSyntax;

VAR
  nArgs, iArg, saveI, saveLen: INTEGER;
  exprSeen: BOOLEAN;
  tmpVal: REAL;
  tmpOk: BOOLEAN;
  saveBuf: ARRAY [0..MaxLine-1] OF CHAR;

BEGIN
  piV := 3.14159265358979323846;
  eV := 2.71828182845904523536;
  tauV := 6.28318530717958647692;
  phiV := 1.61803398874989484820;
  dblMax := 1.7976931348623157E308;
  dblMaxL := 1.7976931348623157E308;
  degMode := FALSE; ansVal := 0.0; exprSeen := FALSE;
  lineLen := 0; line[0] := 0C;
  nArgs := Args.Narg();
  iArg := 1;
  WHILE iArg < nArgs DO
    IF ~Args.GetArg(argBuf, iArg) THEN FailSyntax() END;
    IF StrEq(argBuf, "--deg") THEN
      degMode := TRUE
    ELSIF StrEq(argBuf, "--rad") THEN
      degMode := FALSE
    ELSIF StrEq(argBuf, "--ans") THEN
      IF iArg + 1 >= nArgs THEN FailSyntax() END;
      INC(iArg);
      IF ~Args.GetArg(argBuf, iArg) THEN FailSyntax() END;
      saveLen := lineLen;
      FOR saveI := 0 TO MaxLine-1 DO saveBuf[saveI] := line[saveI] END;
      FillLine(argBuf);
      ParseSignedNumber(0, lineLen, tmpVal, tmpOk);
      IF ~tmpOk THEN FailSyntax() END;
      ansVal := tmpVal;
      lineLen := saveLen;
      FOR saveI := 0 TO MaxLine-1 DO line[saveI] := saveBuf[saveI] END
    ELSIF StrEq(argBuf, "--help") OR StrEq(argBuf, "-h") THEN
      FIO.WriteString(FIO.StdOut,
        "Usage: calc [--deg|--rad] [--ans N] <expr>");
      FIO.WriteChar(FIO.StdOut, CHR(10));
      FIO.FlushBuffer(FIO.StdOut);
      _Exit(0)
    ELSE
      IF exprSeen THEN AppendLine(argBuf)
      ELSE FillLine(argBuf); exprSeen := TRUE END
    END;
    INC(iArg)
  END;
  IF exprSeen THEN
    IF EvaluateLine() THEN
      PrintReal(ansVal);
      FIO.FlushBuffer(FIO.StdOut);
      _Exit(0)
    ELSE
      EmitError(errKind, TRUE);
      FIO.FlushBuffer(FIO.StdOut); FIO.FlushBuffer(FIO.StdErr);
      _Exit(1)
    END
  ELSE
    StdinMode();
    FIO.FlushBuffer(FIO.StdOut);
    _Exit(0)
  END
END calc.
