"""Supplementary untimed Windows checks. Run from repository root."""

import hashlib, json, shutil, subprocess, sys
from pathlib import Path
from . import validation35 as g, science

B = "rust python java javascript haskell c3 pony imba squirrel standard-ml scheme common-lisp teal moonscript sibilant".split()
C = (
    B
    + " beanshell rhai nushell koka ada d dart fortran freebasic go nim odin pascal zig".split()
)


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def cohort(root, stage):
    if stage == "B":
        return B
    if root.name in ("inventory352", "diagnostic352"):
        full = C + ["lua"]
        if len(set(full)) != 30 or len(full) != 30:
            raise ValueError("cohort")
        return full
    return C


def addendum(root):
    if root.name in ("inventory352", "diagnostic352"):
        return sha(Path("docs/v3/STATIC_352.md"))
    return sha(
        Path(
            "docs/v3/STATIC_STAGES_V35.md"
            if root.name == "expanded"
            else "docs/v3/STATIC_FIX_V35.md"
        )
    )


def collect(k, keys):
    p = Path("implementations", k).resolve()
    m = json.loads((p / "meta.json").read_text(encoding="utf-8-sig"))
    src = p / m["source"]
    cmd = m["run"][0].copy()
    exe = p / cmd[0]
    if not exe.is_file():
        exe = Path(shutil.which(cmd[0]))
    if k != "scheme":
        cmd[0] = str(exe)
    inputs = [src, p / "meta.json", exe] + [
        p / x
        for x in cmd[1:] + ["Calc.class", "calc.exe", "sq-double.exe"]
        if (p / x).is_file()
    ]
    files = [sha(f) for f in inputs]
    calls = []

    def call(args, data=""):
        r = subprocess.run(
            cmd + args,
            cwd=p,
            input=data,
            capture_output=True,
            text=True,
            errors="replace",
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=100,
        )
        calls.append([args, data, r.returncode, r.stdout, r.stderr])
        return r.returncode, r.stdout.splitlines(), r.stderr.splitlines()

    samples = score(call, keys, src.stat().st_size)
    if files != [sha(f) for f in inputs]:
        raise ValueError("input changed")
    return dict(language=k, samples=samples, files=files, calls=calls)


def score(call, keys, size):
    sys.path.insert(0, str(Path("tests").resolve()))
    from verify_v35 import vectors, ok

    samples = {"core_bytes": [size]}
    if "accuracy" in keys:
        rows = [v for v in vectors if v["expr"].strip()]
        if len(rows) != 135 or len(vectors) != 136:
            raise ValueError("vector set")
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
        rc, out, err = call([], data)
        good = not rc and not err and len(out) == len(rows)
        samples["accuracy"] = [
            int(good and ok(out[i], v)) for i, v in enumerate(rows)
        ] + [int(call([""]) == (1, [], ["Error: syntax"]))]
    if "numeric" in keys:
        rc, out, err = call([], "".join(x + "\n" for x, _ in science.CASES.values()))
        if rc or err or len(out) != len(science.CASES):
            samples["numeric"] = [0]
        else:
            samples["numeric"] = [
                r["passed"]
                for r in science.evaluate_pass(
                    dict(hash=science.numeric_hash(), lines=out)
                )
                if r["scope"] == "required"
            ]
    return samples


def replay(k, keys, record):
    folder = Path("implementations", k)
    meta = folder / "meta.json"
    source = folder / json.loads(meta.read_text(encoding="utf-8-sig"))["source"]
    if record["files"][:2] != [sha(source), sha(meta)]:
        raise ValueError("source or manifest drift")
    calls = iter(record["calls"])

    def read(args, stdin=""):
        entry = next(calls, None)
        if not entry or entry[:2] != [args, stdin] or len(entry) != 5:
            raise ValueError("workload mismatch")
        return entry[2], entry[3].splitlines(), entry[4].splitlines()

    actual = score(read, keys, source.stat().st_size)
    if actual != record["samples"] or next(calls, False) is not False:
        raise ValueError("supplemental transcript mismatch")
    return actual


def summarize(root, stage, keys):
    rows = []
    for k in cohort(root, stage):
        sessions = []
        for i in [0, 2, 4]:
            f = root / stage / str(i) / (k + ".json")
            r = json.loads(f.read_text())
            if (
                r["language"] != k
                or r["offset"] != i
                or r["stage"] != stage
                or r["policy"] != g.POLICY
                or r["addendum"] != addendum(root)
            ):
                raise ValueError("record")
            sessions.append(
                dict(
                    id=sha(f),
                    cohort=tuple(r["files"]),
                    evidence=sha(f),
                    policy=g.POLICY,
                    samples=replay(k, keys, r),
                    valid=True,
                    unsupported=[],
                )
            )
        for key in keys:
            for s in sessions:
                s["valid"] = key != "numeric" or all(s["samples"].get("accuracy", []))
            rows.append(
                dict(
                    language=k,
                    stage=stage,
                    supplement_sha256=addendum(root),
                    source_sha256=sessions[0]["cohort"][0],
                    unit="bytes" if key == "core_bytes" else "fraction",
                    **g.grade(key, sessions)
                )
            )
    return rows


def admitted(rows):
    return [
        key
        for key in ("accuracy", "numeric", "core_bytes")
        if any(r["metric"] == key for r in rows)
        and all(r["collect_next"] for r in rows if r["metric"] == key)
    ]


if __name__ == "__main__":
    root = Path(sys.argv[1])
    if root.name not in ("inventory352", "diagnostic352", "diagnostic351"):
        raise ValueError("use diagnostic351")
    stage = sys.argv[2]
    off = int(sys.argv[3])
    prior = [json.loads(line) for line in Path(sys.argv[4]).read_text().splitlines()]
    keys = admitted(prior)
    if stage == "C":
        parent = {"inventory352": "expanded", "diagnostic352": "diagnostic351"}.get(
            root.name, root.name
        )
        keys = admitted(summarize(root.parent / parent, "B", keys))
    if stage not in ("B", "C") or off not in (0, 2, 4) or "core_bytes" not in keys:
        raise ValueError("gate")
    folder = root / stage / str(off)
    folder.mkdir(parents=True)
    order = cohort(root, stage)
    for k in order[off:] + order[:off]:
        row = collect(k, keys)
        row.update(stage=stage, offset=off, policy=g.POLICY, addendum=addendum(root))
        (folder / (k + ".json")).write_text(json.dumps(row))
        print(k, {a: sum(b) for a, b in row["samples"].items()}, flush=True)
