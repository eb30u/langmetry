(* calc.ml - independent scientific calculator, OCaml native, standard library only *)

exception Syntax_error
exception Eval_error of string

let pi = 4.0 *. atan 1.0
let euler = exp 1.0
let tau = 2.0 *. pi
let phi = (1.0 +. sqrt 5.0) /. 2.0

let is_digit c = c >= '0' && c <= '9'
let is_alpha c = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z')
let is_ws c = c = ' ' || c = '\t' || c = '\n' || c = '\r' || c = '\011' || c = '\012'

let trim_ws s =
  let n = String.length s in
  let i = ref 0 in
  while !i < n && is_ws s.[!i] do incr i done;
  let j = ref (n - 1) in
  while !j >= !i && is_ws s.[!j] do decr j done;
  if !i > !j then "" else String.sub s !i (!j - !i + 1)

let is_finite x =
  match classify_float x with
  | FP_nan | FP_infinite -> false
  | _ -> true

let check_finite x =
  if is_finite x then (if x = 0.0 then 0.0 else x)
  else raise (Eval_error "overflow")

type token =
  | TNum of float
  | TIdent of string
  | TPlus
  | TMinus
  | TStar
  | TSlash
  | TCaret
  | TLParen
  | TRParen
  | TBang
  | TPercent
  | TMod
  | TEOF

let normalize_decimal mantissa exp_part =
  let m =
    if String.length mantissa = 0 then "0"
    else if mantissa.[0] = '.' then "0" ^ mantissa
    else if mantissa.[String.length mantissa - 1] = '.' then mantissa ^ "0"
    else mantissa
  in
  float_of_string (m ^ exp_part)

let tokenize s =
  let n = String.length s in
  let i = ref 0 in
  let toks = ref [] in
  let push t = toks := t :: !toks in
  while !i < n do
    let c = s.[!i] in
    if is_ws c then incr i
    else if is_digit c || (c = '.' && !i + 1 < n && is_digit s.[!i + 1]) then begin
      let start = !i in
      while !i < n && is_digit s.[!i] do incr i done;
      if !i < n && s.[!i] = '.' then begin
        incr i;
        while !i < n && is_digit s.[!i] do incr i done
      end;
      let mant_end = !i in
      if !i < n && s.[!i] = 'e' then begin
        let save = !i in
        incr i;
        if !i < n && (s.[!i] = '+' || s.[!i] = '-') then incr i;
        if !i < n && is_digit s.[!i] then begin
          while !i < n && is_digit s.[!i] do incr i done
        end else
          i := save
      end;
      let mant = String.sub s start (mant_end - start) in
      let exp_part = String.sub s mant_end (!i - mant_end) in
      push (TNum (normalize_decimal mant exp_part))
    end
    else if is_alpha c then begin
      let start = !i in
      while !i < n && (is_alpha s.[!i] || is_digit s.[!i]) do incr i done;
      let word = String.sub s start (!i - start) in
      if word = "mod" then push TMod
      else if String.length word > 3 && String.sub word 0 3 = "mod" then begin
        i := start + 3;
        push TMod
      end else
        push (TIdent word)
    end
    else begin
      incr i;
      match c with
      | '+' -> push TPlus
      | '-' -> push TMinus
      | '*' -> push TStar
      | '/' -> push TSlash
      | '^' -> push TCaret
      | '(' -> push TLParen
      | ')' -> push TRParen
      | '!' -> push TBang
      | '%' -> push TPercent
      | _ -> raise Syntax_error
    end
  done;
  List.rev (TEOF :: !toks)

type angle_mode = Rad | Deg

type binop = Add | Sub | Mul | Div | Modulo | Power | IMul
type unop = Neg | Pos
type postfix_op = Fact | Pct

type expr =
  | Num of float
  | Const of string
  | Un of unop * expr
  | Bin of binop * expr * expr
  | Post of postfix_op * expr
  | Call of string * expr

let is_const = function
  | "pi" | "e" | "tau" | "phi" | "ans" -> true
  | _ -> false

let is_func = function
  | "sqrt" | "cbrt" | "abs" | "ln" | "log" | "log2" | "exp"
  | "sin" | "cos" | "tan" | "asin" | "acos" | "atan"
  | "sinh" | "cosh" | "tanh" | "asinh" | "acosh" | "atanh"
  | "floor" | "ceil" | "round" -> true
  | _ -> false

let parse_tokens toks =
  let arr = Array.of_list toks in
  let len = Array.length arr in
  let pos = ref 0 in
  let peek () = if !pos < len then arr.(!pos) else TEOF in
  let advance () = incr pos in
  let expect t = if peek () = t then advance () else raise Syntax_error in
  let rec parse_expr () =
    let e = ref (parse_term ()) in
    let continue = ref true in
    while !continue do
      match peek () with
      | TPlus -> advance (); e := Bin (Add, !e, parse_term ())
      | TMinus -> advance (); e := Bin (Sub, !e, parse_term ())
      | _ -> continue := false
    done;
    !e
  and parse_term () =
    let e = ref (parse_unary ()) in
    let continue = ref true in
    while !continue do
      match peek () with
      | TStar -> advance (); e := Bin (Mul, !e, parse_unary ())
      | TSlash -> advance (); e := Bin (Div, !e, parse_unary ())
      | TMod -> advance (); e := Bin (Modulo, !e, parse_unary ())
      | TLParen -> e := Bin (IMul, !e, parse_unary ())
      | TIdent s when is_const s || is_func s -> e := Bin (IMul, !e, parse_unary ())
      | _ -> continue := false
    done;
    !e
  and parse_unary () =
    match peek () with
    | TMinus -> advance (); Un (Neg, parse_unary ())
    | TPlus -> advance (); Un (Pos, parse_unary ())
    | _ -> parse_power ()
  and parse_power () =
    let base = parse_postfix () in
    match peek () with
    | TCaret -> advance (); Bin (Power, base, parse_unary ())
    | _ -> base
  and parse_postfix () =
    let e = ref (parse_primary ()) in
    let continue = ref true in
    while !continue do
      match peek () with
      | TBang -> advance (); e := Post (Fact, !e)
      | TPercent -> advance (); e := Post (Pct, !e)
      | _ -> continue := false
    done;
    !e
  and parse_primary () =
    match peek () with
    | TNum x -> advance (); Num x
    | TLParen ->
        advance ();
        let e = parse_expr () in
        expect TRParen;
        e
    | TIdent s ->
        advance ();
        if is_const s then Const s
        else if is_func s then begin
          expect TLParen;
          let e = parse_expr () in
          expect TRParen;
          Call (s, e)
        end else raise Syntax_error
    | _ -> raise Syntax_error
  in
  let e = parse_expr () in
  (match peek () with
   | TEOF -> ()
   | _ -> raise Syntax_error);
  e

let parse_string s = parse_tokens (tokenize s)

let cbrt_impl x =
  if x = 0.0 then 0.0
  else begin
    let neg = x < 0.0 in
    let a = abs_float x in
    let y = ref (a ** (1.0 /. 3.0)) in
    let k = ref 0 in
    while !k < 6 do
      y := (2.0 *. !y +. a /. (!y *. !y)) /. 3.0;
      incr k
    done;
    let r = if neg then -. !y else !y in
    check_finite r
  end

let factorial_impl x =
  if x < 0.0 || floor x <> x then raise (Eval_error "domain");
  if x > 170.0 then raise (Eval_error "overflow");
  let n = int_of_float x in
  let r = ref 1.0 in
  let k = ref 2 in
  while !k <= n do
    r := !r *. float_of_int !k;
    incr k
  done;
  check_finite !r

let round_half_away x =
  if x >= 0.0 then floor (x +. 0.5) else ceil (x -. 0.5)

let eval_call mode fn x =
  let deg_to_rad v = v *. (pi /. 180.0) in
  let rad_to_deg v = v *. (180.0 /. pi) in
  match fn with
  | "sqrt" ->
      if x < 0.0 then raise (Eval_error "domain") else check_finite (sqrt x)
  | "cbrt" -> cbrt_impl x
  | "abs" -> check_finite (abs_float x)
  | "ln" ->
      if x <= 0.0 then raise (Eval_error "domain") else check_finite (log x)
  | "log" ->
      if x <= 0.0 then raise (Eval_error "domain") else check_finite (log10 x)
  | "log2" ->
      if x <= 0.0 then raise (Eval_error "domain")
      else check_finite (log x /. log 2.0)
  | "exp" -> check_finite (exp x)
  | "sin" -> check_finite (sin (if mode = Deg then deg_to_rad x else x))
  | "cos" -> check_finite (cos (if mode = Deg then deg_to_rad x else x))
  | "tan" -> check_finite (tan (if mode = Deg then deg_to_rad x else x))
  | "asin" ->
      if x < -1.0 || x > 1.0 then raise (Eval_error "domain")
      else
        let r = asin x in
        check_finite (if mode = Deg then rad_to_deg r else r)
  | "acos" ->
      if x < -1.0 || x > 1.0 then raise (Eval_error "domain")
      else
        let r = acos x in
        check_finite (if mode = Deg then rad_to_deg r else r)
  | "atan" ->
      let r = atan x in
      check_finite (if mode = Deg then rad_to_deg r else r)
  | "sinh" -> check_finite (sinh x)
  | "cosh" -> check_finite (cosh x)
  | "tanh" -> check_finite (tanh x)
  | "asinh" -> check_finite (asinh x)
  | "acosh" ->
      if x < 1.0 then raise (Eval_error "domain") else check_finite (acosh x)
  | "atanh" ->
      if x <= -1.0 || x >= 1.0 then raise (Eval_error "domain")
      else check_finite (atanh x)
  | "floor" -> check_finite (floor x)
  | "ceil" -> check_finite (ceil x)
  | "round" -> check_finite (round_half_away x)
  | _ -> raise (Eval_error "syntax")

let eval_pow a b =
  if a = 0.0 then begin
    if b = 0.0 then 1.0
    else if b < 0.0 then raise (Eval_error "domain")
    else 0.0
  end else if a < 0.0 then begin
    if floor b = b then check_finite (a ** b)
    else raise (Eval_error "domain")
  end else
    check_finite (a ** b)

type env = { mutable mode : angle_mode; mutable ans : float }

let rec eval env e =
  match e with
  | Num x -> check_finite x
  | Const c ->
      (match c with
       | "pi" -> pi
       | "e" -> euler
       | "tau" -> tau
       | "phi" -> phi
       | "ans" -> env.ans
       | _ -> raise (Eval_error "syntax"))
  | Un (Pos, a) -> eval env a
  | Un (Neg, a) ->
      let v = eval env a in
      check_finite (-. v)
  | Bin (op, a, b) ->
      let va = eval env a in
      let vb = eval env b in
      (match op with
       | Add -> check_finite (va +. vb)
       | Sub -> check_finite (va -. vb)
       | Mul | IMul -> check_finite (va *. vb)
       | Div ->
           if vb = 0.0 then raise (Eval_error "division by zero")
           else check_finite (va /. vb)
       | Modulo ->
           if vb = 0.0 then raise (Eval_error "division by zero")
           else check_finite (mod_float va vb)
       | Power -> eval_pow va vb)
  | Post (Fact, a) -> factorial_impl (eval env a)
  | Post (Pct, a) ->
      let v = eval env a in
      check_finite (v /. 100.0)
  | Call (f, a) -> eval_call env.mode f (eval env a)

let expand_scientific s =
  let n = String.length s in
  let epos = ref (-1) in
  for i = 0 to n - 1 do
    if s.[i] = 'e' || s.[i] = 'E' then begin
      if !epos = -1 then epos := i
    end
  done;
  if !epos = -1 then s
  else begin
    let mant = String.sub s 0 !epos in
    let exp = int_of_string (String.sub s (!epos + 1) (n - !epos - 1)) in
    let sign, mant =
      if String.length mant > 0 && mant.[0] = '-' then
        ("-", String.sub mant 1 (String.length mant - 1))
      else if String.length mant > 0 && mant.[0] = '+' then
        ("", String.sub mant 1 (String.length mant - 1))
      else ("", mant)
    in
    let len = String.length mant in
    let dot = ref (-1) in
    for i = 0 to len - 1 do
      if mant.[i] = '.' then dot := i
    done;
    let digits =
      if !dot = -1 then mant
      else String.sub mant 0 !dot ^ String.sub mant (!dot + 1) (len - !dot - 1)
    in
    let point = (if !dot = -1 then len else !dot) + exp in
    let dl = String.length digits in
    let out = Buffer.create 64 in
    Buffer.add_string out sign;
    if point <= 0 then begin
      Buffer.add_string out "0.";
      let k = ref 0 in
      while !k < -point do
        Buffer.add_char out '0';
        incr k
      done;
      Buffer.add_string out digits
    end else if point >= dl then begin
      Buffer.add_string out digits;
      let k = ref 0 in
      while !k < point - dl do
        Buffer.add_char out '0';
        incr k
      done
    end else begin
      Buffer.add_string out (String.sub digits 0 point);
      Buffer.add_char out '.';
      Buffer.add_string out (String.sub digits point (dl - point))
    end;
    Buffer.contents out
  end

let format_result x =
  if x = 0.0 then "0"
  else expand_scientific (Printf.sprintf "%.15g" x)

let parse_number_string s =
  try
    match tokenize s with
    | [TNum x; TEOF] -> Some x
    | [TMinus; TNum x; TEOF] -> Some (-. x)
    | [TPlus; TNum x; TEOF] -> Some x
    | _ -> None
  with Syntax_error -> None

let process_line env t =
  if t.[0] = '#' then begin
    if t = "#deg" then env.mode <- Deg
    else if t = "#rad" then env.mode <- Rad
    else if String.length t >= 4 && String.sub t 0 4 = "#ans" then begin
      if String.length t = 4 then print_endline "Error: syntax"
      else if is_ws t.[4] then begin
        let rest = trim_ws (String.sub t 4 (String.length t - 4)) in
        match parse_number_string rest with
        | None -> print_endline "Error: syntax"
        | Some v ->
            if is_finite v then
              env.ans <- (if v = 0.0 then 0.0 else v)
            else
              print_endline "Error: overflow"
      end else
        print_endline "Error: syntax"
    end else
      print_endline "Error: syntax"
  end else begin
    (try
       let e = parse_string t in
       let v = eval env e in
       env.ans <- v;
       print_endline (format_result v)
     with
     | Syntax_error -> print_endline "Error: syntax"
     | Eval_error m -> print_endline ("Error: " ^ m))
  end;
  flush stdout

let run_stdin env =
  let rec loop () =
    match (try Some (input_line stdin) with End_of_file -> None) with
    | None -> exit 0
    | Some line ->
        let t = trim_ws line in
        if t = "" then exit 0
        else begin
          process_line env t;
          loop ()
        end
  in
  loop ()

let () =
  let args = List.tl (Array.to_list Sys.argv) in
  let env = { mode = Rad; ans = 0.0 } in
  let expr = ref None in
  let fail msg =
    prerr_endline ("Error: " ^ msg);
    exit 1
  in
  let rec parse_args = function
    | [] -> ()
    | "--deg" :: rest ->
        env.mode <- Deg;
        parse_args rest
    | "--ans" :: v :: rest ->
        (match parse_number_string v with
         | None -> fail "syntax"
         | Some x ->
             if is_finite x then begin
               env.ans <- (if x = 0.0 then 0.0 else x);
               parse_args rest
             end else
               fail "overflow")
    | "--ans" :: [] -> fail "syntax"
    | a :: rest ->
        (match !expr with
         | None ->
             expr := Some a;
             parse_args rest
         | Some _ -> fail "syntax")
  in
  parse_args args;
  match !expr with
  | Some s ->
      (try
         let e = parse_string s in
         let v = eval env e in
         print_endline (format_result v);
         exit 0
       with
       | Syntax_error -> fail "syntax"
       | Eval_error m -> fail m)
  | None -> run_stdin env