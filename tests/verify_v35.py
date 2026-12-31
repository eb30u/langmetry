import sys
import json
import math
import subprocess as sp
import hashlib
import time
from pathlib import Path

root = Path.cwd()
sys.path.insert(0, str(root / "tests"))
from random_cases import generate_cases  # noqa: E402

d = root / "work" / "v35"
vectors = [
    v
    for f in sorted(Path("tests/vectors").glob("*.json"))
    for v in json.loads(f.read_text(encoding="utf-8-sig"))
]
cases = []
seen = set()
for v in generate_cases(4000, 1500):
    if "expected" in v and v["expr"] not in seen:
        seen.add(v["expr"])
        cases.append(v)
        if len(cases) == 1000:
            break
assert len(cases) == 1000
extras = [
    dict(expr=x, error=e)
    for x, e in [
        ("171!", "overflow"),
        ("(-1)^.3", "domain"),
        ("1/0", "division by zero"),
        ("1+", "syntax"),
        ("2 3", "syntax"),
        ("0^-1", "domain"),
    ]
] + [
    dict(expr=x, expected=y)
    for x, y in [
        ("2^3^2", 512),
        ("-2^2", -4),
        ("2^-3", 0.125),
        ("2e", 2 * math.e),
        ("round(-2.5)", -3),
        ("170!", math.factorial(170)),
        ("1e-5", 1e-5),
    ]
]


def ok(s, v):
    if "error" in v:
        return s == "Error: " + v["error"]
    try:
        x = float(s)
        return math.isfinite(x) and abs(x - v["expected"]) <= v.get(
            "tolerance", 1e-9
        ) * max(1, abs(v["expected"]))
    except ValueError:
        return False


def verify(k, replay=None):
    if not __import__("re").fullmatch("[a-z0-9][a-z0-9._-]*", k):
        raise ValueError("invalid slug")
    p = (root / "implementations" / k).resolve()
    m = json.loads((p / "meta.json").read_text(encoding="utf-8-sig"))
    dest = d / "evidence" / k / str(time.time_ns())
    if replay is None:
        dest.mkdir(parents=True)
    else:
        saved = iter(replay)
    cmd = m["run"][0]
    if cmd[0].startswith("./"):
        cmd[0] = str(p / cmd[0])
    log = []

    def call(args, stdin=""):
        if replay is not None:
            recorded, rc, out, err = next(saved)
            if recorded != args:
                raise ValueError("CLI transcript order mismatch")
            return rc, out.splitlines(), err.splitlines()
        r = sp.run(
            cmd + args,
            input=stdin,
            text=True,
            capture_output=True,
            cwd=p,
            timeout=100,
            creationflags=getattr(sp, "CREATE_NO_WINDOW", 0),
            errors="replace",
        )
        log.append([args, r.returncode, r.stdout, r.stderr])
        return r.returncode, r.stdout.splitlines(), r.stderr.splitlines()

    errors = []
    total = 0
    for j, group in enumerate([vectors, extras, cases]):
        rows = [v for v in group if v["expr"].strip()]
        data = "".join(
            "#"
            + v.get("mode", "rad")
            + "\n#ans "
            + str(v.get("ans", 0))
            + "\n"
            + v["expr"]
            + "\n"
            for v in rows
        )
        code, out, err = call([], data)
        if code or err or len(rows) != len(out):
            errors.append(("stream", j, code, len(rows), len(out), err[:1]))
        for i, v in enumerate(rows):
            total += 1
            if i >= len(out) or not ok(out[i], v):
                errors.append((v, out[i : i + 1]))
        if errors and (len(errors) > 12 or code):
            break
    if len(errors) < 13:
        for args, want in [
            ([""], ["Error: syntax"]),
            (["-2^2"], ["-4"]),
            (["--deg", "sin(90)"], ["1"]),
            (["sin(90)", "--deg"], ["1"]),
            (["ans+1", "--ans", "3"], ["4"]),
            (["--ans", "3", "ans+1"], ["4"]),
            (["1/0"], ["Error: division by zero"]),
            (["sqrt(-1)"], ["Error: domain"]),
            (["171!"], ["Error: overflow"]),
            (["2 3"], ["Error: syntax"]),
        ]:
            code, out, err = call(args)
            total += 1
            if want[0].startswith("Error"):
                good = code == 1 and err == want and not out
            else:
                good = (
                    code == 0
                    and not err
                    and len(out) == 1
                    and ok(out[0], dict(expected=float(want[0])))
                )
            if not good:
                errors.append((args, code, out[:1], err[:1]))
        code, out, err = call([], "3\nans*2\n1/0\nans+1\n\n99\n")
        total += 1
        if (
            code
            or err
            or len(out) != 4
            or out[2] != "Error: division by zero"
            or not all(
                ok(out[i], dict(expected=y)) for i, y in [(0, 3), (1, 6), (3, 7)]
            )
        ):
            errors.append(("ans", out))
    # These regressions are additional to the common acceptance suite.
    if k == "fish":
        code, out, err = call(["--ans", "-00", "0^ans"])
        total += 1
        if (
            code
            or err
            or out != ["1"]
            or call([], "1/00\n") != (0, ["Error: division by zero"], [])
        ):
            errors.append(("multi-digit zero", out))
    if k == "nickle":
        code, out, err = call([], "(-1.0001)^10001\n(-1.0001)^-10002\n")
        total += 1
        if (
            code
            or err
            or len(out) != 2
            or not all(
                ok(x, dict(expected=(-1.0001) ** n))
                for x, n in zip(out, [10001, -10002])
            )
        ):
            errors.append(("large exponent near unity", out))
    if k == "pike":
        code, out, err = call([], "#deg\ntan(90)\ntan(-270)\ntan(45)\n")
        total += 1
        if (
            code
            or err
            or len(out) != 3
            or out[:2] != ["Error: domain"] * 2
            or not ok(out[2], dict(expected=1))
        ):
            errors.append(("degree tangent poles", out))
    if k == "ring":
        code, out, err = call([], "1e-309\n5e-324\n")
        total += 1
        if (
            code
            or err
            or len(out) != 2
            or any(float(x) != y for x, y in zip(out, [1e-309, 5e-324]))
        ):
            errors.append(("subnormal exponent", out))
    if k == "fantom":
        code, out, err = call([], "#deg 1+\nsin(90)\n#ans 5 1+\nans\n")
        total += 1
        if (
            code
            or err
            or len(out) != 4
            or out[0] != "Error: syntax"
            or out[2] != out[0]
            or not ok(out[1], dict(expected=math.sin(90)))
            or out[3] != out[1]
        ):
            errors.append(("invalid directive state", out))
    src = {
        f: hashlib.sha256((p / f).read_bytes()).hexdigest()
        for f in m.get("source_files", [m["source"]])
    }
    info = dict(
        language=k,
        passed=not errors,
        tests=total,
        static=len(vectors),
        randomized=len(cases),
        seed=1500,
        sources=src,
        failures=errors,
    )
    if replay is not None:
        if next(saved, None) is not None:
            raise ValueError("trailing calls")
        return info
    (dest / "results.json").write_text(json.dumps(info))
    (dest / "calls.json").write_text(json.dumps(log))
    print(k, total, len(errors), str(errors[:3])[:400], flush=True)

    return not errors


def audit():
    """Rescore archived output. Historical logs did not capture stdin bytes."""
    index = json.loads((root / "registry/correctness-v35.json").read_text())
    if not index:
        raise ValueError("empty evidence index")
    total = 0
    for k, ref in index.items():
        if not __import__("re").fullmatch("[a-z0-9][a-z0-9._-]*", k):
            raise ValueError("invalid evidence key")
        record = next(
            (
                p
                for p in (d / "evidence" / k).glob("*/calls.json")
                if hashlib.sha256(p.read_bytes()).hexdigest()
                == ref["transcript_sha256"]
            ),
            None,
        )
        if record is None:
            raise ValueError("missing private transcript for " + k)
        info = verify(k, json.loads(record.read_bytes()))
        meta = root / "implementations" / k / "meta.json"
        if (
            not info["passed"]
            or any(ref[field] != value for field, value in info.items())
            or hashlib.sha256(meta.read_bytes()).hexdigest() != ref["meta_sha256"]
        ):
            raise ValueError("stale or mismatched evidence for " + k)
        total += info["tests"]
    print(len(index), "passing transcripts rescored,", total, "checks")


if __name__ == "__main__":
    if sys.argv[1:] == ["--audit"]:
        audit()
        sys.exit(0)
    success = len(sys.argv) > 1
    for k in sys.argv[1:]:
        try:
            success = verify(k) and success
        except Exception as e:
            print(k, str(e)[:180], flush=True)
            success = False
    sys.exit(0 if success else 1)
