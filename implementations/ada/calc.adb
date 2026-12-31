with Ada.Command_Line;
with Ada.Numerics.Long_Elementary_Functions;
with Ada.Strings;
with Ada.Strings.Fixed;
with Ada.Strings.Unbounded;
with Ada.Text_IO;

procedure Calc is
   package LEF renames Ada.Numerics.Long_Elementary_Functions;
   package SU renames Ada.Strings.Unbounded;
   package CL renames Ada.Command_Line;
   package TIO renames Ada.Text_IO;
   use type SU.Unbounded_String;

   Pi_Value  : constant Long_Float := 3.14159265358979323846264338327950288;
   E_Value   : constant Long_Float := 2.71828182845904523536028747135266250;
   Tau_Value : constant Long_Float := 2.0 * Pi_Value;
   Phi_Value : constant Long_Float := (1.0 + LEF.Sqrt (5.0)) / 2.0;

   Calc_Error : exception;
   Error_Kind : SU.Unbounded_String := SU.To_Unbounded_String ("syntax");

   procedure Fail (Kind : String) is
   begin
      SU.Set_Unbounded_String (Error_Kind, Kind);
      raise Calc_Error;
   end Fail;

   function Is_Finite (X : Long_Float) return Boolean is
   begin
      return X = X and then X <= Long_Float'Last and then X >= Long_Float'First;
   end Is_Finite;

   function Finite (X : Long_Float) return Long_Float is
   begin
      if not Is_Finite (X) then
         Fail ("overflow");
      end if;
      return X;
   exception
      when Calc_Error =>
         raise;
      when Constraint_Error =>
         Fail ("overflow");
         return 0.0;
   end Finite;

   function Safe_Add (A, B : Long_Float) return Long_Float is
   begin
      return Finite (A + B);
   exception
      when Calc_Error => raise;
      when Constraint_Error => Fail ("overflow"); return 0.0;
   end Safe_Add;

   function Safe_Sub (A, B : Long_Float) return Long_Float is
   begin
      return Finite (A - B);
   exception
      when Calc_Error => raise;
      when Constraint_Error => Fail ("overflow"); return 0.0;
   end Safe_Sub;

   function Safe_Mul (A, B : Long_Float) return Long_Float is
   begin
      return Finite (A * B);
   exception
      when Calc_Error => raise;
      when Constraint_Error => Fail ("overflow"); return 0.0;
   end Safe_Mul;

   function Safe_Div (A, B : Long_Float) return Long_Float is
   begin
      if B = 0.0 then
         Fail ("division by zero");
      end if;
      return Finite (A / B);
   exception
      when Calc_Error => raise;
      when Constraint_Error => Fail ("division by zero"); return 0.0;
   end Safe_Div;

   function Fmod (A, B : Long_Float) return Long_Float is
      Q : Long_Float;
   begin
      if B = 0.0 then
         Fail ("division by zero");
      end if;
      Q := Long_Float'Truncation (A / B);
      return Finite (A - Q * B);
   exception
      when Calc_Error => raise;
      when Constraint_Error => Fail ("domain"); return 0.0;
   end Fmod;

   function Is_Integer_Value (X : Long_Float) return Boolean is
   begin
      return Is_Finite (X) and then Long_Float'Floor (X) = X;
   end Is_Integer_Value;

   function Power (Base, Exponent : Long_Float) return Long_Float is
      Result  : Long_Float := 1.0;
      Factor  : Long_Float := abs Base;
      E_Rem   : Long_Float;
      Half    : Long_Float;
      Neg_Res : Boolean := False;
      Res     : Long_Float;
   begin
      if Exponent = 0.0 then
         return 1.0;
      end if;
      if Base = 0.0 then
         if Exponent < 0.0 then
            Fail ("domain");
         end if;
         return 0.0;
      end if;

      if Is_Integer_Value (Exponent) then
         if Base < 0.0 then
            Neg_Res := (Exponent - 2.0 * Long_Float'Floor (Exponent / 2.0)) /= 0.0;
         end if;
         if Exponent < 0.0 then
            Factor := 1.0 / Factor;
            E_Rem  := -Exponent;
         else
            E_Rem  := Exponent;
         end if;
         begin
            while E_Rem >= 1.0 loop
               Half := Long_Float'Floor (E_Rem / 2.0);
               if E_Rem - 2.0 * Half = 1.0 then
                  Result := Result * Factor;
                  if not Is_Finite (Result) then
                     Fail ("overflow");
                  end if;
               end if;
               E_Rem := Half;
               if E_Rem >= 1.0 then
                  Factor := Factor * Factor;
                  if not Is_Finite (Factor) then
                     Fail ("overflow");
                  end if;
               end if;
            end loop;
         exception
            when Calc_Error => raise;
            when Constraint_Error => Fail ("overflow");
         end;
         if Neg_Res then
            return -Result;
         else
            return Result;
         end if;
      end if;

      if Base < 0.0 then
         Fail ("domain");
      end if;

      begin
         Res := LEF.Exp (Exponent * LEF.Log (Base));
      exception
         when Ada.Numerics.Argument_Error =>
            Fail ("domain");
         when Constraint_Error =>
            Fail ("overflow");
      end;
      return Finite (Res);
   end Power;

   function Factorial (X : Long_Float) return Long_Float is
      Result : Long_Float := 1.0;
   begin
      if not Is_Finite (X) then
         Fail ("overflow");
      end if;
      if X < 0.0 or else Long_Float'Floor (X) /= X then
         Fail ("domain");
      end if;
      if X > 170.0 then
         Fail ("overflow");
      end if;
      for I in 2 .. Integer (X) loop
         Result := Result * Long_Float (I);
      end loop;
      return Finite (Result);
   end Factorial;

   function Cbrt (X : Long_Float) return Long_Float is
      Y    : Long_Float;
      AX   : constant Long_Float := abs X;
   begin
      if X = 0.0 then
         return 0.0;
      end if;
      Y := LEF.Exp (LEF.Log (AX) / 3.0);
      for I in 1 .. 3 loop
         Y := (2.0 * Y + AX / (Y * Y)) / 3.0;
      end loop;
      if X < 0.0 then
         return -Y;
      else
         return Y;
      end if;
   end Cbrt;

   function Is_Function_Name (Name : String) return Boolean is
   begin
      return Name = "sqrt" or Name = "cbrt" or Name = "abs" or
             Name = "ln" or Name = "log" or Name = "log2" or Name = "exp" or
             Name = "sin" or Name = "cos" or Name = "tan" or
             Name = "asin" or Name = "acos" or Name = "atan" or
             Name = "sinh" or Name = "cosh" or Name = "tanh" or
             Name = "asinh" or Name = "acosh" or Name = "atanh" or
             Name = "floor" or Name = "ceil" or Name = "round";
   end Is_Function_Name;

   function Call_Function (Name : String; X : Long_Float; Deg : Boolean) return Long_Float is
      use LEF;
      R      : Long_Float;
      Rad    : Long_Float;
      To_Deg : constant Long_Float := 180.0 / Pi_Value;
      To_Rad : constant Long_Float := Pi_Value / 180.0;
   begin
      if Name = "sqrt" then
         if X < 0.0 then Fail ("domain"); end if;
         return Finite (Sqrt (X));
      elsif Name = "cbrt" then
         return Finite (Cbrt (X));
      elsif Name = "abs" then
         return Finite (abs X);
      elsif Name = "ln" then
         if X <= 0.0 then Fail ("domain"); end if;
         return Finite (Log (X));
      elsif Name = "log" then
         if X <= 0.0 then Fail ("domain"); end if;
         return Finite (Log (X, 10.0));
      elsif Name = "log2" then
         if X <= 0.0 then Fail ("domain"); end if;
         return Finite (Log (X, 2.0));
      elsif Name = "exp" then
         return Finite (Exp (X));
      elsif Name = "sin" then
         Rad := (if Deg then X * To_Rad else X);
         return Finite (Sin (Rad));
      elsif Name = "cos" then
         Rad := (if Deg then X * To_Rad else X);
         return Finite (Cos (Rad));
      elsif Name = "tan" then
         Rad := (if Deg then X * To_Rad else X);
         return Finite (Tan (Rad));
      elsif Name = "asin" then
         if X < -1.0 or X > 1.0 then Fail ("domain"); end if;
         R := Arcsin (X);
         return Finite (if Deg then R * To_Deg else R);
      elsif Name = "acos" then
         if X < -1.0 or X > 1.0 then Fail ("domain"); end if;
         R := Arccos (X);
         return Finite (if Deg then R * To_Deg else R);
      elsif Name = "atan" then
         R := Arctan (X);
         return Finite (if Deg then R * To_Deg else R);
      elsif Name = "sinh" then
         return Finite (Sinh (X));
      elsif Name = "cosh" then
         return Finite (Cosh (X));
      elsif Name = "tanh" then
         return Finite (Tanh (X));
      elsif Name = "asinh" then
         return Finite (Arcsinh (X));
      elsif Name = "acosh" then
         if X < 1.0 then Fail ("domain"); end if;
         return Finite (Arccosh (X));
      elsif Name = "atanh" then
         if X <= -1.0 or X >= 1.0 then Fail ("domain"); end if;
         return Finite (Arctanh (X));
      elsif Name = "floor" then
         return Finite (Long_Float'Floor (X));
      elsif Name = "ceil" then
         return Finite (Long_Float'Ceiling (X));
      elsif Name = "round" then
         return Finite (Long_Float'Rounding (X));
      end if;
      Fail ("syntax");
      return 0.0;
   exception
      when Calc_Error =>
         raise;
      when Ada.Numerics.Argument_Error =>
         Fail ("domain");
         return 0.0;
      when Constraint_Error =>
         Fail ("domain");
         return 0.0;
   end Call_Function;

   --  -----------------------------------------------------------------------
   --  Tokenizer and recursive-descent parser
   --  -----------------------------------------------------------------------

   type Token_Kind is
     (Tok_Number, Tok_Ident, Tok_Op, Tok_LParen, Tok_RParen,
      Tok_Bang, Tok_Percent, Tok_EOF);

   type Token is record
      Kind : Token_Kind;
      Text : SU.Unbounded_String;
   end record;

   function Is_Digit (C : Character) return Boolean is
     (C in '0' .. '9');

   function Is_Alpha (C : Character) return Boolean is
     (C in 'A' .. 'Z' or C in 'a' .. 'z');

   function Is_Space (C : Character) return Boolean is
     (C = ' ' or C = ASCII.HT or C = ASCII.CR or C = ASCII.LF or
      C = ASCII.FF or C = ASCII.VT);

   procedure Evaluate
     (Expr   : String;
      Ans    : Long_Float;
      Deg    : Boolean;
      Result : out Long_Float)
   is
      Max_Tokens : constant Natural := Expr'Length + 1;
      Tokens     : array (1 .. Max_Tokens) of Token;
      T_Count    : Natural := 0;
      Pos        : Natural := 1;

      procedure Add_Token (Kind : Token_Kind; S : String) is
      begin
         T_Count := T_Count + 1;
         Tokens (T_Count) := (Kind => Kind, Text => SU.To_Unbounded_String (S));
      end Add_Token;

      procedure Tokenize is
         I     : Integer := Expr'First;
         N     : constant Integer := Expr'Last;
         J     : Integer;
         Start : Integer;
      begin
         while I <= N loop
            declare
               Ch : constant Character := Expr (I);
            begin
               if Is_Space (Ch) then
                  I := I + 1;
               elsif Is_Digit (Ch) or (Ch = '.' and then I < N and then Is_Digit (Expr (I + 1))) then
                  Start := I;
                  while I <= N and then Is_Digit (Expr (I)) loop
                     I := I + 1;
                  end loop;
                  if I <= N and then Expr (I) = '.' then
                     I := I + 1;
                     while I <= N and then Is_Digit (Expr (I)) loop
                        I := I + 1;
                     end loop;
                  end if;
                  if I <= N and then (Expr (I) = 'e' or Expr (I) = 'E') then
                     J := I + 1;
                     if J <= N and then (Expr (J) = '+' or Expr (J) = '-') then
                        J := J + 1;
                     end if;
                     if J <= N and then Is_Digit (Expr (J)) then
                        I := J + 1;
                        while I <= N and then Is_Digit (Expr (I)) loop
                           I := I + 1;
                        end loop;
                     end if;
                  end if;
                  Add_Token (Tok_Number, Expr (Start .. I - 1));
               elsif Is_Alpha (Ch) or Ch = '_' then
                  Start := I;
                  while I <= N and then (Is_Alpha (Expr (I)) or Is_Digit (Expr (I)) or Expr (I) = '_') loop
                     I := I + 1;
                  end loop;
                  Add_Token (Tok_Ident, Expr (Start .. I - 1));
               elsif Ch = '+' or Ch = '-' or Ch = '*' or Ch = '/' or Ch = '^' then
                  Add_Token (Tok_Op, (1 => Ch));
                  I := I + 1;
               elsif Ch = '(' then
                  Add_Token (Tok_LParen, "(");
                  I := I + 1;
               elsif Ch = ')' then
                  Add_Token (Tok_RParen, ")");
                  I := I + 1;
               elsif Ch = '!' then
                  Add_Token (Tok_Bang, "!");
                  I := I + 1;
               elsif Ch = '%' then
                  Add_Token (Tok_Percent, "%");
                  I := I + 1;
               else
                  Fail ("syntax");
               end if;
            end;
         end loop;
         Add_Token (Tok_EOF, "");
      end Tokenize;

      function Peek return Token is (Tokens (Pos));

      procedure Advance is
      begin
         if Pos < T_Count then
            Pos := Pos + 1;
         end if;
      end Advance;

      function Is_Op (T : Token; C : Character) return Boolean is
        (T.Kind = Tok_Op and then SU.Length (T.Text) = 1 and then SU.Element (T.Text, 1) = C);

      function Parse_Add return Long_Float;
      function Parse_Unary return Long_Float;

      function Parse_Primary return Long_Float is
         T    : constant Token := Peek;
         Name : SU.Unbounded_String;
         Arg  : Long_Float;
         V    : Long_Float;
      begin
         case T.Kind is
            when Tok_Number =>
               Advance;
               begin
                  V := Long_Float'Value (SU.To_String (T.Text));
               exception
                  when Constraint_Error =>
                     Fail ("overflow");
                     return 0.0;
               end;
               return Finite (V);
            when Tok_LParen =>
               Advance;
               V := Parse_Add;
               if Peek.Kind /= Tok_RParen then
                  Fail ("syntax");
               end if;
               Advance;
               return V;
            when Tok_Ident =>
               Name := T.Text;
               if Name = "ans" then
                  Advance;
                  return Finite (Ans);
               elsif Name = "pi" then
                  Advance;
                  return Pi_Value;
               elsif Name = "e" then
                  Advance;
                  return E_Value;
               elsif Name = "tau" then
                  Advance;
                  return Tau_Value;
               elsif Name = "phi" then
                  Advance;
                  return Phi_Value;
               elsif Is_Function_Name (SU.To_String (Name)) then
                  Advance;
                  if Peek.Kind /= Tok_LParen then
                     Fail ("syntax");
                  end if;
                  Advance;
                  Arg := Parse_Add;
                  if Peek.Kind /= Tok_RParen then
                     Fail ("syntax");
                  end if;
                  Advance;
                  return Call_Function (SU.To_String (Name), Arg, Deg);
               else
                  Fail ("syntax");
               end if;
            when others =>
               Fail ("syntax");
         end case;
         return 0.0;
      end Parse_Primary;

      function Parse_Postfix return Long_Float is
         Value : Long_Float := Parse_Primary;
      begin
         loop
            if Peek.Kind = Tok_Bang then
               Advance;
               Value := Factorial (Value);
            elsif Peek.Kind = Tok_Percent then
               Advance;
               Value := Safe_Div (Value, 100.0);
            else
               exit;
            end if;
         end loop;
         return Value;
      end Parse_Postfix;

      function Parse_Power return Long_Float is
         Base     : constant Long_Float := Parse_Postfix;
         Exponent : Long_Float;
      begin
         if Is_Op (Peek, '^') then
            Advance;
            Exponent := Parse_Unary;
            return Power (Base, Exponent);
         end if;
         return Base;
      end Parse_Power;

      function Parse_Unary return Long_Float is
         T : constant Token := Peek;
         V : Long_Float;
      begin
         if Is_Op (T, '+') or Is_Op (T, '-') then
            Advance;
            V := Parse_Unary;
            if Is_Op (T, '-') then
               return -V;
            else
               return V;
            end if;
         end if;
         return Parse_Power;
      end Parse_Unary;

      function Parse_Mul return Long_Float is
         Value : Long_Float := Parse_Unary;
         T     : Token;
         Rhs   : Long_Float;
      begin
         loop
            T := Peek;
            if Is_Op (T, '*') then
               Advance;
               Rhs := Parse_Unary;
               Value := Safe_Mul (Value, Rhs);
            elsif Is_Op (T, '/') then
               Advance;
               Rhs := Parse_Unary;
               Value := Safe_Div (Value, Rhs);
            elsif T.Kind = Tok_Ident and then T.Text = "mod" then
               Advance;
               Rhs := Parse_Unary;
               Value := Fmod (Value, Rhs);
            elsif T.Kind = Tok_LParen or (T.Kind = Tok_Ident and then T.Text /= "mod") then
               Rhs := Parse_Unary;
               Value := Safe_Mul (Value, Rhs);
            else
               exit;
            end if;
         end loop;
         return Value;
      end Parse_Mul;

      function Parse_Add return Long_Float is
         Value : Long_Float := Parse_Mul;
         T     : Token;
         Rhs   : Long_Float;
      begin
         loop
            T := Peek;
            if Is_Op (T, '+') then
               Advance;
               Rhs := Parse_Mul;
               Value := Safe_Add (Value, Rhs);
            elsif Is_Op (T, '-') then
               Advance;
               Rhs := Parse_Mul;
               Value := Safe_Sub (Value, Rhs);
            else
               exit;
            end if;
         end loop;
         return Value;
      end Parse_Add;

   begin
      if Expr'Length = 0 then
         Fail ("syntax");
      end if;
      Tokenize;
      if Peek.Kind = Tok_EOF then
         Fail ("syntax");
      end if;
      Result := Parse_Add;
      if Peek.Kind /= Tok_EOF then
         Fail ("syntax");
      end if;
      Result := Finite (Result);
   end Evaluate;

   --  -----------------------------------------------------------------------
   --  Formatting and CLI helpers
   --  -----------------------------------------------------------------------

   function Format_Number (Value : Long_Float) return String is
   begin
      if Value = 0.0 then
         return "0";
      end if;
      return Ada.Strings.Fixed.Trim (Long_Float'Image (Value), Ada.Strings.Both);
   end Format_Number;

   function Trim_Whitespace (S : String) return String is
      First : Integer := S'First;
      Last  : Integer := S'Last;
   begin
      while First <= Last and then Is_Space (S (First)) loop
         First := First + 1;
      end loop;
      while Last >= First and then Is_Space (S (Last)) loop
         Last := Last - 1;
      end loop;
      if First > Last then
         return "";
      end if;
      return S (First .. Last);
   end Trim_Whitespace;

   function To_Lower (S : String) return String is
      R : String := S;
   begin
      for I in R'Range loop
         if R (I) in 'A' .. 'Z' then
            R (I) := Character'Val (Character'Pos (R (I)) + 32);
         end if;
      end loop;
      return R;
   end To_Lower;

   procedure Print_Error_And_Exit (Kind : String) is
   begin
      TIO.Put_Line (TIO.Standard_Error, "Error: " & Kind);
      TIO.Flush (TIO.Standard_Error);
      CL.Set_Exit_Status (1);
   end Print_Error_And_Exit;

   procedure Run_Stdin (Deg_Init : Boolean; Ans_Init : Long_Float) is
      Deg : Boolean := Deg_Init;
      Ans : Long_Float := Ans_Init;
      Value : Long_Float;
   begin
      while not TIO.End_Of_File loop
         declare
            Raw  : constant String := TIO.Get_Line;
            Line : constant String := Trim_Whitespace (Raw);
         begin
            if Line'Length = 0 then
               exit;
            elsif Line (Line'First) = '#' then
               --  Directive line: parse #deg / #rad / #ans <number>
               declare
                  P : Integer := Line'First;
                  Tok1_Start, Tok1_End : Integer;
                  Arg_Start, Arg_End   : Integer;
                  Directive : SU.Unbounded_String;
               begin
                  while P <= Line'Last and then Is_Space (Line (P)) loop
                     P := P + 1;
                  end loop;
                  Tok1_Start := P;
                  while P <= Line'Last and then not Is_Space (Line (P)) loop
                     P := P + 1;
                  end loop;
                  Tok1_End := P - 1;
                  if Tok1_Start <= Tok1_End then
                     Directive := SU.To_Unbounded_String (To_Lower (Line (Tok1_Start .. Tok1_End)));
                  end if;
                  while P <= Line'Last and then Is_Space (Line (P)) loop
                     P := P + 1;
                  end loop;
                  Arg_Start := P;
                  while P <= Line'Last and then not Is_Space (Line (P)) loop
                     P := P + 1;
                  end loop;
                  Arg_End := P - 1;

                  if Directive = "#deg" then
                     Deg := True;
                  elsif Directive = "#rad" then
                     Deg := False;
                  elsif Directive = "#ans" and then Arg_Start <= Arg_End then
                     begin
                        Value := Long_Float'Value (Line (Arg_Start .. Arg_End));
                        if Is_Finite (Value) then
                           Ans := Value;
                        end if;
                     exception
                        when Constraint_Error =>
                           null;
                     end;
                  end if;
               end;
            else
               begin
                  Evaluate (Line, Ans, Deg, Value);
                  TIO.Put_Line (Format_Number (Value));
                  Ans := Value;
               exception
                  when Calc_Error =>
                     TIO.Put_Line ("Error: " & SU.To_String (Error_Kind));
                  when others =>
                     TIO.Put_Line ("Error: syntax");
               end;
            end if;
            TIO.Flush (TIO.Standard_Output);
         end;
      end loop;
      CL.Set_Exit_Status (0);
   end Run_Stdin;

   Deg_Mode    : Boolean := False;
   Ans_Value   : Long_Float := 0.0;
   Expr        : SU.Unbounded_String := SU.Null_Unbounded_String;
   Have_Expr   : Boolean := False;
   Arg_Value   : Long_Float;

begin
   declare
      I : Integer := 1;
      N : constant Integer := CL.Argument_Count;
   begin
      while I <= N loop
         declare
            A : constant String := CL.Argument (I);
         begin
            if A = "--deg" then
               Deg_Mode := True;
            elsif A = "--rad" then
               Deg_Mode := False;
            elsif A = "--ans" then
               if I + 1 > N then
                  Print_Error_And_Exit ("syntax");
                  return;
               end if;
               I := I + 1;
               begin
                  Arg_Value := Long_Float'Value (CL.Argument (I));
                  if not Is_Finite (Arg_Value) then
                     Print_Error_And_Exit ("syntax");
                     return;
                  end if;
                  Ans_Value := Arg_Value;
               exception
                  when Constraint_Error =>
                     Print_Error_And_Exit ("syntax");
                     return;
               end;
            elsif A = "--help" or A = "-h" then
               TIO.Put_Line ("Usage: calc.exe [--deg|--rad] [--ans N] <expr>");
               return;
            else
               if Have_Expr then
                  SU.Append (Expr, " ");
               end if;
               SU.Append (Expr, A);
               Have_Expr := True;
            end if;
         end;
         I := I + 1;
      end loop;
   end;

   if not Have_Expr then
      Run_Stdin (Deg_Mode, Ans_Value);
      return;
   end if;

   declare
      Result : Long_Float;
   begin
      Evaluate (SU.To_String (Expr), Ans_Value, Deg_Mode, Result);
      TIO.Put_Line (Format_Number (Result));
      TIO.Flush (TIO.Standard_Output);
      CL.Set_Exit_Status (0);
   exception
      when Calc_Error =>
         Print_Error_And_Exit (SU.To_String (Error_Kind));
      when Constraint_Error =>
         Print_Error_And_Exit ("overflow");
   end;
exception
   when Calc_Error =>
      Print_Error_And_Exit (SU.To_String (Error_Kind));
end Calc;
