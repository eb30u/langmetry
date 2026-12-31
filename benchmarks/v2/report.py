"""Read-only analysis and unique export directories."""

import csv
import io
import math
import uuid

from .archive import atomic, digest, dump, require, stable
from .stats import compare
from .workloads import ROOT

# True means smaller values are preferred.
BOARDS = {
    "warm_e2e_ms": True,
    "persistent_ms": True,
    "throughput": False,
    "peak_rss": True,
    "executable_bytes": True,
    "deployment_bytes": True,
    "accuracy": False,
    "core_bytes": True,
    "growth_per_expression": True,
}
INDEPENDENT = {"warm_e2e_ms", "throughput", "peak_rss", "growth_per_expression"}


def eligible(p, r, k):
    if p["origin"] != "measured" or r["metrics"].get(k, {}).get("status") != "ok":
        return False
    return r["status"] in ("indicative", "controlled") or (
        k == "accuracy"
        and r["status"] == "incorrect"
        and p["config"]["mode"] != "official"
    )


def fixed(p):
    return p["config"]["maximum"] == p["config"]["samples"]


def boards(p, rows):
    result = {}
    for k, lower in BOARDS.items():
        entries = []
        for name, r in rows.items():
            if eligible(p, r, k):
                s = r["metrics"][k]["stats"]
                entries.append(
                    dict(
                        name=name,
                        mean=s["mean"],
                        n=s["n"],
                        ci95=s["ci95"],
                        relation="descriptive",
                    )
                )
        entries.sort(key=lambda x: x["mean"], reverse=not lower)
        if k in INDEPENDENT and entries and fixed(p):
            # The leader is selected after observing all means. Cover every possible pair.
            family = math.comb(len(entries), 2)
            first = rows[entries[0]["name"]]["metrics"][k]["raw"]
            for item in entries[1:]:
                other = rows[item["name"]]["metrics"][k]["raw"]
                test = compare(first, other, lower)
                item["test"] = test
                item["relation"] = (
                    "separated"
                    if test["verdict"] == "regressed" and test["p"] < 0.05 / family
                    else "inconclusive"
                )
        result[k] = entries
    return result


def composite(charts, weights):
    require(isinstance(weights, dict), "expected a weight mapping")
    if not weights:
        return {}
    require(
        all(
            k in BOARDS and type(w) in (int, float) and math.isfinite(w) and w > 0
            for k, w in weights.items()
        ),
        "invalid weights",
    )
    require(math.isfinite(sum(weights.values())), "nonfinite total weight")
    values = {k: {e["name"]: e["mean"] for e in charts[k]} for k in weights}
    common = set.intersection(*(set(v) for v in values.values()))
    scores = {name: 0.0 for name in common}
    for k, w in weights.items():
        if not common:
            break
        lo = min(values[k][name] for name in common)
        hi = max(values[k][name] for name in common)
        for name in common:
            f = (values[k][name] - lo) / (hi - lo) if hi != lo else 0.5
            scores[name] += w / sum(weights.values()) * (1 - f if BOARDS[k] else f)
    return scores


def history(current, previous, names):
    timeline = []
    prior = {}
    for run in sorted([*previous, current], key=lambda x: x["plan"]["started"]):
        p = run["plan"]
        identity = digest(
            [
                p[k]
                for k in (
                    "engine",
                    "workloads",
                    "config",
                    "policy",
                    "origin",
                    "plugins",
                )
            ]
            + [stable(p["host"])]
        )
        for name in names:
            if name not in run["results"]:
                continue
            r = run["results"][name]
            entry = dict(
                name=name,
                run=p["id"],
                commit=p["host"]["commit"],
                date=p["started"],
                status=r["status"],
                origin=p["origin"],
                values={},
                changes={},
            )
            record = r["record"]
            token = (
                identity,
                record["versions"],
                record["group"],
                p["inputs"][name]["profile"],
                record.get("build_arguments"),
                record["command"][1:] if "command" in record else None,
            )
            for k, lower in BOARDS.items():
                if not eligible(p, r, k):
                    continue
                m = r["metrics"][k]
                entry["values"][k] = m["stats"]["mean"]
                if name in prior:
                    old, other, old_id = prior[name]
                    change = {"verdict": "incomparable", "baseline": old_id}
                    if (
                        token == old
                        and k in other
                        and fixed(p)
                        and k in INDEPENDENT
                        and record["versions"]
                        and all(record["versions"].values())
                        and p["host"]["commit"]
                    ):
                        change.update(compare(other[k], m["raw"], lower))
                    entry["changes"][k] = change
            prior[name] = (
                token,
                {k: r["metrics"][k]["raw"] for k in entry["values"]},
                p["id"],
            )
            timeline.append(entry)
    return timeline


def table(data):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(
        "engine origin commit mode run host config slug group status warnings metric availability reason n mean ci95 median p99".split()
    )
    p = data["plan"]
    for name, r in data["results"].items():
        for k, m in r["metrics"].items():
            s = m.get("stats", {})
            writer.writerow(
                [
                    p["engine"],
                    p["origin"],
                    p["host"]["commit"],
                    p["config"]["mode"],
                    p["id"],
                    dump(p["host"]),
                    dump(p["config"]),
                    name,
                    r["record"]["group"],
                    r["status"],
                    dump(r["warnings"]),
                    k,
                    m["status"],
                    m.get("reason"),
                    s.get("n"),
                    s.get("mean"),
                    s.get("ci95"),
                    s.get("median"),
                    s.get("p99"),
                ]
            )
    return out.getvalue()


def markdown(data, only=None):
    p = data["plan"]
    lines = [
        f"# {only or 'Implementation measurements'} · {p['engine']} · {p['origin']}",
        f"Run {p['id']} · {p['started']}",
        "",
        "~~~json",
        dump(p["host"]),
        dump(p["config"]),
        "~~~",
        "Observed means only. CI95 refers to the mean. Inconclusive differences do not establish an order.",
    ]
    if only:
        r = data["results"][only]
        lines.extend(
            [
                r["status"],
                "~~~json",
                dump(r["warnings"]),
                dump(r["record"]["versions"]),
                "~~~",
                "",
                "Metric | Mean | CI95 | Evidence",
                "---|---:|---|---",
            ]
        )
        for k, v in r["metrics"].items():
            s = v.get("stats", {})
            lines.append(
                f"{k} | {s.get('mean', '—')} | {s.get('ci95') or '—'} | {v.get('reason', v['status'])}"
            )
    else:
        lines.extend(
            ["", "Implementation | Group | Validity | Notes", "---|---|---|---"]
        )
        for name, r in data["results"].items():
            lines.append(
                f"[{name}](languages/{name}.md) | {r['record']['group']} | {r['status']} | {', '.join(r['warnings']).replace('|', '/')}"
            )
        for group, charts in data["boards"].items():
            lines.extend(["", f"## {group}"])
            for k, entries in charts.items():
                if entries:
                    lines.extend(
                        [
                            "",
                            f"### {k}",
                            "",
                            "Implementation | n | Mean | CI95 | vs first",
                            "---|---:|---:|---|---",
                        ]
                    )
                    lines.extend(
                        f"{x['name']} | {x['n']} | {x['mean']:.7g} | {x['ci95'] or '—'} | {x['relation']}"
                        for x in entries
                    )
        if data["weights"]:
            lines.extend(
                [
                    "",
                    "## Optional preference score",
                    dump(data["weights"]),
                    dump(data["scores"]),
                ]
            )
    lines.extend(
        ["", "## History", "~~~json", *(dump(x) for x in data["history"]), "~~~"]
    )
    return "\n".join(lines)


def publish(folder, current, previous, names, weights):
    p = current["plan"]
    names = names or list(current["results"])
    require(
        set(names) <= current["results"].keys() and len(set(names)) == len(names),
        "unknown or duplicate selection",
    )
    rows = {name: current["results"][name] for name in names}
    groups = {"all": rows}
    for name, r in rows.items():
        groups.setdefault(r["record"]["group"], {})[name] = r
    charts = {k: boards(p, v) for k, v in groups.items()}
    data = dict(
        plan=p,
        results=rows,
        boards=charts,
        history=history(current, previous, names),
        weights=weights,
        scores=composite(charts["all"], weights),
    )
    target = folder / "exports" / uuid.uuid4().hex
    target.mkdir(parents=True)
    atomic(target / "report.json", dump(data))
    atomic(target / "report.csv", table(data))
    atomic(target / "README.md", markdown(data))
    hist = {name: [] for name in names}
    for x in data["history"]:
        hist[x["name"]].append(x)
    for name in rows:
        atomic(
            target / "languages" / (name + ".md"),
            markdown({**data, "history": hist[name]}, name),
        )
    view = {
        **data,
        "results": {
            k: dict(
                status=r["status"],
                warnings=r["warnings"],
                group=r["record"]["group"],
                metrics={
                    key: {a: b for a, b in v.items() if a != "raw"}
                    for key, v in r["metrics"].items()
                },
            )
            for k, r in rows.items()
        },
    }
    template = (ROOT / "website/benchmarks.html").read_text(encoding="utf8")
    atomic(
        target / "index.html",
        template.replace("/*DATA*/null", dump(view).replace("<", r"\u003c")),
    )
    return target
