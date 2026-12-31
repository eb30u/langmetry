port module Main exposing (main)

import Json.Decode as Decode
import Json.Encode as Encode
import Platform
import String


port fromJs : (String -> msg) -> Sub msg


port toJs : String -> Cmd msg


main : Program () Model Msg
main =
    Platform.worker
        { init = init
        , update = update
        , subscriptions = subscriptions
        }


type alias Model =
    ()


type Msg
    = GotRequest String


init : () -> ( Model, Cmd Msg )
init _ =
    ( (), Cmd.none )


subscriptions : Model -> Sub Msg
subscriptions _ =
    fromJs GotRequest


update : Msg -> Model -> ( Model, Cmd Msg )
update msg model =
    case msg of
        GotRequest raw ->
            ( model, toJs (handleRequest raw) )



-- ERRORS


type CalcError
    = Syntax
    | DivZero
    | Domain
    | Overflow


errorKindText : CalcError -> String
errorKindText err =
    case err of
        Syntax ->
            "syntax"

        DivZero ->
            "division by zero"

        Domain ->
            "domain"

        Overflow ->
            "overflow"


isFiniteFloat : Float -> Bool
isFiniteFloat x =
    not (isNaN x || isInfinite x)


finite : Float -> Result CalcError Float
finite x =
    if isFiniteFloat x then
        Ok x

    else
        Err Overflow



-- TOKENS


type Token
    = TNumber String
    | TIdent String
    | TOp String
    | TLParen
    | TRParen
    | TBang
    | TPercent
    | TEOF


isDigit : Char -> Bool
isDigit c =
    c >= '0' && c <= '9'


isSpaceChar : Char -> Bool
isSpaceChar c =
    c == ' ' || c == '\t' || c == '\r' || c == '\n' || c == '\u{000C}' || c == '\u{000B}'


isIdentStart : Char -> Bool
isIdentStart c =
    Char.isAlpha c || c == '_'


isIdentChar : Char -> Bool
isIdentChar c =
    Char.isAlphaNum c || c == '_'


takeWhileChars : (Char -> Bool) -> List Char -> ( List Char, List Char )
takeWhileChars pred chars =
    case chars of
        c :: rest ->
            if pred c then
                let
                    ( taken, remaining ) =
                        takeWhileChars pred rest
                in
                ( c :: taken, remaining )

            else
                ( [], chars )

        [] ->
            ( [], [] )


tokenize : String -> Result CalcError (List Token)
tokenize src =
    tokenizeLoop (String.toList src) []
        |> Result.map List.reverse


tokenizeLoop : List Char -> List Token -> Result CalcError (List Token)
tokenizeLoop chars acc =
    case chars of
        [] ->
            Ok (TEOF :: acc)

        c :: rest ->
            if isSpaceChar c then
                tokenizeLoop rest acc

            else if isDigit c || (c == '.' && isDigitHead rest) then
                let
                    ( intPart, afterInt ) =
                        takeWhileChars isDigit (c :: rest)

                    ( fracPart, afterFrac ) =
                        case afterInt of
                            '.' :: r1 ->
                                let
                                    ( digitsAfterDot, remaining ) =
                                        takeWhileChars isDigit r1
                                in
                                ( '.' :: digitsAfterDot, remaining )

                            _ ->
                                ( [], afterInt )

                    allBeforeExp =
                        intPart ++ fracPart

                    ( expPart, afterNum ) =
                        scanExponent afterFrac
                in
                tokenizeLoop afterNum (TNumber (String.fromList (allBeforeExp ++ expPart)) :: acc)

            else if isIdentStart c then
                let
                    ( identChars, afterIdent ) =
                        takeWhileChars isIdentChar rest
                in
                tokenizeLoop afterIdent (TIdent (String.fromList (c :: identChars)) :: acc)

            else
                case c of
                    '+' ->
                        tokenizeLoop rest (TOp "+" :: acc)

                    '-' ->
                        tokenizeLoop rest (TOp "-" :: acc)

                    '*' ->
                        tokenizeLoop rest (TOp "*" :: acc)

                    '/' ->
                        tokenizeLoop rest (TOp "/" :: acc)

                    '^' ->
                        tokenizeLoop rest (TOp "^" :: acc)

                    '(' ->
                        tokenizeLoop rest (TLParen :: acc)

                    ')' ->
                        tokenizeLoop rest (TRParen :: acc)

                    '!' ->
                        tokenizeLoop rest (TBang :: acc)

                    '%' ->
                        tokenizeLoop rest (TPercent :: acc)

                    _ ->
                        Err Syntax


isDigitHead : List Char -> Bool
isDigitHead chars =
    case chars of
        c :: _ ->
            isDigit c

        [] ->
            False


scanExponent : List Char -> ( List Char, List Char )
scanExponent chars =
    case chars of
        marker :: rest ->
            if marker == 'e' || marker == 'E' then
                let
                    ( signPart, afterSign ) =
                        case rest of
                            s :: r1 ->
                                if s == '+' || s == '-' then
                                    ( [ s ], r1 )

                                else
                                    ( [], rest )

                            [] ->
                                ( [], rest )

                    ( digitsPart, afterDigits ) =
                        takeWhileChars isDigit afterSign
                in
                if not (List.isEmpty digitsPart) then
                    ( marker :: (signPart ++ digitsPart), afterDigits )

                else
                    ( [], chars )

            else
                ( [], chars )

        [] ->
            ( [], chars )



-- NUMERIC HELPERS


piValue : Float
piValue =
    pi


eValue : Float
eValue =
    e


tauValue : Float
tauValue =
    2 * pi


phiValue : Float
phiValue =
    (1 + sqrt 5) / 2


isIntegerValue : Float -> Bool
isIntegerValue x =
    x == toFloat (floor x)


factorial : Float -> Result CalcError Float
factorial x =
    if not (isFiniteFloat x) then
        Err Overflow

    else if x < 0 || not (isIntegerValue x) then
        Err Domain

    else if x > 170 then
        Err Overflow

    else
        Ok (factorialLoop x 2 1)


factorialLoop : Float -> Float -> Float -> Float
factorialLoop target current acc =
    if current > target then
        acc

    else
        factorialLoop target (current + 1) (acc * current)


power : Float -> Float -> Result CalcError Float
power base exponent =
    if exponent == 0 then
        Ok 1

    else if base == 0 then
        if exponent < 0 then
            Err Domain

        else
            Ok 0

    else if base < 0 && not (isIntegerValue exponent) then
        Err Domain

    else
        finite (base ^ exponent)


fmod : Float -> Float -> Float
fmod a b =
    let
        q =
            a / b

        truncatedQuotient =
            if q >= 0 then
                floor q

            else
                ceiling q
    in
    a - toFloat truncatedQuotient * b


expValue : Float -> Float
expValue x =
    eValue ^ x


lnValue : Float -> Float
lnValue x =
    logBase eValue x


cbrtValue : Float -> Float
cbrtValue x =
    if x < 0 then
        -((-x) ^ (1 / 3))

    else
        x ^ (1 / 3)


sinhValue : Float -> Float
sinhValue x =
    (expValue x - expValue (-x)) / 2


coshValue : Float -> Float
coshValue x =
    (expValue x + expValue (-x)) / 2


tanhValue : Float -> Float
tanhValue x =
    if x > 20 then
        1

    else if x < -20 then
        -1

    else
        let
            ex =
                expValue (2 * x)
        in
        (ex - 1) / (ex + 1)


asinhValue : Float -> Float
asinhValue x =
    if x < 0 then
        -(asinhPos (-x))

    else
        asinhPos x


asinhPos : Float -> Float
asinhPos x =
    if x > 1.0e8 then
        lnValue x + lnValue 2

    else
        lnValue (x + sqrt (x * x + 1))


acoshValue : Float -> Float
acoshValue x =
    if x > 1.0e8 then
        lnValue x + lnValue 2

    else
        lnValue (x + sqrt (x - 1) * sqrt (x + 1))


atanhValue : Float -> Float
atanhValue x =
    if abs x < 1.0e-8 then
        x + x * x * x / 3

    else
        0.5 * lnValue ((1 + x) / (1 - x))


roundHalfAway : Float -> Float
roundHalfAway x =
    if x >= 0 then
        toFloat (floor (x + 0.5))

    else
        toFloat (ceiling (x - 0.5))


functionNames : List String
functionNames =
    [ "sqrt", "cbrt", "abs", "ln", "log", "log2", "exp"
    , "sin", "cos", "tan", "asin", "acos", "atan"
    , "sinh", "cosh", "tanh", "asinh", "acosh", "atanh"
    , "floor", "ceil", "round"
    ]


applyFunction : Bool -> String -> Float -> Result CalcError Float
applyFunction deg name x =
    case name of
        "sqrt" ->
            if x < 0 then
                Err Domain

            else
                finite (sqrt x)

        "cbrt" ->
            finite (cbrtValue x)

        "abs" ->
            finite (abs x)

        "ln" ->
            if x <= 0 then
                Err Domain

            else
                finite (lnValue x)

        "log" ->
            if x <= 0 then
                Err Domain

            else
                finite (logBase 10 x)

        "log2" ->
            if x <= 0 then
                Err Domain

            else
                finite (logBase 2 x)

        "exp" ->
            finite (expValue x)

        "sin" ->
            finite (sin (toRadians deg x))

        "cos" ->
            finite (cos (toRadians deg x))

        "tan" ->
            finite (tan (toRadians deg x))

        "asin" ->
            if x < -1 || x > 1 then
                Err Domain

            else
                finite (fromRadians deg (asin x))

        "acos" ->
            if x < -1 || x > 1 then
                Err Domain

            else
                finite (fromRadians deg (acos x))

        "atan" ->
            finite (fromRadians deg (atan x))

        "sinh" ->
            finite (sinhValue x)

        "cosh" ->
            finite (coshValue x)

        "tanh" ->
            finite (tanhValue x)

        "asinh" ->
            finite (asinhValue x)

        "acosh" ->
            if x < 1 then
                Err Domain

            else
                finite (acoshValue x)

        "atanh" ->
            if x <= -1 || x >= 1 then
                Err Domain

            else
                finite (atanhValue x)

        "floor" ->
            finite (toFloat (floor x))

        "ceil" ->
            finite (toFloat (ceiling x))

        "round" ->
            finite (roundHalfAway x)

        _ ->
            Err Syntax


toRadians : Bool -> Float -> Float
toRadians deg x =
    if deg then
        x * piValue / 180

    else
        x


fromRadians : Bool -> Float -> Float
fromRadians deg x =
    if deg then
        x * 180 / piValue

    else
        x



-- PARSER / EVALUATOR


type alias Env =
    { ans : Float
    , deg : Bool
    }


evaluate : String -> Float -> Bool -> Result CalcError Float
evaluate expr ans deg =
    tokenize expr
        |> Result.andThen
            (\tokens ->
                case tokens of
                    [ TEOF ] ->
                        Err Syntax

                    _ ->
                        parseAdd { ans = ans, deg = deg } tokens
                            |> Result.andThen
                                (\( value, remaining ) ->
                                    case remaining of
                                        [ TEOF ] ->
                                            finite value

                                        _ ->
                                            Err Syntax
                                )
            )


parseAdd : Env -> List Token -> Result CalcError ( Float, List Token )
parseAdd env tokens =
    parseMul env tokens
        |> Result.andThen (\( first, rest ) -> parseAddLoop env first rest)


parseAddLoop : Env -> Float -> List Token -> Result CalcError ( Float, List Token )
parseAddLoop env acc tokens =
    case tokens of
        (TOp op) :: rest ->
            if op == "+" || op == "-" then
                parseMul env rest
                    |> Result.andThen
                        (\( rhs, after ) ->
                            if op == "+" then
                                finite (acc + rhs)
                                    |> Result.andThen (\v -> parseAddLoop env v after)

                            else
                                finite (acc - rhs)
                                    |> Result.andThen (\v -> parseAddLoop env v after)
                        )

            else
                Ok ( acc, tokens )

        _ ->
            Ok ( acc, tokens )


parseMul : Env -> List Token -> Result CalcError ( Float, List Token )
parseMul env tokens =
    parseUnary env tokens
        |> Result.andThen (\( first, rest ) -> parseMulLoop env first rest)


parseMulLoop : Env -> Float -> List Token -> Result CalcError ( Float, List Token )
parseMulLoop env acc tokens =
    case tokens of
        (TOp op) :: rest ->
            if op == "*" || op == "/" then
                parseUnary env rest
                    |> Result.andThen
                        (\( rhs, after ) ->
                            if op == "*" then
                                finite (acc * rhs)
                                    |> Result.andThen (\v -> parseMulLoop env v after)

                            else if rhs == 0 then
                                Err DivZero

                            else
                                finite (acc / rhs)
                                    |> Result.andThen (\v -> parseMulLoop env v after)
                        )

            else
                Ok ( acc, tokens )

        (TIdent identName) :: _ ->
            if identName == "mod" then
                case tokens of
                    _ :: rest ->
                        parseUnary env rest
                            |> Result.andThen
                                (\( rhs, after ) ->
                                    if rhs == 0 then
                                        Err DivZero

                                    else
                                        finite (fmod acc rhs)
                                            |> Result.andThen (\v -> parseMulLoop env v after)
                                )

                    [] ->
                        Ok ( acc, tokens )

            else
                implicitMultiply env acc tokens

        TLParen :: _ ->
            implicitMultiply env acc tokens

        _ ->
            Ok ( acc, tokens )


implicitMultiply : Env -> Float -> List Token -> Result CalcError ( Float, List Token )
implicitMultiply env acc tokens =
    parseUnary env tokens
        |> Result.andThen
            (\( rhs, after ) ->
                finite (acc * rhs)
                    |> Result.andThen (\v -> parseMulLoop env v after)
            )


parseUnary : Env -> List Token -> Result CalcError ( Float, List Token )
parseUnary env tokens =
    case tokens of
        (TOp op) :: rest ->
            if op == "+" || op == "-" then
                parseUnary env rest
                    |> Result.andThen
                        (\( value, after ) ->
                            if op == "-" then
                                finite (-value) |> Result.map (\v -> ( v, after ))

                            else
                                Ok ( value, after )
                        )

            else
                parsePower env tokens

        _ ->
            parsePower env tokens


parsePower : Env -> List Token -> Result CalcError ( Float, List Token )
parsePower env tokens =
    parsePostfix env tokens
        |> Result.andThen
            (\( base, rest ) ->
                case rest of
                    (TOp "^") :: afterCaret ->
                        parseUnary env afterCaret
                            |> Result.andThen
                                (\( exponent, after ) ->
                                    power base exponent
                                        |> Result.map (\v -> ( v, after ))
                                )

                    _ ->
                        Ok ( base, rest )
            )


parsePostfix : Env -> List Token -> Result CalcError ( Float, List Token )
parsePostfix env tokens =
    parsePrimary env tokens
        |> Result.andThen (\( first, rest ) -> parsePostfixLoop first rest)


parsePostfixLoop : Float -> List Token -> Result CalcError ( Float, List Token )
parsePostfixLoop acc tokens =
    case tokens of
        TBang :: rest ->
            factorial acc
                |> Result.andThen (\v -> parsePostfixLoop v rest)

        TPercent :: rest ->
            finite (acc / 100)
                |> Result.andThen (\v -> parsePostfixLoop v rest)

        _ ->
            Ok ( acc, tokens )


parsePrimary : Env -> List Token -> Result CalcError ( Float, List Token )
parsePrimary env tokens =
    case tokens of
        (TNumber text) :: rest ->
            case String.toFloat text of
                Just value ->
                    finite value |> Result.map (\v -> ( v, rest ))

                Nothing ->
                    Err Syntax

        TLParen :: rest ->
            parseAdd env rest
                |> Result.andThen
                    (\( value, after ) ->
                        case after of
                            TRParen :: tail ->
                                Ok ( value, tail )

                            _ ->
                                Err Syntax
                    )

        (TIdent identName) :: rest ->
            if identName == "ans" then
                finite env.ans |> Result.map (\v -> ( v, rest ))

            else if identName == "pi" then
                Ok ( piValue, rest )

            else if identName == "e" then
                Ok ( eValue, rest )

            else if identName == "tau" then
                Ok ( tauValue, rest )

            else if identName == "phi" then
                Ok ( phiValue, rest )

            else if List.member identName functionNames then
                case rest of
                    TLParen :: afterOpen ->
                        parseAdd env afterOpen
                            |> Result.andThen
                                (\( arg, afterArg ) ->
                                    case afterArg of
                                        TRParen :: tail ->
                                            applyFunction env.deg identName arg
                                                |> Result.map (\v -> ( v, tail ))

                                        _ ->
                                            Err Syntax
                                )

                    _ ->
                        Err Syntax

            else
                Err Syntax

        _ ->
            Err Syntax


formatNumber : Float -> String
formatNumber value =
    if value == 0 then
        "0"

    else
        String.fromFloat value



-- CLI PROTOCOL (in Elm)


type alias Request =
    { args : List String
    , stdin : String
    }


requestDecoder : Decode.Decoder Request
requestDecoder =
    Decode.map2 Request
        (Decode.field "args" (Decode.list Decode.string))
        (Decode.field "stdin" Decode.string)


handleRequest : String -> String
handleRequest raw =
    case Decode.decodeString requestDecoder raw of
        Ok req ->
            let
                ( stdout, stderr, exitCode ) =
                    runCli req.args req.stdin
            in
            Encode.object
                [ ( "stdout", Encode.string stdout )
                , ( "stderr", Encode.string stderr )
                , ( "exit", Encode.int exitCode )
                ]
                |> Encode.encode 0

        Err _ ->
            Encode.object
                [ ( "stdout", Encode.string "" )
                , ( "stderr", Encode.string "Error: syntax\n" )
                , ( "exit", Encode.int 1 )
                ]
                |> Encode.encode 0


type CliArgs
    = HelpRequested
    | CliParsed Bool Float (List String)


parseCliArgs : List String -> Bool -> Float -> List String -> Result CalcError CliArgs
parseCliArgs args deg ans positionalRev =
    case args of
        [] ->
            Ok (CliParsed deg ans (List.reverse positionalRev))

        arg :: rest ->
            if arg == "--deg" then
                parseCliArgs rest True ans positionalRev

            else if arg == "--rad" then
                parseCliArgs rest False ans positionalRev

            else if arg == "--ans" then
                case rest of
                    valueText :: afterValue ->
                        case parseAnsText valueText of
                            Just value ->
                                parseCliArgs afterValue deg value positionalRev

                            Nothing ->
                                Err Syntax

                    [] ->
                        Err Syntax

            else if arg == "--help" || arg == "-h" then
                Ok HelpRequested

            else
                parseCliArgs rest deg ans (arg :: positionalRev)


parseAnsText : String -> Maybe Float
parseAnsText text =
    String.toFloat (String.trim text)
        |> Maybe.andThen
            (\value ->
                if isFiniteFloat value then
                    Just value

                else
                    Nothing
            )


runCli : List String -> String -> ( String, String, Int )
runCli args stdinText =
    case parseCliArgs args False 0 [] of
        Err err ->
            ( "", "Error: " ++ errorKindText err ++ "\n", 1 )

        Ok HelpRequested ->
            ( "Usage: calc [--deg|--rad] [--ans N] <expr>\n", "", 0 )

        Ok (CliParsed deg ans positional) ->
            if List.isEmpty positional then
                ( runStdin deg ans stdinText, "", 0 )

            else
                let
                    expr =
                        String.join " " positional
                in
                case evaluate expr ans deg of
                    Ok value ->
                        ( formatNumber value ++ "\n", "", 0 )

                    Err err ->
                        ( "", "Error: " ++ errorKindText err ++ "\n", 1 )


runStdin : Bool -> Float -> String -> String
runStdin initialDeg initialAns input =
    let
        ( outLines, _, _ ) =
            stdinLoop (String.split "\n" input) initialDeg initialAns []
    in
    case outLines of
        [] ->
            ""

        _ ->
            String.join "\n" (List.reverse outLines) ++ "\n"


stdinLoop : List String -> Bool -> Float -> List String -> ( List String, Bool, Float )
stdinLoop lines deg ans accRev =
    case lines of
        [] ->
            ( accRev, deg, ans )

        rawLine :: rest ->
            let
                line =
                    String.trim rawLine
            in
            if line == "" then
                ( accRev, deg, ans )

            else if String.startsWith "#" line then
                let
                    ( nextDeg, nextAns ) =
                        applyDirective line deg ans
                in
                stdinLoop rest nextDeg nextAns accRev

            else
                case evaluate line ans deg of
                    Ok value ->
                        stdinLoop rest deg value (formatNumber value :: accRev)

                    Err err ->
                        stdinLoop rest deg ans (("Error: " ++ errorKindText err) :: accRev)


applyDirective : String -> Bool -> Float -> ( Bool, Float )
applyDirective line deg ans =
    case String.words line of
        firstWord :: restWords ->
            let
                directive =
                    String.toLower firstWord
            in
            if directive == "#deg" then
                ( True, ans )

            else if directive == "#rad" then
                ( False, ans )

            else if directive == "#ans" then
                case restWords of
                    valueText :: _ ->
                        case parseAnsText valueText of
                            Just value ->
                                ( deg, value )

                            Nothing ->
                                ( deg, ans )

                    [] ->
                        ( deg, ans )

            else
                ( deg, ans )

        [] ->
            ( deg, ans )
