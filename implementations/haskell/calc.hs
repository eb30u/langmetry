{-# LANGUAGE BangPatterns #-}
{-# LANGUAGE ForeignFunctionInterface #-}

-- Polycalc engineering calculator: pure Haskell (base libraries only).
module Main (main) where

import Control.Exception (Exception, throw, try, evaluate)
import Data.Char (isAlpha, isAlphaNum, isDigit, isSpace, toLower)
import Data.List (intercalate)
import Foreign.C.Types (CDouble(..))
import System.Environment (getArgs)
import System.Exit (exitWith, exitSuccess, ExitCode(..))
import System.IO (hPutStrLn, stderr, stdin, stdout, hFlush, isEOF, hGetLine)

foreign import ccall unsafe "math.h fmod" c_fmod :: CDouble -> CDouble -> CDouble

fmodD :: Double -> Double -> Double
fmodD a b = case (c_fmod (CDouble a) (CDouble b)) of CDouble r -> r

data CalcError = CalcError String

instance Show CalcError where
  show (CalcError s) = "Error: " ++ s

instance Exception CalcError

failWith :: String -> a
failWith kind = throw (CalcError kind)

finite :: Double -> Double
finite x
  | isNaN x || isInfinite x = failWith "overflow"
  | otherwise = x

-- ---------------------------------------------------------------------------
-- Tokenizer
-- ---------------------------------------------------------------------------

data Token
  = TNum String
  | TIdent String
  | TOp Char
  | TLParen
  | TRParen
  | TBang
  | TPercent
  | TEOF
  deriving (Eq, Show)

tokenize :: String -> [Token]
tokenize [] = [TEOF]
tokenize (c : cs)
  | isSpace c = tokenize cs
  | isDigit c || (c == '.' && startsDigit cs) =
      let (tok, rest) = scanNumber (c : cs)
      in tok : tokenize rest
  | isAlpha c || c == '_' =
      let (name, rest) = span (\ch -> isAlphaNum ch || ch == '_') (c : cs)
      in TIdent name : tokenize rest
  | c `elem` "+-*/^" = TOp c : tokenize cs
  | c == '(' = TLParen : tokenize cs
  | c == ')' = TRParen : tokenize cs
  | c == '!' = TBang : tokenize cs
  | c == '%' = TPercent : tokenize cs
  | otherwise = failWith "syntax"
  where
    startsDigit (d : _) = isDigit d
    startsDigit [] = False

scanNumber :: String -> (Token, String)
scanNumber s =
  let (intPart, s1) = span isDigit s
      (fracPart, s2) = case s1 of
        ('.' : r) -> let (ds, r') = span isDigit r in ('.' : ds, r')
        _ -> ("", s1)
      base = intPart ++ fracPart
      (expPart, rest) = case s2 of
        (e : r) | e == 'e' || e == 'E' ->
          let (sgn, r1) = case r of
                (sg : r') | sg == '+' || sg == '-' -> ([sg], r')
                _ -> ("", r)
              (ds, r2) = span isDigit r1
          in if not (null ds) then (e : sgn ++ ds, r2) else ("", s2)
        _ -> ("", s2)
  in (TNum (base ++ expPart), rest)

-- Haskell's Read Double rejects ".5" and "5."; normalize before reading.
normalizeNum :: String -> String
normalizeNum s =
  let (mant, expS) = break (\c -> c == 'e' || c == 'E') s
      mant1 = case mant of
        ('.' : _) -> '0' : mant
        _ -> mant
      mant2 = if not (null mant1) && last mant1 == '.' then mant1 ++ "0" else mant1
  in mant2 ++ expS

readDoubleStrict :: String -> Maybe Double
readDoubleStrict s =
  case reads (normalizeNum s) of
    [(v, "")] -> Just v
    _ -> Nothing

-- ---------------------------------------------------------------------------
-- Parser / evaluator (recursive descent over token list)
-- ---------------------------------------------------------------------------

constants :: [(String, Double)]
constants =
  [ ("pi", pi)
  , ("e", exp 1.0)
  , ("tau", 2.0 * pi)
  , ("phi", (1.0 + sqrt 5.0) / 2.0)
  ]

functionNames :: [String]
functionNames =
  [ "sqrt", "cbrt", "abs", "ln", "log", "log2", "exp"
  , "sin", "cos", "tan", "asin", "acos", "atan"
  , "sinh", "cosh", "tanh", "asinh", "acosh", "atanh"
  , "floor", "ceil", "round"
  ]

isIntVal :: Double -> Bool
isIntVal x = x == fromIntegral (floor x :: Integer)

factorialD :: Double -> Double
factorialD x
  | isNaN x || isInfinite x = failWith "overflow"
  | x < 0 || not (isIntVal x) = failWith "domain"
  | x > 170 = failWith "overflow"
  | otherwise = finite (fromIntegral (product [1 .. (floor x :: Integer)] :: Integer))

powerD :: Double -> Double -> Double
powerD b e
  | b == 0.0 && e < 0 = failWith "domain"
  | b < 0 && not (isIntVal e) = failWith "domain"
  | otherwise = finite (b ** e)

evalExpr :: String -> Double -> Bool -> Double
evalExpr src ansVal degMode =
  let toks = tokenize src
  in case toks of
       [TEOF] -> failWith "syntax"
       _ -> case parseAdd toks of
         (v, [TEOF]) -> finite v
         _ -> failWith "syntax"
  where
    parseAdd ts = loop (parseMul ts)
      where
        loop (v, TOp op : rest) | op == '+' || op == '-' =
          let (r, rest') = parseMul rest
              v' = if op == '+' then finite (v + r) else finite (v - r)
          in v' `seq` loop (v', rest')
        loop res = res

    parseMul ts = loop (parseUnary ts)
      where
        loop (v, TOp op : rest) | op == '*' || op == '/' =
          let (r, rest') = parseUnary rest
              v' = if op == '*'
                     then finite (v * r)
                     else if r == 0.0 then failWith "division by zero" else finite (v / r)
          in v' `seq` loop (v', rest')
        loop (v, TIdent "mod" : rest) =
          let (r, rest') = parseUnary rest
              v' = if r == 0.0 then failWith "division by zero" else finite (fmodD v r)
          in v' `seq` loop (v', rest')
        loop (v, ts') | startsImplicit ts' =
          let (!r, rest') = parseUnary ts'
              !v' = finite (v * r)
          in v' `seq` loop (v', rest')
        loop res = res

        startsImplicit (TLParen : _) = True
        startsImplicit (TIdent s : _) = s /= "mod"
        startsImplicit _ = False

    parseUnary (TOp op : rest) | op == '+' || op == '-' =
      let (!v, rest') = parseUnary rest
      in if op == '-' then (finite (-v), rest') else (v, rest')
    parseUnary ts = parsePower ts

    parsePower ts =
      let (!b, rest) = parsePostfix ts
      in case rest of
           (TOp '^' : rest') ->
             let (!e, rest'') = parseUnary rest'
             in (powerD b e, rest'')
           _ -> (b, rest)

    parsePostfix ts = loop (parsePrimary ts)
      where
        loop (v, TBang : rest) = loop (factorialD v, rest)
        loop (v, TPercent : rest) = loop (finite (v / 100.0), rest)
        loop res = res

    parsePrimary (TNum s : rest) =
      case readDoubleStrict s of
        Just v -> (finite v, rest)
        Nothing -> failWith "syntax"
    parsePrimary (TLParen : rest) =
      let (v, rest') = parseAdd rest
      in case rest' of
           (TRParen : rest'') -> (v, rest'')
           _ -> failWith "syntax"
    parsePrimary (TIdent name : rest)
      | name == "ans" = (finite ansVal, rest)
      | Just v <- lookup name constants = (v, rest)
      | name `elem` functionNames =
          case rest of
            (TLParen : rest') ->
              let (!arg, rest'') = parseAdd rest'
              in case rest'' of
                   (TRParen : rest''') -> (callFn name arg, rest''')
                   _ -> failWith "syntax"
            _ -> failWith "syntax"
      | otherwise = failWith "syntax"
    parsePrimary _ = failWith "syntax"

    callFn :: String -> Double -> Double
    callFn name x = case name of
      "sqrt"  -> if x < 0 then failWith "domain" else finite (sqrt x)
      "cbrt"  -> finite (if x < 0 then -((-x) ** (1.0 / 3.0)) else x ** (1.0 / 3.0))
      "abs"   -> finite (abs x)
      "ln"    -> if x <= 0 then failWith "domain" else finite (log x)
      "log"   -> if x <= 0 then failWith "domain" else finite (logBase 10.0 x)
      "log2"  -> if x <= 0 then failWith "domain" else finite (logBase 2.0 x)
      "exp"   -> finite (exp x)
      "sin"   -> finite (sin (toRad x))
      "cos"   -> finite (cos (toRad x))
      "tan"   -> finite (tan (toRad x))
      "asin"  -> if x < -1 || x > 1 then failWith "domain" else fromRad (asin x)
      "acos"  -> if x < -1 || x > 1 then failWith "domain" else fromRad (acos x)
      "atan"  -> fromRad (atan x)
      "sinh"  -> finite (sinh x)
      "cosh"  -> finite (cosh x)
      "tanh"  -> finite (tanh x)
      "asinh" -> finite (asinh x)
      "acosh" -> if x < 1 then failWith "domain" else finite (acosh x)
      "atanh" -> if x <= -1 || x >= 1 then failWith "domain" else finite (atanh x)
      "floor" -> finite (fromIntegral (floor x :: Integer))
      "ceil"  -> finite (fromIntegral (ceiling x :: Integer))
      "round" -> finite (fromIntegral (if x >= 0 then floor (x + 0.5) else ceiling (x - 0.5) :: Integer))
      _       -> failWith "syntax"
      where
        toRad v = if degMode then v * pi / 180.0 else v
        fromRad v = finite (if degMode then v * 180.0 / pi else v)

formatNumber :: Double -> String
formatNumber v
  | v == 0 = "0"
  | otherwise = show v

runEval :: String -> Double -> Bool -> IO (Either CalcError Double)
runEval src ansVal degMode = try (evaluate (evalExpr src ansVal degMode))

-- ---------------------------------------------------------------------------
-- CLI and stdin mode
-- ---------------------------------------------------------------------------

stripSpaces :: String -> String
stripSpaces = reverse . dropWhile isSpace . reverse . dropWhile isSpace

runStdin :: Bool -> Double -> IO ()
runStdin deg0 ans0 = loop deg0 ans0
  where
    loop deg ans = do
      eof <- isEOF
      if eof
        then return ()
        else do
          raw <- hGetLine stdin
          let line = stripSpaces raw
          case line of
            [] -> return ()
            ('#' : _) -> loop (dirDeg deg line) (dirAns ans line)
            _ -> do
                res <- runEval line ans deg
                case res of
                  Right v -> do
                    putStrLn (formatNumber v)
                    hFlush stdout
                    loop deg v
                  Left (CalcError k) -> do
                    putStrLn ("Error: " ++ k)
                    hFlush stdout
                    loop deg ans

    dirDeg deg line =
      case words (map toLower line) of
        ["#deg"] -> True
        ["#rad"] -> False
        _ -> deg

    dirAns ans line =
      case words line of
        (_ : valStr : _) ->
          case readDoubleStrict valStr of
            Just v | not (isNaN v || isInfinite v) -> v
            _ -> ans
        _ -> ans

main :: IO ()
main = do
  args <- getArgs
  if "--help" `elem` args || "-h" `elem` args
    then putStrLn "Usage: calc.exe [--deg|--rad] [--ans N] <expr>" >> exitSuccess
    else case parseArgs args False 0.0 [] of
      Left (CalcError k) -> do
        hPutStrLn stderr ("Error: " ++ k)
        exitWith (ExitFailure 1)
      Right (deg, ans, pos) ->
        if null pos
          then runStdin deg ans
          else do
            res <- runEval (intercalate " " pos) ans deg
            case res of
              Right v -> do
                putStrLn (formatNumber v)
                exitSuccess
              Left (CalcError k) -> do
                hPutStrLn stderr ("Error: " ++ k)
                exitWith (ExitFailure 1)

parseArgs :: [String] -> Bool -> Double -> [String] -> Either CalcError (Bool, Double, [String])
parseArgs [] deg ans pos = Right (deg, ans, reverse pos)
parseArgs (a : as) deg ans pos
  | a == "--deg" = parseArgs as True ans pos
  | a == "--rad" = parseArgs as False ans pos
  | a == "--ans" = case as of
      (valStr : rest) ->
        case readDoubleStrict valStr of
          Just v | not (isNaN v || isInfinite v) -> parseArgs rest deg v pos
          _ -> Left (CalcError "syntax")
      [] -> Left (CalcError "syntax")
  | otherwise = parseArgs as deg ans (a : pos)
