module Main where

import Prelude

import Effect (Effect)

-- ---------------------------------------------------------------------------
-- FFI: Node I/O, string primitives, and JS Math wrappers.
-- All parsing and evaluation logic lives in PureScript below.
-- ---------------------------------------------------------------------------

foreign import getArgs :: Effect (Array String)
foreign import readStdin :: Effect String
foreign import writeStdout :: String -> Effect Unit
foreign import writeStderr :: String -> Effect Unit
foreign import setExitCode :: Int -> Effect Unit

foreign import arrayLength :: Array String -> Int
foreign import arrayIndex :: Int -> Array String -> String

foreign import strLength :: String -> Int
foreign import charAt :: Int -> String -> String
foreign import substring :: Int -> Int -> String -> String
foreign import lowerString :: String -> String

foreign import parseNumber :: String -> Number
foreign import numberToString :: Number -> String
foreign import intToNumber :: Int -> Number
foreign import intFromNumber :: Number -> Int
foreign import isFiniteNumber :: Number -> Boolean
foreign import isNaNNumber :: Number -> Boolean
foreign import isIntegerNumber :: Number -> Boolean

foreign import mathPi :: Number
foreign import mathE :: Number
foreign import mathAbs :: Number -> Number
foreign import mathSqrt :: Number -> Number
foreign import mathCbrt :: Number -> Number
foreign import mathLn :: Number -> Number
foreign import mathLog10 :: Number -> Number
foreign import mathLog2 :: Number -> Number
foreign import mathExp :: Number -> Number
foreign import mathSin :: Number -> Number
foreign import mathCos :: Number -> Number
foreign import mathTan :: Number -> Number
foreign import mathAsin :: Number -> Number
foreign import mathAcos :: Number -> Number
foreign import mathAtan :: Number -> Number
foreign import mathSinh :: Number -> Number
foreign import mathCosh :: Number -> Number
foreign import mathTanh :: Number -> Number
foreign import mathAsinh :: Number -> Number
foreign import mathAcosh :: Number -> Number
foreign import mathAtanh :: Number -> Number
foreign import mathFloor :: Number -> Number
foreign import mathCeil :: Number -> Number
foreign import mathPow :: Number -> Number -> Number
foreign import mathFmod :: Number -> Number -> Number

-- ---------------------------------------------------------------------------
-- Result type
-- ---------------------------------------------------------------------------

data Result a = Ok a | Err String

instance functorResult :: Functor Result where
  map f (Ok a) = Ok (f a)
  map _ (Err e) = Err e

instance applyResult :: Apply Result where
  apply (Ok f) (Ok a) = Ok (f a)
  apply _ (Err e) = Err e
  apply (Err e) _ = Err e

instance applicativeResult :: Applicative Result where
  pure = Ok

instance bindResult :: Bind Result where
  bind (Ok a) f = f a
  bind (Err e) _ = Err e

instance monadResult :: Monad Result

-- ---------------------------------------------------------------------------
-- Tokenizer
-- ---------------------------------------------------------------------------

data Token
  = TNum String
  | TIdent String
  | TOp String
  | TLParen
  | TRParen
  | TBang
  | TPercent
  | TEOF

instance showToken :: Show Token where
  show (TNum s) = "TNum " <> s
  show (TIdent s) = "TIdent " <> s
  show (TOp s) = "TOp " <> s
  show TLParen = "TLParen"
  show TRParen = "TRParen"
  show TBang = "TBang"
  show TPercent = "TPercent"
  show TEOF = "TEOF"

data TokList = TNil | TCons Token TokList

isDigit :: String -> Boolean
isDigit c = c >= "0" && c <= "9"

isAlpha :: String -> Boolean
isAlpha c = (c >= "a" && c <= "z") || (c >= "A" && c <= "Z") || c == "_"

isAlnum :: String -> Boolean
isAlnum c = isAlpha c || isDigit c

isSpace :: String -> Boolean
isSpace c = c == " " || c == "\t" || c == "\r" || c == "\n"

snocTok :: TokList -> Token -> TokList
snocTok TNil t = TCons t TNil
snocTok (TCons x rest) t = TCons x (snocTok rest t)

tokenize :: String -> Result TokList
tokenize s = do
  toks <- go 0
  pure (snocTok toks TEOF)
  where
  n = strLength s

  scanDigits :: Int -> Int
  scanDigits k = if isDigit (charAt k s) then scanDigits (k + 1) else k

  scanAlnum :: Int -> Int
  scanAlnum k = if isAlnum (charAt k s) then scanAlnum (k + 1) else k

  scanExponent :: Int -> Int
  scanExponent k =
    let c = charAt k s
    in if c == "e" || c == "E" then
         let m0 = k + 1
             cm = charAt m0 s
             m1 = if cm == "+" || cm == "-" then m0 + 1 else m0
         in if isDigit (charAt m1 s) then scanDigits (m1 + 1) else k
       else k

  go :: Int -> Result TokList
  go i =
    if i >= n then Ok TNil
    else
      let c = charAt i s
      in if isSpace c then go (i + 1)
         else if isDigit c || (c == "." && isDigit (charAt (i + 1) s)) then
           let j1 = scanDigits i
               j2 = if charAt j1 s == "." then scanDigits (j1 + 1) else j1
               j3 = scanExponent j2
               tok = TNum (substring i j3 s)
           in TCons tok <$> go j3
         else if isAlpha c then
           let j = scanAlnum (i + 1)
               tok = TIdent (substring i j s)
           in TCons tok <$> go j
         else if c == "+" || c == "-" || c == "*" || c == "/" || c == "^" then
           TCons (TOp c) <$> go (i + 1)
         else if c == "(" then TCons TLParen <$> go (i + 1)
         else if c == ")" then TCons TRParen <$> go (i + 1)
         else if c == "!" then TCons TBang <$> go (i + 1)
         else if c == "%" then TCons TPercent <$> go (i + 1)
         else Err "syntax"

-- ---------------------------------------------------------------------------
-- Parser / evaluator
-- ---------------------------------------------------------------------------

type PState =
  { tokens :: TokList
  , ans :: Number
  , deg :: Boolean
  }

data PRes a = PRes a PState

newtype Parser a = Parser (PState -> Result (PRes a))

instance functorParser :: Functor Parser where
  map f (Parser p) = Parser \st -> case p st of
    Err e -> Err e
    Ok (PRes a st') -> Ok (PRes (f a) st')

instance applyParser :: Apply Parser where
  apply (Parser pf) (Parser pa) = Parser \st -> case pf st of
    Err e -> Err e
    Ok (PRes f st1) -> case pa st1 of
      Err e -> Err e
      Ok (PRes a st2) -> Ok (PRes (f a) st2)

instance applicativeParser :: Applicative Parser where
  pure a = Parser \st -> Ok (PRes a st)

instance bindParser :: Bind Parser where
  bind (Parser p) f = Parser \st -> case p st of
    Err e -> Err e
    Ok (PRes a st1) -> case f a of
      Parser q -> q st1

instance monadParser :: Monad Parser

headTok :: TokList -> Token
headTok TNil = TEOF
headTok (TCons t _) = t

tailTok :: TokList -> TokList
tailTok TNil = TNil
tailTok (TCons _ rest) = rest

peek :: Parser Token
peek = Parser \st -> Ok (PRes (headTok st.tokens) st)

advance :: Parser Token
advance = Parser \st -> Ok (PRes (headTok st.tokens) (st { tokens = tailTok st.tokens }))

getState :: Parser PState
getState = Parser \st -> Ok (PRes st st)

failP :: forall a. String -> Parser a
failP e = Parser \_ -> Err e

runParser :: forall a. Parser a -> PState -> Result (PRes a)
runParser (Parser p) st = p st

finite :: Number -> Parser Number
finite x = if isFiniteNumber x then pure x else failP "overflow"

finiteResult :: Number -> Result Number
finiteResult x = if isFiniteNumber x then Ok x else Err "overflow"

factorial :: Number -> Parser Number
factorial x =
  if not (isFiniteNumber x) then failP "overflow"
  else if x < 0.0 || not (isIntegerNumber x) then failP "domain"
  else if x > 170.0 then failP "overflow"
  else finite (factLoop 2 (intFromNumber x) 1.0)
  where
  factLoop :: Int -> Int -> Number -> Number
  factLoop i n acc = if i > n then acc else factLoop (i + 1) n (acc * intToNumber i)

power :: Number -> Number -> Parser Number
power base exponent =
  if base == 0.0 && exponent < 0.0 then failP "domain"
  else if base < 0.0 && not (isIntegerNumber exponent) then failP "domain"
  else
    let r = mathPow base exponent
    in if isNaNNumber r then failP "domain" else finite r

parseAdd :: Unit -> Parser Number
parseAdd _ = do
  v0 <- parseMul unit
  loop v0
  where
  loop :: Number -> Parser Number
  loop v = do
    tok <- peek
    case tok of
      TOp op ->
        if op == "+" || op == "-" then do
          _ <- advance
          rhs <- parseMul unit
          v' <- finite (if op == "+" then v + rhs else v - rhs)
          loop v'
        else pure v
      _ -> pure v

parseMul :: Unit -> Parser Number
parseMul _ = do
  v0 <- parseUnary unit
  loop v0
  where
  loop :: Number -> Parser Number
  loop v = do
    tok <- peek
    case tok of
      TOp op ->
        if op == "*" || op == "/" then do
          _ <- advance
          rhs <- parseUnary unit
          if op == "*" then do
            v' <- finite (v * rhs)
            loop v'
          else if rhs == 0.0 then failP "division by zero"
          else do
            v' <- finite (v / rhs)
            loop v'
        else pure v
      TIdent name ->
        if name == "mod" then do
          _ <- advance
          rhs <- parseUnary unit
          if rhs == 0.0 then failP "division by zero"
          else do
            v' <- finite (mathFmod v rhs)
            loop v'
        else do
          rhs <- parseUnary unit
          v' <- finite (v * rhs)
          loop v'
      TLParen -> do
        rhs <- parseUnary unit
        v' <- finite (v * rhs)
        loop v'
      _ -> pure v

parseUnary :: Unit -> Parser Number
parseUnary _ = do
  tok <- peek
  case tok of
    TOp op ->
      if op == "+" || op == "-" then do
        _ <- advance
        v <- parseUnary unit
        if op == "-" then finite (negate v) else pure v
      else parsePower unit
    _ -> parsePower unit

parsePower :: Unit -> Parser Number
parsePower _ = do
  base <- parsePostfix unit
  tok <- peek
  case tok of
    TOp op ->
      if op == "^" then do
        _ <- advance
        exponent <- parseUnary unit
        power base exponent
      else pure base
    _ -> pure base

parsePostfix :: Unit -> Parser Number
parsePostfix _ = do
  v0 <- parsePrimary unit
  loop v0
  where
  loop :: Number -> Parser Number
  loop v = do
    tok <- peek
    case tok of
      TBang -> do
        _ <- advance
        v' <- factorial v
        loop v'
      TPercent -> do
        _ <- advance
        v' <- finite (v / 100.0)
        loop v'
      _ -> pure v

parsePrimary :: Unit -> Parser Number
parsePrimary _ = do
  tok <- peek
  case tok of
    TNum raw -> do
      _ <- advance
      finite (parseNumber raw)
    TLParen -> do
      _ <- advance
      v <- parseAdd unit
      t <- peek
      case t of
        TRParen -> do
          _ <- advance
          pure v
        _ -> failP "syntax"
    TIdent name -> do
      _ <- advance
      if name == "ans" then do
        st <- getState
        finite st.ans
      else if isConstant name then pure (constantValue name)
      else if isFunction name then do
        t1 <- peek
        case t1 of
          TLParen -> do
            _ <- advance
            arg <- parseAdd unit
            t2 <- peek
            case t2 of
              TRParen -> do
                _ <- advance
                st <- getState
                callFunction st.deg name arg
              _ -> failP "syntax"
          _ -> failP "syntax"
      else failP "syntax"
    _ -> failP "syntax"

isConstant :: String -> Boolean
isConstant name = name == "pi" || name == "e" || name == "tau" || name == "phi"

constantValue :: String -> Number
constantValue name =
  if name == "pi" then mathPi
  else if name == "e" then mathE
  else if name == "tau" then mathPi * 2.0
  else if name == "phi" then (1.0 + mathSqrt 5.0) / 2.0
  else 0.0

isFunction :: String -> Boolean
isFunction name =
  name == "sqrt" || name == "cbrt" || name == "abs" || name == "ln"
    || name == "log" || name == "log2" || name == "exp"
    || name == "sin" || name == "cos" || name == "tan"
    || name == "asin" || name == "acos" || name == "atan"
    || name == "sinh" || name == "cosh" || name == "tanh"
    || name == "asinh" || name == "acosh" || name == "atanh"
    || name == "floor" || name == "ceil" || name == "round"

callFunction :: Boolean -> String -> Number -> Parser Number
callFunction deg name x =
  if name == "sqrt" then
    if x < 0.0 then failP "domain" else finite (mathSqrt x)
  else if name == "cbrt" then finite (mathCbrt x)
  else if name == "abs" then finite (mathAbs x)
  else if name == "ln" then
    if x <= 0.0 then failP "domain" else finite (mathLn x)
  else if name == "log" then
    if x <= 0.0 then failP "domain" else finite (mathLog10 x)
  else if name == "log2" then
    if x <= 0.0 then failP "domain" else finite (mathLog2 x)
  else if name == "exp" then finite (mathExp x)
  else if name == "sin" then finite (mathSin (toRadians deg x))
  else if name == "cos" then finite (mathCos (toRadians deg x))
  else if name == "tan" then finite (mathTan (toRadians deg x))
  else if name == "asin" then
    if x < -1.0 || x > 1.0 then failP "domain"
    else finite (fromRadians deg (mathAsin x))
  else if name == "acos" then
    if x < -1.0 || x > 1.0 then failP "domain"
    else finite (fromRadians deg (mathAcos x))
  else if name == "atan" then finite (fromRadians deg (mathAtan x))
  else if name == "sinh" then finite (mathSinh x)
  else if name == "cosh" then finite (mathCosh x)
  else if name == "tanh" then finite (mathTanh x)
  else if name == "asinh" then finite (mathAsinh x)
  else if name == "acosh" then
    if x < 1.0 then failP "domain" else finite (mathAcosh x)
  else if name == "atanh" then
    if x <= -1.0 || x >= 1.0 then failP "domain" else finite (mathAtanh x)
  else if name == "floor" then finite (mathFloor x)
  else if name == "ceil" then finite (mathCeil x)
  else if name == "round" then
    if x >= 0.0 then finite (mathFloor (x + 0.5))
    else finite (mathCeil (x - 0.5))
  else failP "syntax"

toRadians :: Boolean -> Number -> Number
toRadians deg x = if deg then x * (mathPi / 180.0) else x

fromRadians :: Boolean -> Number -> Number
fromRadians deg x = if deg then x * (180.0 / mathPi) else x

parseProgram :: PState -> Result Number
parseProgram st =
  case st.tokens of
    TNil -> Err "syntax"
    TCons TEOF _ -> Err "syntax"
    _ -> case runParser (parseAdd unit) st of
      Err e -> Err e
      Ok (PRes v st') -> case st'.tokens of
        TCons TEOF _ -> finiteResult v
        _ -> Err "syntax"

evaluate :: String -> Number -> Boolean -> Result Number
evaluate expr ans deg = do
  toks <- tokenize expr
  parseProgram { tokens: toks, ans: ans, deg: deg }

-- ---------------------------------------------------------------------------
-- Formatting / CLI
-- ---------------------------------------------------------------------------

formatNumber :: Number -> String
formatNumber n = numberToString n

type Config =
  { deg :: Boolean
  , ans :: Number
  , hasPos :: Boolean
  , expr :: String
  , help :: Boolean
  }

defaultConfig :: Config
defaultConfig =
  { deg: false
  , ans: 0.0
  , hasPos: false
  , expr: ""
  , help: false
  }

addPositional :: String -> Config -> Config
addPositional a cfg =
  if cfg.hasPos then cfg { expr = cfg.expr <> " " <> a }
  else cfg { hasPos = true, expr = a }

parseArgs :: Array String -> Result Config
parseArgs args = go 0 defaultConfig
  where
  n = arrayLength args

  go :: Int -> Config -> Result Config
  go i cfg =
    if i >= n then Ok cfg
    else
      let a = arrayIndex i args
      in if a == "--deg" then go (i + 1) (cfg { deg = true })
         else if a == "--rad" then go (i + 1) (cfg { deg = false })
         else if a == "--ans" then
           if i + 1 >= n then Err "syntax"
           else
             let raw = arrayIndex (i + 1) args
                 v = parseNumber raw
             in if trimAscii raw == "" || isNaNNumber v then Err "syntax"
                else go (i + 2) (cfg { ans = v })
         else if a == "--help" || a == "-h" then Ok (cfg { help = true })
         else go (i + 1) (addPositional a cfg)

trimAscii :: String -> String
trimAscii s = substring start end s
  where
  n = strLength s
  start = goL 0
  goL i = if i < n && isSpace (charAt i s) then goL (i + 1) else i
  end = goR (n - 1)
  goR i = if i >= start && isSpace (charAt i s) then goR (i - 1) else i + 1

failWith :: String -> Effect Unit
failWith kind = do
  writeStderr ("Error: " <> kind <> "\n")
  setExitCode 1

usage :: String
usage = "Usage: calc [--deg|--rad] [--ans N] <expr>\n"

runOnce :: Config -> Effect Unit
runOnce cfg =
  case evaluate cfg.expr cfg.ans cfg.deg of
    Err kind -> failWith kind
    Ok v -> writeStdout (formatNumber v <> "\n")

-- Stdin mode -----------------------------------------------------------------

data DirConfig = DirConfig Number Boolean

findNewline :: String -> Int -> Int -> Int
findNewline s len i =
  if i >= len then -1
  else if charAt i s == "\n" then i
  else findNewline s len (i + 1)

takeWord :: String -> String
takeWord s = go 0
  where
  n = strLength s
  go i = if i < n && not (isSpace (charAt i s)) then go (i + 1) else substring 0 i s

applyDirective :: String -> Number -> Boolean -> DirConfig
applyDirective line ans deg =
  let rest = substring 1 (strLength line) line
      rawToken = takeWord rest
      token = lowerString rawToken
      after = trimAscii (substring (strLength rawToken) (strLength rest) rest)
      arg = takeWord after
  in if token == "deg" then DirConfig ans true
     else if token == "rad" then DirConfig ans false
     else if token == "ans" && arg /= "" then
       let v = parseNumber arg
       in if isNaNNumber v then DirConfig ans deg else DirConfig v deg
     else DirConfig ans deg

type LineStep = { pos :: Int, ans :: Number, deg :: Boolean, done :: Boolean }

foreign import runLineLoopFFI :: String -> Int -> Int -> Number -> Boolean -> (String -> Int -> Int -> Number -> Boolean -> Effect LineStep) -> Effect Unit

-- One line per step; outer iteration is a constant-stack JS while loop (runLineLoopFFI).
stepLine :: String -> Int -> Int -> Number -> Boolean -> Effect LineStep
stepLine input len pos ans deg =
  if pos >= len then pure { pos: pos, ans: ans, deg: deg, done: true }
  else
    let nl = findNewline input len pos
        end = if nl < 0 then len else nl
        rawLine = substring pos end input
        line = trimAscii rawLine
        nextPos = if nl < 0 then len else nl + 1
    in if line == "" then pure { pos: nextPos, ans: ans, deg: deg, done: true }
       else if charAt 0 line == "#" then
         case applyDirective line ans deg of
           DirConfig ans' deg' -> pure { pos: nextPos, ans: ans', deg: deg', done: false }
       else
         case evaluate line ans deg of
           Err kind -> do
             writeStdout ("Error: " <> kind <> "\n")
             pure { pos: nextPos, ans: ans, deg: deg, done: false }
           Ok v -> do
             writeStdout (formatNumber v <> "\n")
             pure { pos: nextPos, ans: v, deg: deg, done: false }

runStdin :: Config -> Effect Unit
runStdin cfg = do
  input <- readStdin
  runLineLoopFFI input (strLength input) 0 cfg.ans cfg.deg stepLine

main :: Effect Unit
main = do
  args <- getArgs
  case parseArgs args of
    Err kind -> failWith kind
    Ok cfg ->
      if cfg.help then writeStdout usage
      else if cfg.hasPos then runOnce cfg
      else runStdin cfg
