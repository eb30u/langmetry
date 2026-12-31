from pathlib import Path
import hashlib, json, zipfile, re, os, platform, sys, csv
import pyarrow.parquet as pq

if not __debug__:
    raise SystemExit("Run with assertions enabled")
if len(sys.argv) not in (2, 3) or len(sys.argv) == 3 and sys.argv[2] != "--website":
    raise SystemExit("Usage: python scripts/check_beta35.py BUNDLE [--website]")
base = Path(sys.argv[1])
sums = json.loads((base / "checksums/sha256.json").read_text())
assert set(sums) == {
    p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file()
} - {"checksums/sha256.json"}
data = {}
private = [
    s.lower() for s in [platform.node(), os.environ.get("USERNAME", "")] if len(s) > 3
]
for k, h in sums.items():
    p = base / k
    assert hashlib.sha256(p.read_bytes()).hexdigest() == h
    if p.suffix == ".parquet":
        assert pq.read_table(p).to_pylist() == [
            json.loads(l)
            for l in (base / "jsonl" / (p.stem + ".jsonl"))
            .read_text(encoding="utf8")
            .splitlines()
        ]
        continue
    t = p.read_text(encoding="utf-8-sig")
    assert not any(s in t.lower() for s in private), k
    assert not re.search(
        r"(?i)(?:[a-z]:[\\/](?:users|polycalc|windows)|/home/|/mnt/[a-z]/|sk-[A-Za-z0-9]{20,}|ghp_\w{20,}|Bearer [\w.-]{16,})",
        t,
    ), k
    if p.suffix == ".jsonl":
        data[p.stem] = [json.loads(l) for l in t.splitlines()]
for k, v in data.items():
    with (base / "csv" / (k + ".csv")).open(encoding="utf8", newline="") as f:
        assert list(csv.DictReader(f)) == [
            {key: "" if value is None else str(value) for key, value in r.items()}
            for r in v
        ], k
for r in data["languages"]:
    assert re.fullmatch("[a-z0-9][a-z0-9._-]*", r["language"])
    p = Path("implementations", r["language"], r["source"])
    assert p.resolve().is_relative_to(Path("implementations", r["language"]).resolve())
    assert hashlib.sha256(p.read_bytes()).hexdigest() == r["source_sha256"]
for k in ["inventory352", "diagnostic352"]:
    assert len(set(r["language"] for r in data[k])) == 30
    assert all(r["status"] == "Stable" for r in data[k])
assert json.loads((base / "metadata/manifest.json").read_text())["rows"] == {
    k: len(v) for k, v in data.items()
}
print(len(sums), len(data), len(data["languages"]), "bundle consistency checks passed")
if len(sys.argv) > 2:
    out = Path("website")
    js = json.dumps(
        {k: data[k] for k in ("languages", "validation", "diagnostic352")},
        separators=(",", ":"),
    ).replace("<", "\\u003c")
    (out / "explorer-data.js").write_text(
        "window.POLYCALC = " + js + ";\n", encoding="utf8"
    )
    with zipfile.ZipFile(out / "polycalc-beta.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(base.rglob("*")):
            if p.is_file():
                z.write(p, Path("v0.1-beta") / p.relative_to(base))
    with zipfile.ZipFile(out / "polycalc-beta.zip") as z:
        assert z.testzip() is None
