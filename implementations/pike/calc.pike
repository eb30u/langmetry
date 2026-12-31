// Pike 8.0. The scanner holds one lookahead token for the Pratt parser.
#pike 8.0
float answer;
int degrees;
string input, token;
int cursor;
int digit(int c) { return c >= '0' && c <= '9'; }
int letter(int c) { return c >= 'a' && c <= 'z'; }

float checked(float x) {
    if (!(abs(x)<Math.inf)) throw("overflow");
    return x;
}

int at(int i) { return i<sizeof(input)?input[i]:0; }

void scan() {
    while (cursor<sizeof(input) && has_value(" \t\r\n\v\f",at(cursor))) cursor++;
    int start=cursor;
    if (start==sizeof(input)) {token=""; return;}
    int c=input[cursor++];
    if (digit(c) || c=='.') {
        if (c=='.' && !digit(at(cursor))) throw("syntax");
        while (digit(at(cursor))) cursor++;
        if (c!='.' && at(cursor)=='.') {
            cursor++;
            while (digit(at(cursor))) cursor++;
        }
        if (at(cursor)=='e') {
            int j=cursor+1;
            if (at(j)=='+' || at(j)=='-') j++;
            if (digit(at(j))) {
                cursor=j;
                while (digit(at(cursor))) cursor++;
            }
        }
    } else if (letter(c)) {
        while (letter(at(cursor))) cursor++;
        if (input[start..cursor-1]=="log" && at(cursor)=='2') cursor++;
    }
    token=input[start..cursor-1];
}

float mathfn(string name,float x) {
    float a=abs(x), sign=x<0 ? -1.0 : 1.0;
    float unit=degrees ? Math.pi/180.0 : 1.0;
    switch(name) {
    case "sqrt": if(x<0) throw("domain"); return sqrt(x);
    case "cbrt": return sign*pow(a,1.0/3);
    case "abs": return a;
    case "exp": return exp(x);
    case "ln": case "log": case "log2":
        if(x<=0) throw("domain");
        return log(x)/(name=="ln"?1.0:log(name=="log"?10.0:2.0));
    case "sin": return sin(x*unit);
    case "cos": return cos(x*unit);
    case "tan":
        if(degrees && abs(x)%180.0==90.0) throw("domain");
        return tan(x*unit);
    case "asin": case "acos":
        if(a>1) throw("domain");
        return (name=="asin"?asin(x):acos(x))/unit;
    case "atan": return atan(x)/unit;
    case "sinh": return sinh(x);
    case "cosh": return cosh(x);
    case "tanh": return tanh(x);
    case "asinh": return sign*(a>1e150?log(a)+log(2.0):log(a+sqrt(1.0+a*a)));
    case "acosh": if(x<1) throw("domain"); return x>1e150?log(x)+log(2.0):log(x+sqrt(x*x-1.0));
    case "atanh": if(a>=1) throw("domain"); return 0.5*log((1+x)/(1-x));
    case "floor": return floor(x);
    case "ceil": return ceil(x);
    case "round": return sign*floor(a+0.5);
    }
    throw("syntax");
}

float prefix() {
    if(!sizeof(token)) throw("syntax");
    string t=token;
    scan();
    switch(t) {
    case "+": return expression(30);
    case "-": return -expression(30);
    case "ans": return answer;
    case "pi": return Math.pi;
    case "e": return Math.e;
    case "tau": return 2*Math.pi;
    case "phi": return (1+sqrt(5.0))/2;
    case "(": break;
    default:
        if(digit(t[0]) || t[0]=='.') return (float)t;
        if(!letter(t[0]) || token!="(") throw("syntax");
        scan();
    }
    float x=expression(0);
    if(token!=")") throw("syntax");
    scan();
    return t=="("?x:mathfn(t,x);
}

mapping(string:int) binding=(["+":10,"-":10,"*":20,"/":20,"mod":20,"^":40,"!":50,"%":50]);
float expression(int minbp) {
    float x=checked(prefix());
    while (sizeof(token)) {
        string op=token;
        int implicit=!binding[op] && (letter(op[0]) || op=="(");
        int bp=implicit?20:binding[op];
        if (!bp || bp<minbp) break;
        if(implicit) op="*"; else scan();
        if(op=="!") {
            if(x<0 || floor(x)!=x) throw("domain");
            if(x>170) throw("overflow");
            int n=(int)x;
            x=1.0;
            while(n>1) x*=n--;
        } else if(op=="%") x/=100.0;
        else {
            float y=expression(op=="^"?bp:bp+1);
            if((op=="/" || op=="mod") && y==0.0) throw("division by zero");
            switch(op) {
            case "+": x+=y; break;
            case "-": x-=y; break;
            case "*": x*=y; break;
            case "/": x/=y; break;
            case "mod": x=(x<0?-1:1)*(abs(x)%abs(y)); break;
            case "^":
                if((x==0.0 && y<0) || (x<0 && y!=floor(y))) throw("domain");
                x=y==0.0?1.0:pow(x,y);
            }
        }
        checked(x);
    }
    return x;
}

float number(string text) {
    input=lower_case(text); cursor=0; scan();
    int sign=token=="-"?-1:1;
    if(token=="-" || token=="+") scan();
    if(!sizeof(token) || (!digit(token[0]) && token[0]!='.')) throw("syntax");
    float x=checked((float)token);
    scan();
    if(sizeof(token)) throw("syntax");
    return sign*x;
}

void process(string text,int batch) {
    if(batch && text=="#rad") {degrees=0;return;}
    if(batch && text=="#deg") {degrees=1;return;}
    if(batch && has_prefix(text,"#ans ")) {answer=number(text[5..]);return;}
    input=lower_case(text); cursor=0; scan();
    float x=expression(0);
    if(sizeof(token)) throw("syntax");
    answer=x;
    write("%.17g\n",x);
}

string errorline(mixed err) {return "Error: "+(stringp(err)?err:"overflow")+"\n";}
int main(int argc,array(string) argv) {
    string expr;
    mixed err=catch {
        for(int i=1;i<argc;i++) {
            if(argv[i]=="--deg") degrees=1;
            else if(argv[i]=="--ans" && i+1<argc) answer=number(argv[++i]);
            else if(stringp(expr)) throw("syntax");
            else expr=argv[i];
        }
        if(stringp(expr)) process(expr,0);
    };
    if(err) {werror(errorline(err));return 1;}
    if(!stringp(expr)) {
        string line;
        while(stringp(line=Stdio.stdin->gets())) {
            line=String.trim_all_whites(line);
            if(!sizeof(line)) break;
            err=catch {process(line,1);};
            if(err) write(errorline(err));
        }
    }
    return 0;
}
