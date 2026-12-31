       IDENTIFICATION DIVISION.
       PROGRAM-ID. POLYCALC.
       DATA DIVISION.
       WORKING-STORAGE SECTION.

       01  WS-CONSTANTS.
           05 PI-VAL        USAGE COMP-2 VALUE 3.14159265358979323846.
           05 E-VAL         USAGE COMP-2 VALUE 2.71828182845904523536.
           05 TAU-VAL       USAGE COMP-2 VALUE 6.28318530717958647692.
           05 PHI-VAL       USAGE COMP-2 VALUE 1.61803398874989484820.
           05 LN2-VAL       USAGE COMP-2 VALUE 0.69314718055994530942.
           05 MAX-DOUBLE    USAGE COMP-2 VALUE 1.7976931348623157E+308.

       01  CLI-VARS.
           05 ARG-CNT       PIC 9(5) VALUE 0.
           05 ARG-I         PIC 9(5) VALUE 0.
           05 WS-ARGNUM     PIC 9(5) VALUE 0.
           05 ARG-TXT       PIC X(4096) VALUE SPACES.
           05 ARG-TRIM      PIC X(4096) VALUE SPACES.
           05 EXPR-BUF      PIC X(8192) VALUE SPACES.
           05 EXPR-USED     PIC 9(4) VALUE 0.
           05 POS-COUNT     PIC 9(5) VALUE 0.
           05 CLI-DEG       PIC 9 VALUE 0.
           05 CLI-ANS       USAGE COMP-2 VALUE 0.
           05 COPY-LEN      PIC 9(4) VALUE 0.

       01  ENV-VARS.
           05 CUR-DEG       PIC 9 VALUE 0.
           05 CUR-ANS       USAGE COMP-2 VALUE 0.

       01  ERR-CODE         PIC 9 VALUE 0.
      *>  0 = ok, 1 = syntax, 2 = division by zero, 3 = domain, 4 = overflow

       01  TOKEN-VARS.
           05 TK-COUNT      PIC 9(4) VALUE 0.
           05 TK-POS        PIC 9(4) VALUE 1.
           05 MAX-TK        PIC 9(4) VALUE 2046.

       01  TK-TABLE.
           05 TK-ENTRY OCCURS 2048 TIMES.
              10 TK-KIND    PIC 9 VALUE 0.
              10 TK-OP      PIC X VALUE SPACE.
              10 TK-TEXT    PIC X(32) VALUE SPACES.
              10 TK-NUM     USAGE COMP-2 VALUE 0.
              10 TK-ERR     PIC 9 VALUE 0.
      *>  TK-KIND: 0=EOF, 1=NUMBER, 2=IDENT, 3=OP, 4=LPAREN, 5=RPAREN,
      *>            6=BANG, 7=PERCENT

       01  SCAN-VARS.
           05 S-IDX         PIC 9(4) VALUE 1.
           05 S-CH          PIC X VALUE SPACE.
           05 S-START       PIC 9(4) VALUE 0.
           05 S-J           PIC 9(4) VALUE 0.
           05 NUM-LEN       PIC 9(4) VALUE 0.
           05 ID-LEN        PIC 9(4) VALUE 0.
           05 SCAN-SRC      PIC X(8192) VALUE SPACES.
           05 SCAN-LEN      PIC 9(4) VALUE 0.

       01  NUMPARSE-VARS.
           05 NS-BUF        PIC X(512) VALUE SPACES.
           05 NS-LEN        PIC 9(4) VALUE 0.
           05 NS-VAL        USAGE COMP-2 VALUE 0.
           05 NS-ERR        PIC 9 VALUE 0.
           05 NS-P          PIC 9(4) VALUE 1.
           05 NS-CH         PIC X VALUE SPACE.
           05 NS-MANT       USAGE COMP-2 VALUE 0.
           05 NS-DEC-EXP    PIC S9(6) VALUE 0.
           05 NS-SIG        PIC 9(3) VALUE 0.
           05 NS-DOT        PIC 9 VALUE 0.
           05 NS-ANY-DIG    PIC 9 VALUE 0.
           05 NS-ESIGN      PIC S9 VALUE 1.
           05 NS-EVAL       PIC 9(6) VALUE 0.
           05 NS-EDIGS      PIC 9 VALUE 0.
           05 NS-DIG        PIC 9(2) VALUE 0.
           05 NS-I          PIC 9(5) VALUE 0.
           05 NS-POS-EXP    PIC 9(5) VALUE 0.
           05 NS-SIGN       PIC S9 VALUE 1.

       01  PARSE-VARS.
           05 MAX-DEPTH     PIC 9(4) VALUE 200.
           05 D-ADD         PIC 9(4) VALUE 0.
           05 D-MUL         PIC 9(4) VALUE 0.
           05 D-UN          PIC 9(4) VALUE 0.
           05 D-POW         PIC 9(4) VALUE 0.
           05 D-POST        PIC 9(4) VALUE 0.
           05 D-PRIM        PIC 9(4) VALUE 0.
           05 R-ADD         USAGE COMP-2 VALUE 0.
           05 R-MUL         USAGE COMP-2 VALUE 0.
           05 R-UN          USAGE COMP-2 VALUE 0.
           05 R-POW         USAGE COMP-2 VALUE 0.
           05 R-POST        USAGE COMP-2 VALUE 0.
           05 R-PRIM        USAGE COMP-2 VALUE 0.
           05 EVAL-RES      USAGE COMP-2 VALUE 0.

       01  STK-AREA.
           05 ACC-ADD       USAGE COMP-2 OCCURS 200 TIMES.
           05 OPC-ADD       PIC X OCCURS 200 TIMES.
           05 ACC-MUL       USAGE COMP-2 OCCURS 200 TIMES.
           05 OPC-MUL       PIC X OCCURS 200 TIMES.
           05 SIGN-UN       PIC X OCCURS 200 TIMES.
           05 BASE-POW      USAGE COMP-2 OCCURS 200 TIMES.
           05 ACC-POST      USAGE COMP-2 OCCURS 200 TIMES.
           05 FNID-STK      PIC 9(3) OCCURS 200 TIMES.

       01  FN-VARS.
           05 FN-ID         PIC 9(3) VALUE 0.
           05 FN-I          PIC 9(3) VALUE 0.
           05 FN-ARG        USAGE COMP-2 VALUE 0.
           05 FN-RES        USAGE COMP-2 VALUE 0.
           05 FN-TMP        USAGE COMP-2 VALUE 0.

       01  FN-TABLE.
           05 FN-NAME OCCURS 22 TIMES PIC X(6) VALUE SPACES.

       01  MATH-VARS.
           05 FC-X          USAGE COMP-2 VALUE 0.
           05 FC-R          USAGE COMP-2 VALUE 0.
           05 FC-TMP        USAGE COMP-2 VALUE 0.
           05 FC-N          PIC 9(3) VALUE 0.
           05 FC-I          PIC 9(3) VALUE 0.
           05 PW-B          USAGE COMP-2 VALUE 0.
           05 PW-E          USAGE COMP-2 VALUE 0.
           05 PW-R          USAGE COMP-2 VALUE 0.
           05 PW-TMP        USAGE COMP-2 VALUE 0.

       01  STDIN-VARS.
           05 IN-CHAR       PIC S9(9) VALUE 0.
           05 IN-CODE       PIC 9(4) VALUE 0.
           05 IN-BUF        PIC X(8192) VALUE SPACES.
           05 IN-LEN        PIC 9(4) VALUE 0.
           05 IN-POS        PIC 9(4) VALUE 1.
           05 IN-END        PIC 9(4) VALUE 0.
           05 IN-P          PIC 9(4) VALUE 1.
           05 IN-EOF        PIC 9 VALUE 0.
           05 DIR-POS       PIC 9(4) VALUE 1.
           05 DIR-LEN       PIC 9(4) VALUE 0.
           05 DIR-STR       PIC X(32) VALUE SPACES.
           05 DIR-TMP       PIC X(32) VALUE SPACES.

       PROCEDURE DIVISION.
       MAIN-PARA.
           PERFORM INIT-FUNCTIONS
           MOVE 0 TO CLI-DEG POS-COUNT EXPR-USED
           MOVE 0.0 TO CLI-ANS
           MOVE SPACES TO EXPR-BUF
           ACCEPT ARG-CNT FROM ARGUMENT-NUMBER
           PERFORM VARYING ARG-I FROM 1 BY 1 UNTIL ARG-I > ARG-CNT
               MOVE ARG-I TO WS-ARGNUM
               DISPLAY WS-ARGNUM UPON ARGUMENT-NUMBER
               ACCEPT ARG-TXT FROM ARGUMENT-VALUE
               MOVE FUNCTION TRIM(ARG-TXT) TO ARG-TRIM
                EVALUATE TRUE
                    WHEN ARG-TRIM = "--deg"
                        MOVE 1 TO CLI-DEG
                    WHEN ARG-TRIM = "--rad"
                        MOVE 0 TO CLI-DEG
                    WHEN ARG-TRIM = "--ans"
                        IF ARG-I >= ARG-CNT
                            MOVE 1 TO ERR-CODE
                            PERFORM PRINT-ERR-STDERR
                            STOP RUN RETURNING 1
                        END-IF
                        ADD 1 TO ARG-I
                        MOVE ARG-I TO WS-ARGNUM
                        DISPLAY WS-ARGNUM UPON ARGUMENT-NUMBER
                        ACCEPT ARG-TXT FROM ARGUMENT-VALUE
                        MOVE FUNCTION TRIM(ARG-TXT) TO ARG-TRIM
                        IF FUNCTION LENGTH(FUNCTION TRIM(ARG-TRIM)) > 512
                            MOVE 1 TO ERR-CODE
                            PERFORM PRINT-ERR-STDERR
                            STOP RUN RETURNING 1
                        END-IF
                        MOVE ARG-TRIM TO NS-BUF
                        MOVE FUNCTION LENGTH(FUNCTION TRIM(ARG-TRIM)) TO NS-LEN
                        PERFORM PARSE-NUMBER
                        IF NS-ERR NOT = 0
                            IF NS-ERR = 4
                                MOVE 4 TO ERR-CODE
                            ELSE
                                MOVE 1 TO ERR-CODE
                            END-IF
                            PERFORM PRINT-ERR-STDERR
                            STOP RUN RETURNING 1
                        END-IF
                        MOVE NS-VAL TO CLI-ANS
                    WHEN ARG-TRIM = "--help" OR ARG-TRIM = "-h"
                        DISPLAY "Usage: calc [--deg] [--rad] [--ans N] <expr>"
                        STOP RUN RETURNING 0
                    WHEN OTHER
                        IF POS-COUNT > 0
                            IF EXPR-USED < 8192
                                ADD 1 TO EXPR-USED
                                MOVE " " TO EXPR-BUF(EXPR-USED:1)
                            END-IF
                        END-IF
                        MOVE FUNCTION LENGTH(FUNCTION TRIM(ARG-TRIM)) TO COPY-LEN
                        IF EXPR-USED + COPY-LEN > 8192
                            COMPUTE COPY-LEN = 8192 - EXPR-USED
                        END-IF
                        IF COPY-LEN > 0
                            MOVE ARG-TRIM(1:COPY-LEN) TO
                                EXPR-BUF(EXPR-USED + 1:COPY-LEN)
                            ADD COPY-LEN TO EXPR-USED
                        END-IF
                        ADD 1 TO POS-COUNT
                END-EVALUATE
           END-PERFORM

           MOVE CLI-DEG TO CUR-DEG
           MOVE CLI-ANS TO CUR-ANS
           IF POS-COUNT = 0
               PERFORM STDIN-LOOP
               STOP RUN RETURNING 0
           END-IF

           MOVE EXPR-BUF TO SCAN-SRC
           MOVE EXPR-USED TO SCAN-LEN
           PERFORM EVALUATE-EXPR
           IF ERR-CODE = 0
               DISPLAY EVAL-RES
               STOP RUN RETURNING 0
           END-IF
           PERFORM PRINT-ERR-STDERR
           STOP RUN RETURNING 1.

       INIT-FUNCTIONS.
           MOVE "sqrt" TO FN-NAME(1)
           MOVE "cbrt" TO FN-NAME(2)
           MOVE "abs"  TO FN-NAME(3)
           MOVE "ln"   TO FN-NAME(4)
           MOVE "log"  TO FN-NAME(5)
           MOVE "log2" TO FN-NAME(6)
           MOVE "exp"  TO FN-NAME(7)
           MOVE "sin"  TO FN-NAME(8)
           MOVE "cos"  TO FN-NAME(9)
           MOVE "tan"  TO FN-NAME(10)
           MOVE "asin" TO FN-NAME(11)
           MOVE "acos" TO FN-NAME(12)
           MOVE "atan" TO FN-NAME(13)
           MOVE "sinh" TO FN-NAME(14)
           MOVE "cosh" TO FN-NAME(15)
           MOVE "tanh" TO FN-NAME(16)
           MOVE "asinh" TO FN-NAME(17)
           MOVE "acosh" TO FN-NAME(18)
           MOVE "atanh" TO FN-NAME(19)
           MOVE "floor" TO FN-NAME(20)
           MOVE "ceil" TO FN-NAME(21)
           MOVE "round" TO FN-NAME(22)
           EXIT PARAGRAPH.

       PRINT-ERR-STDERR.
           EVALUATE ERR-CODE
               WHEN 2 DISPLAY "Error: division by zero" UPON STDERR
               WHEN 3 DISPLAY "Error: domain" UPON STDERR
               WHEN 4 DISPLAY "Error: overflow" UPON STDERR
               WHEN OTHER DISPLAY "Error: syntax" UPON STDERR
           END-EVALUATE
           EXIT PARAGRAPH.

       PRINT-ERR-STDOUT.
           EVALUATE ERR-CODE
               WHEN 2 DISPLAY "Error: division by zero"
               WHEN 3 DISPLAY "Error: domain"
               WHEN 4 DISPLAY "Error: overflow"
               WHEN OTHER DISPLAY "Error: syntax"
           END-EVALUATE
           EXIT PARAGRAPH.

       EVALUATE-EXPR.
           MOVE 0 TO ERR-CODE TK-COUNT
           MOVE 0 TO D-ADD D-MUL D-UN D-POW D-POST D-PRIM
           MOVE 0.0 TO EVAL-RES
           PERFORM TOKENIZE
           IF ERR-CODE NOT = 0
               EXIT PARAGRAPH
           END-IF
           ADD 1 TO TK-COUNT
           MOVE 0 TO TK-KIND(TK-COUNT)
           MOVE 1 TO TK-POS
           IF TK-KIND(1) = 0
               MOVE 1 TO ERR-CODE
               EXIT PARAGRAPH
           END-IF
           PERFORM PARSE-ADD
           IF ERR-CODE = 0
               IF TK-KIND(TK-POS) NOT = 0
                   MOVE 1 TO ERR-CODE
               END-IF
           END-IF
           IF ERR-CODE = 0
               IF R-ADD NOT = R-ADD
                   MOVE 4 TO ERR-CODE
               ELSE IF FUNCTION ABS(R-ADD) > MAX-DOUBLE
                   MOVE 4 TO ERR-CODE
               ELSE
                   MOVE R-ADD TO EVAL-RES
               END-IF
               END-IF
           END-IF
           EXIT PARAGRAPH.

      *> ------------------------------------------------------------------
      *> Tokenizer
      *> ------------------------------------------------------------------
       TOKENIZE.
           MOVE 1 TO S-IDX
           PERFORM UNTIL S-IDX > SCAN-LEN OR ERR-CODE NOT = 0
               MOVE SCAN-SRC(S-IDX:1) TO S-CH
               EVALUATE TRUE
                   WHEN FUNCTION ORD(S-CH) <= 33
                       ADD 1 TO S-IDX
                   WHEN S-CH >= "0" AND S-CH <= "9"
                       PERFORM TOKENIZE-NUMBER
                   WHEN S-CH = "." AND S-IDX < SCAN-LEN
                       AND SCAN-SRC(S-IDX + 1:1) >= "0"
                       AND SCAN-SRC(S-IDX + 1:1) <= "9"
                       PERFORM TOKENIZE-NUMBER
                   WHEN S-CH = "_" OR (S-CH >= "a" AND S-CH <= "z")
                       OR (S-CH >= "A" AND S-CH <= "Z")
                       PERFORM TOKENIZE-IDENT
                   WHEN S-CH = "+" OR S-CH = "-" OR S-CH = "*"
                       OR S-CH = "/" OR S-CH = "^"
                       PERFORM TOKENIZE-OP
                   WHEN S-CH = "("
                       PERFORM ADD-SIMPLE-TOKEN
                       MOVE 4 TO TK-KIND(TK-COUNT)
                       ADD 1 TO S-IDX
                   WHEN S-CH = ")"
                       PERFORM ADD-SIMPLE-TOKEN
                       MOVE 5 TO TK-KIND(TK-COUNT)
                       ADD 1 TO S-IDX
                   WHEN S-CH = "!"
                       PERFORM ADD-SIMPLE-TOKEN
                       MOVE 6 TO TK-KIND(TK-COUNT)
                       ADD 1 TO S-IDX
                   WHEN S-CH = "%"
                       PERFORM ADD-SIMPLE-TOKEN
                       MOVE 7 TO TK-KIND(TK-COUNT)
                       ADD 1 TO S-IDX
                   WHEN OTHER
                       MOVE 1 TO ERR-CODE
               END-EVALUATE
           END-PERFORM
           EXIT PARAGRAPH.

       ADD-SIMPLE-TOKEN.
           IF TK-COUNT >= MAX-TK
               MOVE 1 TO ERR-CODE
               EXIT PARAGRAPH
           END-IF
           ADD 1 TO TK-COUNT
           MOVE 0 TO TK-KIND(TK-COUNT) TK-ERR(TK-COUNT)
           MOVE SPACE TO TK-OP(TK-COUNT)
           MOVE SPACES TO TK-TEXT(TK-COUNT)
           MOVE 0.0 TO TK-NUM(TK-COUNT)
           EXIT PARAGRAPH.

       TOKENIZE-OP.
           PERFORM ADD-SIMPLE-TOKEN
           IF ERR-CODE = 0
               MOVE 3 TO TK-KIND(TK-COUNT)
               MOVE S-CH TO TK-OP(TK-COUNT)
               ADD 1 TO S-IDX
           END-IF
           EXIT PARAGRAPH.

       TOKENIZE-NUMBER.
           MOVE S-IDX TO S-START
           PERFORM UNTIL S-IDX > SCAN-LEN
               IF SCAN-SRC(S-IDX:1) < "0" OR SCAN-SRC(S-IDX:1) > "9"
                   EXIT PERFORM
               END-IF
               ADD 1 TO S-IDX
           END-PERFORM
           IF S-IDX <= SCAN-LEN AND SCAN-SRC(S-IDX:1) = "."
               ADD 1 TO S-IDX
               PERFORM UNTIL S-IDX > SCAN-LEN
                   IF SCAN-SRC(S-IDX:1) < "0" OR SCAN-SRC(S-IDX:1) > "9"
                       EXIT PERFORM
                   END-IF
                   ADD 1 TO S-IDX
               END-PERFORM
           END-IF
           IF S-IDX <= SCAN-LEN
               IF SCAN-SRC(S-IDX:1) = "e" OR SCAN-SRC(S-IDX:1) = "E"
                   COMPUTE S-J = S-IDX + 1
                   IF S-J <= SCAN-LEN
                       IF SCAN-SRC(S-J:1) = "+" OR SCAN-SRC(S-J:1) = "-"
                           ADD 1 TO S-J
                       END-IF
                   END-IF
                   IF S-J <= SCAN-LEN
                       IF SCAN-SRC(S-J:1) >= "0" AND SCAN-SRC(S-J:1) <= "9"
                           COMPUTE S-IDX = S-J + 1
                           PERFORM UNTIL S-IDX > SCAN-LEN
                               IF SCAN-SRC(S-IDX:1) < "0"
                                   OR SCAN-SRC(S-IDX:1) > "9"
                                   EXIT PERFORM
                               END-IF
                               ADD 1 TO S-IDX
                           END-PERFORM
                       END-IF
                   END-IF
               END-IF
           END-IF
           PERFORM ADD-SIMPLE-TOKEN
           IF ERR-CODE NOT = 0
               EXIT PARAGRAPH
           END-IF
           MOVE 1 TO TK-KIND(TK-COUNT)
           COMPUTE NUM-LEN = S-IDX - S-START
           IF NUM-LEN > 512
               MOVE 4 TO TK-ERR(TK-COUNT)
           ELSE
               MOVE SCAN-SRC(S-START:NUM-LEN) TO NS-BUF
               MOVE NUM-LEN TO NS-LEN
               PERFORM PARSE-NUMBER
               MOVE NS-VAL TO TK-NUM(TK-COUNT)
               MOVE NS-ERR TO TK-ERR(TK-COUNT)
           END-IF
           EXIT PARAGRAPH.

       TOKENIZE-IDENT.
           MOVE S-IDX TO S-START
           PERFORM UNTIL S-IDX > SCAN-LEN
               MOVE SCAN-SRC(S-IDX:1) TO S-CH
               IF NOT (S-CH = "_" OR (S-CH >= "a" AND S-CH <= "z")
                   OR (S-CH >= "A" AND S-CH <= "Z")
                   OR (S-CH >= "0" AND S-CH <= "9"))
                   EXIT PERFORM
               END-IF
               ADD 1 TO S-IDX
           END-PERFORM
           PERFORM ADD-SIMPLE-TOKEN
           IF ERR-CODE NOT = 0
               EXIT PARAGRAPH
           END-IF
           MOVE 2 TO TK-KIND(TK-COUNT)
           COMPUTE ID-LEN = S-IDX - S-START
           IF ID-LEN > 32
               MOVE 32 TO COPY-LEN
           ELSE
               MOVE ID-LEN TO COPY-LEN
           END-IF
           MOVE SCAN-SRC(S-START:COPY-LEN) TO TK-TEXT(TK-COUNT)
           EXIT PARAGRAPH.

      *> ------------------------------------------------------------------
      *> Decimal number string -> COMP-2 (supports scientific notation)
      *> ------------------------------------------------------------------
       PARSE-NUMBER.
           MOVE 0 TO NS-ERR NS-DEC-EXP NS-SIG NS-DOT NS-ANY-DIG
           MOVE 0.0 TO NS-MANT
           MOVE 1 TO NS-SIGN NS-P
           IF NS-LEN = 0
               MOVE 1 TO NS-ERR
               EXIT PARAGRAPH
           END-IF
           MOVE NS-BUF(1:1) TO NS-CH
           IF NS-CH = "+"
               ADD 1 TO NS-P
           ELSE IF NS-CH = "-"
               MOVE -1 TO NS-SIGN
               ADD 1 TO NS-P
           END-IF
           END-IF

           PERFORM UNTIL NS-P > NS-LEN
               MOVE NS-BUF(NS-P:1) TO NS-CH
               IF NS-CH = "." AND NS-DOT = 0
                   MOVE 1 TO NS-DOT
                   ADD 1 TO NS-P
               ELSE IF NS-CH >= "0" AND NS-CH <= "9"
                   COMPUTE NS-DIG = FUNCTION ORD(NS-CH) - 49
                   MOVE 1 TO NS-ANY-DIG
                   IF NS-SIG < 17
                       COMPUTE NS-MANT = NS-MANT * 10.0 + NS-DIG
                       ADD 1 TO NS-SIG
                       IF NS-DOT = 1
                           SUBTRACT 1 FROM NS-DEC-EXP
                       END-IF
                   ELSE
                       IF NS-DOT = 0
                           ADD 1 TO NS-DEC-EXP
                       END-IF
                   END-IF
                   ADD 1 TO NS-P
               ELSE
                   EXIT PERFORM
               END-IF
               END-IF
           END-PERFORM

           IF NS-ANY-DIG = 0
               MOVE 1 TO NS-ERR
               EXIT PARAGRAPH
           END-IF

           IF NS-P <= NS-LEN
               MOVE NS-BUF(NS-P:1) TO NS-CH
               IF NS-CH = "e" OR NS-CH = "E"
                   ADD 1 TO NS-P
                   MOVE 1 TO NS-ESIGN
                   MOVE 0 TO NS-EVAL NS-EDIGS
                   IF NS-P <= NS-LEN
                       MOVE NS-BUF(NS-P:1) TO NS-CH
                       IF NS-CH = "+"
                           ADD 1 TO NS-P
                       ELSE IF NS-CH = "-"
                           MOVE -1 TO NS-ESIGN
                           ADD 1 TO NS-P
                       END-IF
                       END-IF
                   END-IF
                   PERFORM UNTIL NS-P > NS-LEN
                       MOVE NS-BUF(NS-P:1) TO NS-CH
                       IF NS-CH < "0" OR NS-CH > "9"
                           EXIT PERFORM
                       END-IF
                       COMPUTE NS-DIG = FUNCTION ORD(NS-CH) - 49
                       IF NS-EVAL < 10000
                           COMPUTE NS-EVAL = NS-EVAL * 10 + NS-DIG
                       END-IF
                       MOVE 1 TO NS-EDIGS
                       ADD 1 TO NS-P
                   END-PERFORM
                   IF NS-EDIGS = 0
                       MOVE 1 TO NS-ERR
                       EXIT PARAGRAPH
                   END-IF
                   COMPUTE NS-DEC-EXP =
                       NS-DEC-EXP + NS-ESIGN * NS-EVAL
               END-IF
           END-IF

           IF NS-P <= NS-LEN
               MOVE 1 TO NS-ERR
               EXIT PARAGRAPH
           END-IF

           IF NS-MANT = 0.0
               MOVE 0.0 TO NS-VAL
               EXIT PARAGRAPH
           END-IF
           IF NS-DEC-EXP > 400
               MOVE 4 TO NS-ERR
               EXIT PARAGRAPH
           END-IF
           IF NS-DEC-EXP > 0
               PERFORM VARYING NS-I FROM 1 BY 1
                   UNTIL NS-I > NS-DEC-EXP OR NS-ERR NOT = 0
                   COMPUTE NS-MANT = NS-MANT * 10.0
                       ON SIZE ERROR MOVE 4 TO NS-ERR
                   END-COMPUTE
               END-PERFORM
           ELSE IF NS-DEC-EXP < -400
               MOVE 0.0 TO NS-MANT
           ELSE IF NS-DEC-EXP < 0
               COMPUTE NS-POS-EXP = 0 - NS-DEC-EXP
               PERFORM VARYING NS-I FROM 1 BY 1
                   UNTIL NS-I > NS-POS-EXP
                   COMPUTE NS-MANT = NS-MANT / 10.0
               END-PERFORM
           END-IF
           END-IF
           END-IF

           IF NS-ERR = 0
               IF NS-MANT NOT = NS-MANT
                   OR FUNCTION ABS(NS-MANT) > MAX-DOUBLE
                   MOVE 4 TO NS-ERR
               ELSE IF NS-SIGN = -1
                   COMPUTE NS-VAL = 0.0 - NS-MANT
               ELSE
                   MOVE NS-MANT TO NS-VAL
               END-IF
               END-IF
           END-IF
           EXIT PARAGRAPH.

      *> ------------------------------------------------------------------
      *> Recursive-descent parser (each rule keeps its accumulator on its own
      *> depth-indexed stack so PERFORM recursion is reentrant)
      *> ------------------------------------------------------------------
       PARSE-ADD.
           IF ERR-CODE NOT = 0
               EXIT PARAGRAPH
           END-IF
           ADD 1 TO D-ADD
           IF D-ADD > MAX-DEPTH
               MOVE 1 TO ERR-CODE
               SUBTRACT 1 FROM D-ADD
               EXIT PARAGRAPH
           END-IF
           PERFORM PARSE-MUL
           IF ERR-CODE = 0
               MOVE R-MUL TO ACC-ADD(D-ADD)
           END-IF
           PERFORM UNTIL ERR-CODE NOT = 0
               IF NOT (TK-KIND(TK-POS) = 3
                   AND (TK-OP(TK-POS) = "+" OR TK-OP(TK-POS) = "-"))
                   EXIT PERFORM
               END-IF
               MOVE TK-OP(TK-POS) TO OPC-ADD(D-ADD)
               ADD 1 TO TK-POS
               PERFORM PARSE-MUL
               IF ERR-CODE = 0
                   IF OPC-ADD(D-ADD) = "+"
                       COMPUTE ACC-ADD(D-ADD) =
                           ACC-ADD(D-ADD) + R-MUL
                           ON SIZE ERROR MOVE 4 TO ERR-CODE
                       END-COMPUTE
                   ELSE
                       COMPUTE ACC-ADD(D-ADD) =
                           ACC-ADD(D-ADD) - R-MUL
                           ON SIZE ERROR MOVE 4 TO ERR-CODE
                       END-COMPUTE
                   END-IF
               END-IF
           END-PERFORM
           IF ERR-CODE = 0
               MOVE ACC-ADD(D-ADD) TO R-ADD
           END-IF
           SUBTRACT 1 FROM D-ADD
           EXIT PARAGRAPH.

       PARSE-MUL.
           IF ERR-CODE NOT = 0
               EXIT PARAGRAPH
           END-IF
           ADD 1 TO D-MUL
           IF D-MUL > MAX-DEPTH
               MOVE 1 TO ERR-CODE
               SUBTRACT 1 FROM D-MUL
               EXIT PARAGRAPH
           END-IF
           PERFORM PARSE-UNARY
           IF ERR-CODE = 0
               MOVE R-UN TO ACC-MUL(D-MUL)
           END-IF
           PERFORM UNTIL ERR-CODE NOT = 0
               IF TK-KIND(TK-POS) = 3
                   AND (TK-OP(TK-POS) = "*" OR TK-OP(TK-POS) = "/")
                   MOVE TK-OP(TK-POS) TO OPC-MUL(D-MUL)
                   ADD 1 TO TK-POS
                   PERFORM PARSE-UNARY
                   IF ERR-CODE = 0
                       IF OPC-MUL(D-MUL) = "*"
                           COMPUTE ACC-MUL(D-MUL) =
                               ACC-MUL(D-MUL) * R-UN
                               ON SIZE ERROR MOVE 4 TO ERR-CODE
                           END-COMPUTE
                       ELSE
                           IF R-UN = 0.0
                               MOVE 2 TO ERR-CODE
                           ELSE
                               COMPUTE ACC-MUL(D-MUL) =
                                   ACC-MUL(D-MUL) / R-UN
                                   ON SIZE ERROR MOVE 4 TO ERR-CODE
                               END-COMPUTE
                           END-IF
                       END-IF
                   END-IF
               ELSE IF TK-KIND(TK-POS) = 2
                   AND TK-TEXT(TK-POS) = "mod"
                   ADD 1 TO TK-POS
                   PERFORM PARSE-UNARY
                   IF ERR-CODE = 0
                       IF R-UN = 0.0
                           MOVE 2 TO ERR-CODE
                       ELSE
                           COMPUTE ACC-MUL(D-MUL) =
                               FUNCTION REM(ACC-MUL(D-MUL), R-UN)
                               ON SIZE ERROR MOVE 4 TO ERR-CODE
                           END-COMPUTE
                       END-IF
                   END-IF
               ELSE IF TK-KIND(TK-POS) = 4
                   OR (TK-KIND(TK-POS) = 2 AND TK-TEXT(TK-POS) NOT = "mod")
                   PERFORM PARSE-UNARY
                   IF ERR-CODE = 0
                       COMPUTE ACC-MUL(D-MUL) =
                           ACC-MUL(D-MUL) * R-UN
                           ON SIZE ERROR MOVE 4 TO ERR-CODE
                       END-COMPUTE
                   END-IF
               ELSE
                   EXIT PERFORM
               END-IF
               END-IF
               END-IF
           END-PERFORM
           IF ERR-CODE = 0
               MOVE ACC-MUL(D-MUL) TO R-MUL
           END-IF
           SUBTRACT 1 FROM D-MUL
           EXIT PARAGRAPH.

       PARSE-UNARY.
           IF ERR-CODE NOT = 0
               EXIT PARAGRAPH
           END-IF
           ADD 1 TO D-UN
           IF D-UN > MAX-DEPTH
               MOVE 1 TO ERR-CODE
               SUBTRACT 1 FROM D-UN
               EXIT PARAGRAPH
           END-IF
           MOVE "+" TO SIGN-UN(D-UN)
           IF TK-KIND(TK-POS) = 3
               AND (TK-OP(TK-POS) = "+" OR TK-OP(TK-POS) = "-")
               MOVE TK-OP(TK-POS) TO SIGN-UN(D-UN)
               ADD 1 TO TK-POS
               PERFORM PARSE-UNARY
               IF ERR-CODE = 0
                   IF SIGN-UN(D-UN) = "-"
                       COMPUTE R-UN = 0.0 - R-UN
                   END-IF
               END-IF
           ELSE
               PERFORM PARSE-POWER
               IF ERR-CODE = 0
                   MOVE R-POW TO R-UN
               END-IF
           END-IF
           SUBTRACT 1 FROM D-UN
           EXIT PARAGRAPH.

       PARSE-POWER.
           IF ERR-CODE NOT = 0
               EXIT PARAGRAPH
           END-IF
           ADD 1 TO D-POW
           IF D-POW > MAX-DEPTH
               MOVE 1 TO ERR-CODE
               SUBTRACT 1 FROM D-POW
               EXIT PARAGRAPH
           END-IF
           PERFORM PARSE-POSTFIX
           IF ERR-CODE = 0
               MOVE R-POST TO BASE-POW(D-POW)
           END-IF
           IF ERR-CODE = 0 AND TK-KIND(TK-POS) = 3
               AND TK-OP(TK-POS) = "^"
               ADD 1 TO TK-POS
               PERFORM PARSE-UNARY
               IF ERR-CODE = 0
                   MOVE BASE-POW(D-POW) TO PW-B
                   MOVE R-UN TO PW-E
                   PERFORM CALC-POWER
                   IF ERR-CODE = 0
                       MOVE PW-R TO R-POW
                   END-IF
               END-IF
           ELSE IF ERR-CODE = 0
               MOVE BASE-POW(D-POW) TO R-POW
           END-IF
           END-IF
           SUBTRACT 1 FROM D-POW
           EXIT PARAGRAPH.

       CALC-POWER.
           IF PW-E = 0.0
               MOVE 1.0 TO PW-R
               EXIT PARAGRAPH
           END-IF
           IF PW-B = 0.0
               IF PW-E < 0.0
                   MOVE 3 TO ERR-CODE
               ELSE
                   MOVE 0.0 TO PW-R
               END-IF
               EXIT PARAGRAPH
           END-IF
           IF PW-B < 0.0
               COMPUTE PW-TMP = FUNCTION INTEGER(PW-E)
               IF PW-TMP NOT = PW-E
                   MOVE 3 TO ERR-CODE
                   EXIT PARAGRAPH
               END-IF
           END-IF
           COMPUTE PW-R = PW-B ** PW-E
               ON SIZE ERROR MOVE 4 TO ERR-CODE
           END-COMPUTE
           IF ERR-CODE = 0
               IF PW-R NOT = PW-R OR FUNCTION ABS(PW-R) > MAX-DOUBLE
                   MOVE 4 TO ERR-CODE
               END-IF
           END-IF
           EXIT PARAGRAPH.

       PARSE-POSTFIX.
           IF ERR-CODE NOT = 0
               EXIT PARAGRAPH
           END-IF
           ADD 1 TO D-POST
           IF D-POST > MAX-DEPTH
               MOVE 1 TO ERR-CODE
               SUBTRACT 1 FROM D-POST
               EXIT PARAGRAPH
           END-IF
           PERFORM PARSE-PRIMARY
           IF ERR-CODE = 0
               MOVE R-PRIM TO ACC-POST(D-POST)
           END-IF
           PERFORM UNTIL ERR-CODE NOT = 0
               IF TK-KIND(TK-POS) = 6
                   ADD 1 TO TK-POS
                   MOVE ACC-POST(D-POST) TO FC-X
                   PERFORM CALC-FACT
                   IF ERR-CODE = 0
                       MOVE FC-R TO ACC-POST(D-POST)
                   END-IF
               ELSE IF TK-KIND(TK-POS) = 7
                   ADD 1 TO TK-POS
                   COMPUTE ACC-POST(D-POST) =
                       ACC-POST(D-POST) / 100.0
               ELSE
                   EXIT PERFORM
               END-IF
               END-IF
           END-PERFORM
           IF ERR-CODE = 0
               MOVE ACC-POST(D-POST) TO R-POST
           END-IF
           SUBTRACT 1 FROM D-POST
           EXIT PARAGRAPH.

       CALC-FACT.
           IF FC-X < 0.0
               MOVE 3 TO ERR-CODE
               EXIT PARAGRAPH
           END-IF
           COMPUTE FC-TMP = FUNCTION INTEGER(FC-X)
           IF FC-X NOT = FC-TMP
               MOVE 3 TO ERR-CODE
               EXIT PARAGRAPH
           END-IF
           IF FC-X > 170.0
               MOVE 4 TO ERR-CODE
               EXIT PARAGRAPH
           END-IF
           MOVE 1.0 TO FC-R
           MOVE FC-X TO FC-N
           PERFORM VARYING FC-I FROM 2 BY 1 UNTIL FC-I > FC-N
               COMPUTE FC-R = FC-R * FC-I
                   ON SIZE ERROR MOVE 4 TO ERR-CODE
               END-COMPUTE
               IF ERR-CODE NOT = 0
                   EXIT PERFORM
               END-IF
           END-PERFORM
           EXIT PARAGRAPH.

       PARSE-PRIMARY.
           IF ERR-CODE NOT = 0
               EXIT PARAGRAPH
           END-IF
           ADD 1 TO D-PRIM
           IF D-PRIM > MAX-DEPTH
               MOVE 1 TO ERR-CODE
               SUBTRACT 1 FROM D-PRIM
               EXIT PARAGRAPH
           END-IF
           IF TK-KIND(TK-POS) = 1
               IF TK-ERR(TK-POS) NOT = 0
                   MOVE TK-ERR(TK-POS) TO ERR-CODE
               ELSE
                   MOVE TK-NUM(TK-POS) TO R-PRIM
               END-IF
               ADD 1 TO TK-POS
           ELSE IF TK-KIND(TK-POS) = 4
               ADD 1 TO TK-POS
               PERFORM PARSE-ADD
               IF ERR-CODE = 0
                   IF TK-KIND(TK-POS) NOT = 5
                       MOVE 1 TO ERR-CODE
                   ELSE
                       ADD 1 TO TK-POS
                       MOVE R-ADD TO R-PRIM
                   END-IF
               END-IF
           ELSE IF TK-KIND(TK-POS) = 2
               PERFORM PARSE-IDENT-PRIMARY
           ELSE
               MOVE 1 TO ERR-CODE
           END-IF
           END-IF
           END-IF
           SUBTRACT 1 FROM D-PRIM
           EXIT PARAGRAPH.

       PARSE-IDENT-PRIMARY.
           IF TK-TEXT(TK-POS) = "ans"
               ADD 1 TO TK-POS
               MOVE CUR-ANS TO R-PRIM
               EXIT PARAGRAPH
           END-IF
           IF TK-TEXT(TK-POS) = "pi"
               ADD 1 TO TK-POS
               MOVE PI-VAL TO R-PRIM
               EXIT PARAGRAPH
           END-IF
           IF TK-TEXT(TK-POS) = "e"
               ADD 1 TO TK-POS
               MOVE E-VAL TO R-PRIM
               EXIT PARAGRAPH
           END-IF
           IF TK-TEXT(TK-POS) = "tau"
               ADD 1 TO TK-POS
               MOVE TAU-VAL TO R-PRIM
               EXIT PARAGRAPH
           END-IF
           IF TK-TEXT(TK-POS) = "phi"
               ADD 1 TO TK-POS
               MOVE PHI-VAL TO R-PRIM
               EXIT PARAGRAPH
           END-IF
           MOVE 0 TO FN-ID
           PERFORM VARYING FN-I FROM 1 BY 1 UNTIL FN-I > 22
               IF FN-NAME(FN-I) = TK-TEXT(TK-POS)
                   MOVE FN-I TO FN-ID
                   EXIT PERFORM
               END-IF
           END-PERFORM
           IF FN-ID = 0
               MOVE 1 TO ERR-CODE
               EXIT PARAGRAPH
           END-IF
           MOVE FN-ID TO FNID-STK(D-PRIM)
           ADD 1 TO TK-POS
           IF TK-KIND(TK-POS) NOT = 4
               MOVE 1 TO ERR-CODE
               EXIT PARAGRAPH
           END-IF
           ADD 1 TO TK-POS
           PERFORM PARSE-ADD
           IF ERR-CODE NOT = 0
               EXIT PARAGRAPH
           END-IF
           IF TK-KIND(TK-POS) NOT = 5
               MOVE 1 TO ERR-CODE
               EXIT PARAGRAPH
           END-IF
           ADD 1 TO TK-POS
           MOVE R-ADD TO FN-ARG
           MOVE FNID-STK(D-PRIM) TO FN-ID
           PERFORM EVAL-FUNCTION
           IF ERR-CODE = 0
               MOVE FN-RES TO R-PRIM
           END-IF
           EXIT PARAGRAPH.

      *> ------------------------------------------------------------------
      *> Function evaluation (22 one-argument functions)
      *> ------------------------------------------------------------------
       EVAL-FUNCTION.
           EVALUATE FN-ID
               WHEN 1
                   IF FN-ARG < 0.0
                       MOVE 3 TO ERR-CODE
                   ELSE
                       COMPUTE FN-RES = FUNCTION SQRT(FN-ARG)
                           ON SIZE ERROR MOVE 4 TO ERR-CODE
                       END-COMPUTE
                   END-IF
               WHEN 2
                   IF FN-ARG < 0.0
                       COMPUTE FN-RES = (-FN-ARG) ** 0.33333333333333333333
                           ON SIZE ERROR MOVE 4 TO ERR-CODE
                       END-COMPUTE
                       IF ERR-CODE = 0
                           COMPUTE FN-RES = 0.0 - FN-RES
                       END-IF
                   ELSE
                       COMPUTE FN-RES = FN-ARG ** 0.33333333333333333333
                           ON SIZE ERROR MOVE 4 TO ERR-CODE
                       END-COMPUTE
                   END-IF
               WHEN 3
                   COMPUTE FN-RES = FUNCTION ABS(FN-ARG)
               WHEN 4
                   IF FN-ARG <= 0.0
                       MOVE 3 TO ERR-CODE
                   ELSE
                       COMPUTE FN-RES = FUNCTION LOG(FN-ARG)
                           ON SIZE ERROR MOVE 4 TO ERR-CODE
                       END-COMPUTE
                   END-IF
               WHEN 5
                   IF FN-ARG <= 0.0
                       MOVE 3 TO ERR-CODE
                   ELSE
                       COMPUTE FN-RES = FUNCTION LOG10(FN-ARG)
                           ON SIZE ERROR MOVE 4 TO ERR-CODE
                       END-COMPUTE
                   END-IF
               WHEN 6
                   IF FN-ARG <= 0.0
                       MOVE 3 TO ERR-CODE
                   ELSE
                       COMPUTE FN-RES = FUNCTION LOG(FN-ARG) / LN2-VAL
                           ON SIZE ERROR MOVE 4 TO ERR-CODE
                       END-COMPUTE
                   END-IF
               WHEN 7
                   COMPUTE FN-RES = FUNCTION EXP(FN-ARG)
                       ON SIZE ERROR MOVE 4 TO ERR-CODE
                   END-COMPUTE
               WHEN 8
                   COMPUTE FN-TMP = FN-ARG
                   IF CUR-DEG = 1
                       COMPUTE FN-TMP = (FN-ARG * PI-VAL) / 180.0
                   END-IF
                   COMPUTE FN-RES = FUNCTION SIN(FN-TMP)
                       ON SIZE ERROR MOVE 4 TO ERR-CODE
                   END-COMPUTE
               WHEN 9
                   COMPUTE FN-TMP = FN-ARG
                   IF CUR-DEG = 1
                       COMPUTE FN-TMP = (FN-ARG * PI-VAL) / 180.0
                   END-IF
                   COMPUTE FN-RES = FUNCTION COS(FN-TMP)
                       ON SIZE ERROR MOVE 4 TO ERR-CODE
                   END-COMPUTE
               WHEN 10
                   COMPUTE FN-TMP = FN-ARG
                   IF CUR-DEG = 1
                       COMPUTE FN-TMP = (FN-ARG * PI-VAL) / 180.0
                   END-IF
                   COMPUTE FN-RES = FUNCTION TAN(FN-TMP)
                       ON SIZE ERROR MOVE 4 TO ERR-CODE
                   END-COMPUTE
               WHEN 11
                   IF FN-ARG < -1.0 OR FN-ARG > 1.0
                       MOVE 3 TO ERR-CODE
                   ELSE
                       COMPUTE FN-RES = FUNCTION ASIN(FN-ARG)
                           ON SIZE ERROR MOVE 4 TO ERR-CODE
                       END-COMPUTE
                       IF ERR-CODE = 0 AND CUR-DEG = 1
                           COMPUTE FN-RES = (FN-RES * 180.0) / PI-VAL
                       END-IF
                   END-IF
               WHEN 12
                   IF FN-ARG < -1.0 OR FN-ARG > 1.0
                       MOVE 3 TO ERR-CODE
                   ELSE
                       COMPUTE FN-RES = FUNCTION ACOS(FN-ARG)
                           ON SIZE ERROR MOVE 4 TO ERR-CODE
                       END-COMPUTE
                       IF ERR-CODE = 0 AND CUR-DEG = 1
                           COMPUTE FN-RES = (FN-RES * 180.0) / PI-VAL
                       END-IF
                   END-IF
               WHEN 13
                   COMPUTE FN-RES = FUNCTION ATAN(FN-ARG)
                       ON SIZE ERROR MOVE 4 TO ERR-CODE
                   END-COMPUTE
                   IF ERR-CODE = 0 AND CUR-DEG = 1
                       COMPUTE FN-RES = (FN-RES * 180.0) / PI-VAL
                   END-IF
               WHEN 14
                   IF FN-ARG > 710.0 OR FN-ARG < -710.0
                       MOVE 4 TO ERR-CODE
                   ELSE
                       COMPUTE FN-RES =
                           (FUNCTION EXP(FN-ARG) - FUNCTION EXP(0.0 - FN-ARG))
                           / 2.0
                           ON SIZE ERROR MOVE 4 TO ERR-CODE
                       END-COMPUTE
                   END-IF
               WHEN 15
                   IF FN-ARG > 710.0 OR FN-ARG < -710.0
                       MOVE 4 TO ERR-CODE
                   ELSE
                       COMPUTE FN-RES =
                           (FUNCTION EXP(FN-ARG) + FUNCTION EXP(0.0 - FN-ARG))
                           / 2.0
                           ON SIZE ERROR MOVE 4 TO ERR-CODE
                       END-COMPUTE
                   END-IF
               WHEN 16
                   IF FN-ARG > 20.0
                       MOVE 1.0 TO FN-RES
                   ELSE IF FN-ARG < -20.0
                       MOVE -1.0 TO FN-RES
                   ELSE
                       COMPUTE FN-RES =
                           (FUNCTION EXP(FN-ARG) - FUNCTION EXP(0.0 - FN-ARG))
                           / (FUNCTION EXP(FN-ARG) + FUNCTION EXP(0.0 - FN-ARG))
                           ON SIZE ERROR MOVE 4 TO ERR-CODE
                       END-COMPUTE
                   END-IF
                   END-IF
               WHEN 17
                   IF FN-ARG = 0.0
                       MOVE 0.0 TO FN-RES
                   ELSE IF FN-ARG < 0.0
                       COMPUTE FN-TMP = 0.0 - FN-ARG
                       COMPUTE FN-RES =
                           0.0 - FUNCTION LOG(FN-TMP + FUNCTION SQRT(FN-TMP * FN-TMP + 1.0))
                           ON SIZE ERROR MOVE 4 TO ERR-CODE
                       END-COMPUTE
                   ELSE
                       COMPUTE FN-RES =
                           FUNCTION LOG(FN-ARG + FUNCTION SQRT(FN-ARG * FN-ARG + 1.0))
                           ON SIZE ERROR MOVE 4 TO ERR-CODE
                       END-COMPUTE
                   END-IF
                   END-IF
               WHEN 18
                   IF FN-ARG < 1.0
                       MOVE 3 TO ERR-CODE
                   ELSE
                       COMPUTE FN-RES =
                           2.0 * FUNCTION LOG(
                               FUNCTION SQRT((FN-ARG + 1.0) / 2.0)
                               + FUNCTION SQRT((FN-ARG - 1.0) / 2.0))
                           ON SIZE ERROR MOVE 4 TO ERR-CODE
                       END-COMPUTE
                   END-IF
               WHEN 19
                   IF FN-ARG <= -1.0 OR FN-ARG >= 1.0
                       MOVE 3 TO ERR-CODE
                   ELSE
                       COMPUTE FN-RES =
                           FUNCTION LOG((1.0 + FN-ARG) / (1.0 - FN-ARG)) / 2.0
                   END-IF
               WHEN 20
                   COMPUTE FN-RES = FUNCTION INTEGER(FN-ARG)
               WHEN 21
                   COMPUTE FN-RES = 0.0 - FUNCTION INTEGER(0.0 - FN-ARG)
               WHEN 22
                   IF FN-ARG >= 0.0
                       COMPUTE FN-RES = FUNCTION INTEGER(FN-ARG + 0.5)
                   ELSE
                       COMPUTE FN-RES = 0.0 - FUNCTION INTEGER(0.5 - FN-ARG)
                   END-IF
               WHEN OTHER
                   MOVE 1 TO ERR-CODE
           END-EVALUATE
           IF ERR-CODE = 0
               IF FN-RES NOT = FN-RES OR FUNCTION ABS(FN-RES) > MAX-DOUBLE
                   MOVE 4 TO ERR-CODE
               END-IF
           END-IF
           EXIT PARAGRAPH.

      *> ------------------------------------------------------------------
      *> Stdin batch / interactive mode (line reader via C getchar)
      *> ------------------------------------------------------------------
       STDIN-LOOP.
           PERFORM UNTIL 1 = 0
               MOVE SPACES TO IN-BUF
               MOVE 0 TO IN-LEN IN-EOF
               PERFORM UNTIL 1 = 0
                   CALL STATIC "getchar" RETURNING IN-CHAR
                   IF IN-CHAR = -1
                       MOVE 1 TO IN-EOF
                       EXIT PERFORM
                   END-IF
                   IF IN-CHAR = 10
                       EXIT PERFORM
                   END-IF
                   IF IN-CHAR NOT = 13 AND IN-LEN < 8192
                       ADD 1 TO IN-LEN
                       COMPUTE IN-CODE = IN-CHAR + 1
                       MOVE FUNCTION CHAR(IN-CODE) TO IN-BUF(IN-LEN:1)
                   END-IF
               END-PERFORM

               MOVE 1 TO IN-POS
               PERFORM UNTIL IN-POS > IN-LEN
                   IF FUNCTION ORD(IN-BUF(IN-POS:1)) <= 33
                       ADD 1 TO IN-POS
                   ELSE
                       EXIT PERFORM
                   END-IF
               END-PERFORM
               MOVE IN-LEN TO IN-END
               PERFORM UNTIL IN-END < IN-POS
                   IF FUNCTION ORD(IN-BUF(IN-END:1)) <= 33
                       SUBTRACT 1 FROM IN-END
                   ELSE
                       EXIT PERFORM
                   END-IF
               END-PERFORM

               IF IN-END < IN-POS
                   EXIT PARAGRAPH
               END-IF

               IF IN-BUF(IN-POS:1) = "#"
                   PERFORM HANDLE-DIRECTIVE
               ELSE
                   COMPUTE COPY-LEN = IN-END - IN-POS + 1
                   MOVE IN-BUF(IN-POS:COPY-LEN) TO SCAN-SRC
                   MOVE COPY-LEN TO SCAN-LEN
                   PERFORM EVALUATE-EXPR
                   IF ERR-CODE = 0
                       DISPLAY EVAL-RES
                       MOVE EVAL-RES TO CUR-ANS
                   ELSE
                       PERFORM PRINT-ERR-STDOUT
                   END-IF
               END-IF

               IF IN-EOF = 1
                   EXIT PARAGRAPH
               END-IF
           END-PERFORM
           EXIT PARAGRAPH.

       HANDLE-DIRECTIVE.
           MOVE IN-POS TO DIR-POS
           PERFORM UNTIL DIR-POS > IN-END
               IF FUNCTION ORD(IN-BUF(DIR-POS:1)) <= 33
                   EXIT PERFORM
               END-IF
               ADD 1 TO DIR-POS
           END-PERFORM
           COMPUTE DIR-LEN = DIR-POS - IN-POS
           MOVE SPACES TO DIR-STR
           IF DIR-LEN > 32
               MOVE 32 TO COPY-LEN
           ELSE
               MOVE DIR-LEN TO COPY-LEN
           END-IF
           MOVE IN-BUF(IN-POS:COPY-LEN) TO DIR-TMP
           MOVE FUNCTION LOWER-CASE(DIR-TMP(1:COPY-LEN)) TO DIR-STR

           IF DIR-STR = "#deg"
               MOVE 1 TO CUR-DEG
           ELSE IF DIR-STR = "#rad"
               MOVE 0 TO CUR-DEG
           ELSE IF DIR-STR = "#ans"
               MOVE DIR-POS TO IN-P
               PERFORM UNTIL IN-P > IN-END
                   IF FUNCTION ORD(IN-BUF(IN-P:1)) <= 33
                       ADD 1 TO IN-P
                   ELSE
                       EXIT PERFORM
                   END-IF
               END-PERFORM
               IF IN-P <= IN-END
                   COMPUTE COPY-LEN = IN-END - IN-P + 1
                   IF COPY-LEN <= 512
                       MOVE IN-BUF(IN-P:COPY-LEN) TO NS-BUF
                       MOVE COPY-LEN TO NS-LEN
                       PERFORM PARSE-NUMBER
                       IF NS-ERR = 0
                           MOVE NS-VAL TO CUR-ANS
                       END-IF
                   END-IF
               END-IF
           END-IF
           END-IF
           END-IF
           EXIT PARAGRAPH.
