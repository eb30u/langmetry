"Polycalc v1 for Pharo 14 Smalltalk.
Hand-written tokenizer, recursive-descent parser, evaluator and CLI/stdin driver.
Invoked via: PharoConsole --headless Pharo.image st --no-source --quit calc.st <hex-json-argv>"

| polyClass cls hex json argv i deg ans posList errorKind toChar |

polyClass := (Object << #PolyCalc)
	slots: { #tokens. #pos. #errorKind. #ans. #deg };
	package: 'Polycalc';
	build.

cls := polyClass.

cls compile: 'tokens ^ tokens'.
cls compile: 'errorKind ^ errorKind'.

cls compile: 'fail: kind
	errorKind ifNil: [ errorKind := kind ]'.

cls compile: 'finite: v
	(v isNaN or: [ v isInfinite ]) ifTrue: [ self fail: ''overflow''. ^ 0.0 ].
	^ v'.

cls compile: 'isDigitChar: ch
	^ ch charCode >= 48 and: [ ch charCode <= 57 ]'.

cls compile: 'tokenize: src
	| toks i n ch start j |
	toks := OrderedCollection new.
	i := 1. n := src size. errorKind := nil.
	[ i <= n and: [ errorKind isNil ] ] whileTrue: [
		ch := src at: i.
		(ch charCode = 32 or: [ ch charCode = 9 or: [ ch charCode = 10 or: [ ch charCode = 13 or: [ ch charCode = 11 or: [ ch charCode = 12 ] ] ] ] ])
			ifTrue: [ i := i + 1 ]
			ifFalse: [
				((self isDigitChar: ch) or: [ ch = $. and: [ i < n and: [ self isDigitChar: (src at: i + 1) ] ] ])
					ifTrue: [
						start := i.
						[ i <= n and: [ self isDigitChar: (src at: i) ] ] whileTrue: [ i := i + 1 ].
						(i <= n and: [ (src at: i) = $. ]) ifTrue: [
							i := i + 1.
							[ i <= n and: [ self isDigitChar: (src at: i) ] ] whileTrue: [ i := i + 1 ] ].
						(i <= n and: [ (src at: i) = $e or: [ (src at: i) = $E ] ]) ifTrue: [
							j := i + 1.
							(j <= n and: [ (src at: j) = $+ or: [ (src at: j) = $- ] ]) ifTrue: [ j := j + 1 ].
							(j <= n and: [ self isDigitChar: (src at: j) ]) ifTrue: [
								i := j + 1.
								[ i <= n and: [ self isDigitChar: (src at: i) ] ] whileTrue: [ i := i + 1 ] ] ].
						toks add: (Array with: #NUMBER with: (src copyFrom: start to: i - 1)) ]
					ifFalse: [
						(ch isLetter or: [ ch = $_ ]) ifTrue: [
							start := i.
							[ i <= n and: [ (src at: i) isLetter or: [ (self isDigitChar: (src at: i)) or: [ (src at: i) = $_ ] ] ] ] whileTrue: [ i := i + 1 ].
							toks add: (Array with: #IDENT with: (src copyFrom: start to: i - 1)) ]
						ifFalse: [
							(ch = $+ or: [ ch = $- or: [ ch = $* or: [ ch = $/ or: [ ch = $^ ] ] ] ])
								ifTrue: [ toks add: (Array with: #OP with: ch asString). i := i + 1 ]
								ifFalse: [
									ch = $( ifTrue: [ toks add: (Array with: #LPAREN with: ch asString). i := i + 1 ]
									ifFalse: [
										ch = $) ifTrue: [ toks add: (Array with: #RPAREN with: ch asString). i := i + 1 ]
										ifFalse: [
											ch charCode = 33 ifTrue: [ toks add: (Array with: #BANG with: ch asString). i := i + 1 ]
											ifFalse: [
												ch = $% ifTrue: [ toks add: (Array with: #PERCENT with: ch asString). i := i + 1 ]
												ifFalse: [ self fail: ''syntax'' ] ] ] ] ] ] ] ] ].
	toks add: (Array with: #EOF with: (src copyFrom: 1 to: 0)).
	tokens := toks asArray.
	pos := 1'.

cls compile: 'peek
	^ pos <= tokens size ifTrue: [ tokens at: pos ] ifFalse: [ tokens last ]'.

cls compile: 'advance
	| t |
	t := self peek.
	pos < tokens size ifTrue: [ pos := pos + 1 ].
	^ t'.

cls compile: 'floatFromToken: s
	| i n mant exp10 afterDot negExp eMag v |
	mant := 0.0. exp10 := 0. afterDot := false. i := 1. n := s size.
	[ i <= n and: [ (s at: i) ~= $e and: [ (s at: i) ~= $E ] ] ] whileTrue: [
		| ch |
		ch := s at: i.
		ch = $. ifTrue: [ afterDot := true ] ifFalse: [
			mant := (mant * 10.0) + (ch charCode - 48).
			afterDot ifTrue: [ exp10 := exp10 - 1 ] ].
		i := i + 1 ].
	(i <= n and: [ exp10 abs <= 5000 ]) ifTrue: [
		i := i + 1. negExp := false.
		(i <= n and: [ (s at: i) = $+ or: [ (s at: i) = $- ] ]) ifTrue: [
			negExp := (s at: i) = $-. i := i + 1 ].
		eMag := 0.
		[ i <= n ] whileTrue: [
			eMag := (eMag * 10) + ((s at: i) charCode - 48).
			eMag > 10000 ifTrue: [ eMag := 10000 ].
			i := i + 1 ].
		negExp ifTrue: [ eMag := 0 - eMag ].
		exp10 := exp10 + eMag ].
	v := mant.
	[ exp10 > 0 and: [ v isInfinite not ] ] whileTrue: [
		| step |
		step := exp10 min: 100.
		[ v := v * (10.0 raisedTo: step) ] on: Error do: [ :ex | v := Float infinity ].
		exp10 := exp10 - step ].
	[ exp10 < 0 and: [ v > 0.0 ] ] whileTrue: [
		| step |
		step := 0 - (exp10 max: -100).
		v := v / (10.0 raisedTo: step).
		exp10 := exp10 + step ].
	^ self finite: v'.

cls compile: 'parseNumberLiteral: str
	| v |
	self tokenize: str.
	(errorKind isNil and: [ tokens size = 2 and: [ tokens first first = #NUMBER ] ])
		ifFalse: [ self fail: ''syntax''. ^ 0.0 ].
	v := self floatFromToken: (tokens first at: 2).
	^ v'.

cls compile: 'parse
	| v |
	errorKind isNil ifFalse: [ ^ 0.0 ].
	self peek first = #EOF ifTrue: [ self fail: ''syntax''. ^ 0.0 ].
	v := self parseAdd.
	(errorKind isNil and: [ self peek first ~= #EOF ]) ifTrue: [ self fail: ''syntax'' ].
	^ v'.

cls compile: 'evaluate: src ans: aAns deg: aDeg
	ans := aAns. deg := aDeg. pos := 1. errorKind := nil.
	self tokenize: src.
	^ self parse'.

cls compile: 'parseAdd
	| v rhs op |
	v := self parseMul.
	[ errorKind isNil and: [ (self peek first = #OP) and: [ (self peek at: 2) = ''+'' or: [ (self peek at: 2) = ''-'' ] ] ] ] whileTrue: [
		op := self advance at: 2.
		rhs := self parseMul.
		errorKind isNil ifTrue: [
			op = ''+'' ifTrue: [ v := self finite: v + rhs ] ifFalse: [ v := self finite: v - rhs ] ] ].
	^ v'.

cls compile: 'parseMul
	| v rhs tok cont |
	v := self parseUnary.
	cont := true.
	[ errorKind isNil and: [ cont ] ] whileTrue: [
		tok := self peek.
		(tok first = #OP and: [ (tok at: 2) = ''*'' or: [ (tok at: 2) = ''/'' ] ]) ifTrue: [
			| op |
			op := self advance at: 2.
			rhs := self parseUnary.
			errorKind isNil ifTrue: [
				op = ''*'' ifTrue: [ v := self finite: v * rhs ] ifFalse: [
					rhs = 0.0 ifTrue: [ self fail: ''division by zero'' ] ifFalse: [ v := self finite: v / rhs ] ] ] ]
		ifFalse: [
			(tok first = #IDENT and: [ (tok at: 2) = ''mod'' ]) ifTrue: [
				self advance.
				rhs := self parseUnary.
				errorKind isNil ifTrue: [
					rhs = 0.0 ifTrue: [ self fail: ''division by zero'' ] ifFalse: [
						v := self finite: (v - ((v / rhs) truncated * rhs)) ] ] ]
			ifFalse: [
				(tok first = #LPAREN or: [ tok first = #IDENT ]) ifTrue: [
					rhs := self parseUnary.
					errorKind isNil ifTrue: [ v := self finite: v * rhs ] ]
				ifFalse: [ cont := false ] ] ] ].
	^ v'.

cls compile: 'parseUnary
	| t v |
	t := self peek.
	(t first = #OP and: [ (t at: 2) = ''+'' or: [ (t at: 2) = ''-'' ] ]) ifTrue: [
		self advance.
		v := self parseUnary.
		(t at: 2) = ''-'' ifTrue: [ ^ self finite: 0.0 - v ] ifFalse: [ ^ v ] ].
	^ self parsePower'.

cls compile: 'parsePower
	| base exponent |
	base := self parsePostfix.
	(errorKind isNil and: [ self peek first = #OP and: [ (self peek at: 2) = ''^'' ] ]) ifTrue: [
		self advance.
		exponent := self parseUnary.
		^ self power: base exp: exponent ].
	^ base'.

cls compile: 'power: base exp: exponent
	| r |
	errorKind isNil ifFalse: [ ^ 0.0 ].
	exponent = 0 ifTrue: [ ^ 1.0 ].
	base = 0 ifTrue: [
		exponent < 0 ifTrue: [ self fail: ''domain''. ^ 0.0 ].
		^ 0.0 ].
	(base < 0 and: [ exponent ~= exponent floor ]) ifTrue: [
		self fail: ''domain''. ^ 0.0 ].
	[ r := base < 0 ifTrue: [ base raisedToInteger: exponent asInteger ] ifFalse: [ base raisedTo: exponent ] ] on: Error do: [ :ex | self fail: ''domain''. ^ 0.0 ].
	^ self finite: r'.

cls compile: 'parsePostfix
	| v tok cont |
	v := self parsePrimary. cont := true.
	[ errorKind isNil and: [ cont ] ] whileTrue: [
		tok := self peek.
		tok first = #BANG ifTrue: [
			self advance.
			v := self factorial: v ]
		ifFalse: [
			tok first = #PERCENT ifTrue: [
				self advance.
				v := self finite: v / 100.0 ]
			ifFalse: [ cont := false ] ] ].
	^ v'.

cls compile: 'factorial: x
	| r |
	(x isNaN or: [ x isInfinite ]) ifTrue: [ self fail: ''overflow''. ^ 0.0 ].
	(x < 0 or: [ x ~= x floor ]) ifTrue: [ self fail: ''domain''. ^ 0.0 ].
	x > 170 ifTrue: [ self fail: ''overflow''. ^ 0.0 ].
	r := 1.0.
	2 to: x truncated do: [ :k | r := r * k ].
	^ self finite: r'.

cls compile: 'parsePrimary
	| t kind name v fns |
	t := self peek. kind := t first.
	kind = #NUMBER ifTrue: [
		self advance.
		^ self finite: (self floatFromToken: (t at: 2)) ].
	kind = #LPAREN ifTrue: [
		self advance.
		v := self parseAdd.
		(errorKind isNil and: [ self peek first ~= #RPAREN ]) ifTrue: [ self fail: ''syntax'' ].
		errorKind isNil ifTrue: [ self advance ].
		^ v ].
	kind = #IDENT ifTrue: [
		name := t at: 2.
		name = ''ans'' ifTrue: [ self advance. ^ self finite: ans ].
		(#(pi e tau phi) includes: name asSymbol) ifTrue: [
			self advance.
			name = ''pi'' ifTrue: [ ^ Float pi ].
			name = ''e'' ifTrue: [ ^ 1.0 exp ].
			name = ''tau'' ifTrue: [ ^ Float pi * 2.0 ].
			^ (1.0 + 5.0 sqrt) / 2.0 ].
		fns := #(sqrt cbrt abs ln log log2 exp sin cos tan asin acos atan sinh cosh tanh asinh acosh atanh floor ceil round).
		(fns includes: name asSymbol) ifTrue: [
			self advance.
			self peek first = #LPAREN ifFalse: [ self fail: ''syntax''. ^ 0.0 ].
			self advance.
			v := self parseAdd.
			(errorKind isNil and: [ self peek first ~= #RPAREN ]) ifTrue: [ self fail: ''syntax'' ].
			errorKind isNil ifTrue: [ self advance ].
			errorKind isNil ifFalse: [ ^ 0.0 ].
			^ self call: name arg: v ].
		self fail: ''syntax''. ^ 0.0 ].
	self fail: ''syntax''.
	^ 0.0'.

cls compile: 'call: name arg: x
	| r rad degFactor |
	degFactor := 180.0 / Float pi.
	r := 0.0.
	[ name = ''sqrt'' ifTrue: [
		x < 0 ifTrue: [ self fail: ''domain'' ] ifFalse: [ r := x sqrt ] ].
	name = ''cbrt'' ifTrue: [
		r := x < 0.0
			ifTrue: [ 0.0 - ((0.0 - x) raisedTo: (1.0 / 3.0)) ]
			ifFalse: [ x raisedTo: (1.0 / 3.0) ] ].
	name = ''abs'' ifTrue: [ r := x abs ].
	name = ''ln'' ifTrue: [
		x <= 0.0 ifTrue: [ self fail: ''domain'' ] ifFalse: [ r := x ln ] ].
	name = ''log'' ifTrue: [
		x <= 0.0 ifTrue: [ self fail: ''domain'' ] ifFalse: [ r := x log ] ].
	name = ''log2'' ifTrue: [
		x <= 0.0 ifTrue: [ self fail: ''domain'' ] ifFalse: [ r := x ln / 2.0 ln ] ].
	name = ''exp'' ifTrue: [ r := x exp ].
	name = ''sin'' ifTrue: [
		rad := deg ifTrue: [ x * (Float pi / 180.0) ] ifFalse: [ x ].
		r := rad sin ].
	name = ''cos'' ifTrue: [
		rad := deg ifTrue: [ x * (Float pi / 180.0) ] ifFalse: [ x ].
		r := rad cos ].
	name = ''tan'' ifTrue: [
		rad := deg ifTrue: [ x * (Float pi / 180.0) ] ifFalse: [ x ].
		r := rad tan ].
	name = ''asin'' ifTrue: [
		(x < -1.0 or: [ x > 1.0 ]) ifTrue: [ self fail: ''domain'' ] ifFalse: [
			r := x arcSin.
			deg ifTrue: [ r := r * degFactor ] ] ].
	name = ''acos'' ifTrue: [
		(x < -1.0 or: [ x > 1.0 ]) ifTrue: [ self fail: ''domain'' ] ifFalse: [
			r := x arcCos.
			deg ifTrue: [ r := r * degFactor ] ] ].
	name = ''atan'' ifTrue: [
		r := x arcTan.
		deg ifTrue: [ r := r * degFactor ] ].
	name = ''sinh'' ifTrue: [
		r := ((x exp) - ((0.0 - x) exp)) / 2.0 ].
	name = ''cosh'' ifTrue: [
		r := ((x exp) + ((0.0 - x) exp)) / 2.0 ].
	name = ''tanh'' ifTrue: [
		| t |
		t := 1.0 - (2.0 / (((x abs * 2.0) exp) + 1.0)).
		r := x < 0.0 ifTrue: [ 0.0 - t ] ifFalse: [ t ] ].
	name = ''asinh'' ifTrue: [
		| ax t |
		ax := x abs.
		t := ax > 100000000.0 ifTrue: [ ax ln + 2.0 ln ] ifFalse: [ (ax + (ax * ax + 1.0) sqrt) ln ].
		r := x < 0.0 ifTrue: [ 0.0 - t ] ifFalse: [ t ] ].
	name = ''acosh'' ifTrue: [
		x < 1.0 ifTrue: [ self fail: ''domain'' ] ifFalse: [
			r := x > 1.0e150
				ifTrue: [ x ln + 2.0 ln ]
				ifFalse: [ (x + ((x - 1.0) sqrt * (x + 1.0) sqrt)) ln ] ] ].
	name = ''atanh'' ifTrue: [
		(x <= -1.0 or: [ x >= 1.0 ]) ifTrue: [ self fail: ''domain'' ] ifFalse: [
			r := 0.5 * ((1.0 + x) / (1.0 - x)) ln ] ].
	name = ''floor'' ifTrue: [ r := x floor asFloat ].
	name = ''ceil'' ifTrue: [ r := x ceiling asFloat ].
	name = ''round'' ifTrue: [ r := x rounded asFloat ] ]
		on: Error do: [ :ex | self fail: ''domain'' ].
	^ self finite: r'.

cls compile: 'format: v
	v = 0 ifTrue: [ ^ ''0'' ].
	(v = v floor and: [ v abs < 1.0e16 ]) ifTrue: [ ^ v floor printString ].
	^ v printString'.

"Top-level CLI / stdin driver."


toChar := [ :n | Character value: n ].

[
	argv := SmalltalkImage current arguments.
	hex := argv last.
	json := String streamContents: [ :out |
		i := 1.
		[ i + 1 <= hex size ] whileTrue: [
			| c1 c2 hi lo |
			c1 := (hex at: i) charCode. c2 := (hex at: i + 1) charCode.
			hi := c1 >= 97 ifTrue: [ c1 - 87 ] ifFalse: [ c1 - 48 ].
			lo := c2 >= 97 ifTrue: [ c2 - 87 ] ifFalse: [ c2 - 48 ].
			out nextPut: (toChar value: (hi * 16 + lo)).
			i := i + 2 ] ].
	argv := STONJSON fromString: json.

	deg := false. ans := 0.0. posList := OrderedCollection new. errorKind := nil.
	i := 1.
	[ i <= argv size ] whileTrue: [
		| a |
		a := argv at: i.
		a = '--deg' ifTrue: [ deg := true ]
		ifFalse: [
			a = '--rad' ifTrue: [ deg := false ]
			ifFalse: [
				a = '--ans' ifTrue: [
					i + 1 > argv size ifTrue: [ errorKind := 'syntax' ] ifFalse: [
						| p v |
						i := i + 1.
						p := cls new.
						v := p parseNumberLiteral: (argv at: i).
						p errorKind isNil ifTrue: [ ans := v ] ifFalse: [ errorKind := 'syntax' ] ] ]
				ifFalse: [ posList add: a ] ] ].
		i := i + 1 ].

	errorKind isNil ifFalse: [
		Stdio stderr nextPutAll: 'Error: '; nextPutAll: errorKind; nextPut: (toChar value: 10); flush.
		SmalltalkImage current exit: 1 ].

	posList isEmpty ifTrue: [
		"Stdin batch mode."
		| bytes input lines done line trimmed parts cmd |
		bytes := Stdio stdin upToEnd.
		input := String streamContents: [ :out | bytes do: [ :b | out nextPut: (toChar value: b) ] ].
		lines := input lines.
		done := false.
		lines do: [ :rawLine |
			done ifFalse: [
				line := rawLine.
				(line notEmpty and: [ line last charCode = 13 ]) ifTrue: [ line := line copyFrom: 1 to: line size - 1 ].
				trimmed := line trimBoth.
				trimmed isEmpty ifTrue: [ done := true ] ifFalse: [
					trimmed first = $# ifTrue: [
						parts := trimmed substrings.
						cmd := parts first asLowercase.
						cmd = '#deg' ifTrue: [ deg := true ].
						cmd = '#rad' ifTrue: [ deg := false ].
						(cmd = '#ans' and: [ parts size >= 2 ]) ifTrue: [
							| p v |
							p := cls new.
							v := p parseNumberLiteral: (parts at: 2).
							(p errorKind isNil and: [ v isNaN not and: [ v isInfinite not ] ]) ifTrue: [ ans := v ] ] ]
					ifFalse: [
						| p val |
						p := cls new.
						val := p evaluate: line ans: ans deg: deg.
						p errorKind isNil
							ifTrue: [
								ans := val.
								Stdio stdout nextPutAll: (p format: val); nextPut: (toChar value: 10); flush ]
							ifFalse: [
								Stdio stdout nextPutAll: 'Error: '; nextPutAll: p errorKind; nextPut: (toChar value: 10); flush ] ] ] ] ].
		Stdio stdout flush.
		SmalltalkImage current exit: 0 ]
	ifFalse: [
		"Single-shot mode."
		| expr p val |
		expr := String streamContents: [ :out |
			posList doWithIndex: [ :item :idx |
				idx > 1 ifTrue: [ out nextPut: $ ].
				out nextPutAll: item ] ].
		p := cls new.
		val := p evaluate: expr ans: ans deg: deg.
		p errorKind isNil
			ifTrue: [
				Stdio stdout nextPutAll: (p format: val); nextPut: (toChar value: 10); flush.
				SmalltalkImage current exit: 0 ]
			ifFalse: [
				Stdio stderr nextPutAll: 'Error: '; nextPutAll: p errorKind; nextPut: (toChar value: 10); flush.
				SmalltalkImage current exit: 1 ] ]
] on: Error do: [ :ex |
	Stdio stderr nextPutAll: 'Error: syntax'; nextPut: (Character value: 10); flush.
	SmalltalkImage current exit: 1 ].
