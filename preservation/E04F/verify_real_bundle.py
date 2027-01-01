"""In-process real pyarrow verification of tools/v36/verify_archive.py on real v0.1 bundle.

Offline only: fetches HEAD blobs via read-only git cat-file BEFORE blocking subprocess,
socket and urlopen; runs zero calculators/probes/builds/network. Uses temp dirs cleaned up
automatically and never writes to datasets/, implementations/ or frozen files.
"""
from __future__ import annotations

import contextlib
import csv
import io
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
from unittest import mock

import pyarrow as pa
import pyarrow.parquet as pq

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from tools.v36 import verify_archive as va  # noqa: E402


def to_lf(b: bytes) -> bytes:
    return b.replace(b"\r\n", b"\n")


def to_crlf(b: bytes) -> bytes:
    return to_lf(b).replace(b"\n", b"\r\n")


def random_mixed(b: bytes) -> bytes:
    parts = to_lf(b).split(b"\n")
    return b"".join(
        part + (b"" if i == len(parts) - 1 else (b"\r\n" if (i + 1) % 2 == 0 else b"\n"))
        for i, part in enumerate(parts)
    )


def read_git_blobs(rels: list[str]) -> dict[str, bytes]:
    p = subprocess.Popen(["git", "cat-file", "--batch"], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    out, _ = p.communicate("".join(f"HEAD:{r}\n" for r in rels).encode("utf-8"))
    pos = 0
    res = {}
    for r in rels:
        nl = out.index(b"\n", pos)
        hdr = out[pos:nl].decode("ascii")
        pos = nl + 1
        if hdr.endswith("missing"):
            continue
        size = int(hdr.rsplit(" ", 1)[1])
        res[r] = out[pos:pos + size]
        pos += size + 1
    return res


def run_cli(bundle: pathlib.Path, repo_root: pathlib.Path, extra=()):
    out, err = io.StringIO(), io.StringIO()
    argv = [str(bundle), "--repo-root", str(repo_root), *extra]
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = va.main(argv)
    return rc, out.getvalue(), err.getvalue()


def main() -> int:
    # Gather blobs before blocking subprocesses
    sums_rel = "datasets/v0.1-beta/checksums/sha256.json"
    sums = json.loads((ROOT / sums_rel).read_text(encoding="utf-8"))
    bundle_rels = sorted([f"datasets/v0.1-beta/{k}" for k in sums] + [sums_rel])
    langs = [json.loads(l) for l in (ROOT / "datasets/v0.1-beta/jsonl/languages.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    src_rels = sorted({f"implementations/{r['language']}/{r['source']}" for r in langs})
    blobs = read_git_blobs(bundle_rels + src_rels)
    assert len(blobs) == len(bundle_rels) + len(src_rels)

    evidence = {"verifier_version": va.ARCHIVE_VERIFIER_VERSION, "layouts": {}, "negative_controls": {}, "direct_verify_bundle_call": {}}
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="e04f_real_verify_"))
    try:
        # Block ALL subprocesses, sockets, urlopen and any calculator/probe launches during validation.
        with mock.patch("subprocess.Popen", side_effect=AssertionError("Popen forbidden")), \
             mock.patch("subprocess.run", side_effect=AssertionError("subprocess.run forbidden")), \
             mock.patch("socket.socket", side_effect=AssertionError("socket forbidden")), \
             mock.patch("urllib.request.urlopen", side_effect=AssertionError("urlopen forbidden")):

            # Direct API call using lazy pyarrow default reader on real worktree bundle (repo_root real)
            direct = va.verify_bundle(ROOT / "datasets/v0.1-beta", expected_sums_sha256=va.PINNED_V01_SUMS_SHA256)
            evidence["direct_verify_bundle_call"] = direct
            assert direct["manifest_hashes_matched"] == 91 and direct["manifest_hashes_total"] == 91
            assert direct["parquet_exact_sha256"] == 20 and direct["tables_checked"] == 20 and direct["total_rows_checked"] == 16799

            def build_layout(name: str, bundle_transform, src_transform) -> pathlib.Path:
                base = tmp / name
                bdir = base / "datasets" / "v0.1-beta"
                rdir = base
                for rel in bundle_rels:
                    rel_inner = rel[len("datasets/v0.1-beta/"):]
                    content = blobs[rel]
                    if not rel_inner.endswith(".parquet"):
                        content = bundle_transform(content)
                    dst = bdir / rel_inner
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(content)
                for srel in src_rels:
                    dst = rdir / srel
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(src_transform(blobs[srel]))
                return base

            base_lf = build_layout("pure_lf", to_lf, to_lf)
            base_crlf = build_layout("pure_crlf", to_crlf, to_crlf)
            base_mix = build_layout("random_mixed_bundle", random_mixed, to_lf)

            for name, bdir_root, expected_live in (
                ("pure_lf_head_blobs", base_lf, 58),
                ("pure_crlf_head_blobs", base_crlf, 30),
                ("random_mixed_bundle_layout", base_mix, 58),
            ):
                bdir = bdir_root / "datasets" / "v0.1-beta"
                rc, out, err = run_cli(bdir, bdir_root)
                evidence["layouts"][name] = {"rc": rc, "stdout": out, "stderr": err}
                assert rc == 0 and "matched=91/91" in out and "V01_BUNDLE_INTEGRITY PASS" in out, (name, rc, err)
                assert f"matches={expected_live}/90" in out, (name, expected_live, out)

            # Current worktree copy + real repo_root for live sources (read-only)
            wt_copy = tmp / "current_worktree_bundle_copy" / "datasets" / "v0.1-beta"
            shutil.copytree(ROOT / "datasets" / "v0.1-beta", wt_copy)
            rc, out, err = run_cli(wt_copy, ROOT)
            evidence["layouts"]["current_worktree_bundle_copy_real_repo_sources"] = {"rc": rc, "stdout": out, "stderr": err}
            assert rc == 0 and "matched=91/91" in out

            # Strict live sources on clean LF layout must FAIL (no false PASS on clean checkout)
            rc, out, err = run_cli(base_lf / "datasets" / "v0.1-beta", base_lf, ["--strict-live-sources"])
            evidence["strict_live_sources_on_clean_lf_layout"] = {"rc": rc, "stdout": out, "stderr": err}
            assert rc == 1 and "PASS" not in out and "FAIL" in err

            # Negative controls on isolated copies of pure-LF real bundle (each independent fresh copy)
            def fresh_lf_copy(label: str) -> tuple[pathlib.Path, pathlib.Path]:
                root = tmp / f"neg_{label}"
                shutil.copytree(base_lf, root)
                return root / "datasets" / "v0.1-beta", root

            # NC1: E04R sharpest counterexample — edit METHODOLOGY.md 3.5.0 -> 9.9.9 on LF layout
            bdir, rdir = fresh_lf_copy("mixed_md_tamper")
            clean_rc, clean_out, _ = run_cli(bdir, rdir)
            mp = bdir / "METHODOLOGY.md"
            mp.write_bytes(mp.read_bytes().replace(b"3.5.0", b"9.9.9"))
            rc, out, err = run_cli(bdir, rdir)
            evidence["negative_controls"]["methodology_md_text_tamper_lf_layout"] = {
                "baseline_stdout_identical_to_old_bug_output": clean_rc == 0,
                "tamper_rc": rc, "tamper_stdout": out, "tamper_stderr": err,
            }
            assert clean_rc == 0 and rc == 1 and "PASS" not in out and "FAIL" in err

            # NC2: static_stages md tamper (line 8 mixed doc)
            bdir, rdir = fresh_lf_copy("static_md_tamper")
            sp = bdir / "STATIC_STAGES_V35.md"
            sp.write_bytes(sp.read_bytes().replace(b"Stage", b"Stagex", 1) if b"Stage" in sp.read_bytes() else sp.read_bytes() + b" ")
            rc, out, err = run_cli(bdir, rdir)
            evidence["negative_controls"]["static_stages_md_tamper"] = {"rc": rc, "stderr": err[:300]}
            assert rc == 1 and "PASS" not in out

            # NC3: schema int64 -> double declaration change
            bdir, rdir = fresh_lf_copy("schema_type_change")
            sc_p = bdir / "schemas" / "languages.json"
            sc = json.loads(sc_p.read_text(encoding="utf-8"))
            sc["tests"] = "double"
            sc_p.write_bytes(json.dumps(sc, sort_keys=True, indent=2).encode("utf-8") + b"\n")
            rc, out, err = run_cli(bdir, rdir)
            evidence["negative_controls"]["schema_int64_to_double"] = {"rc": rc, "stderr": err[:300]}
            assert rc == 1 and "PASS" not in out

            # NC4: arbitrary bundle CHANGELOG.md edit
            bdir, rdir = fresh_lf_copy("changelog_tamper")
            ch_p = bdir / "CHANGELOG.md"
            ch_p.write_bytes(ch_p.read_bytes() + b"\nTampered extra line.\n")
            rc, out, err = run_cli(bdir, rdir)
            evidence["negative_controls"]["bundle_changelog_md_tamper"] = {"rc": rc, "stderr": err[:300]}
            assert rc == 1

            # NC5: metadata/manifest.json policy field tamper
            bdir, rdir = fresh_lf_copy("manifest_policy_tamper")
            mf_p = bdir / "metadata" / "manifest.json"
            mf = json.loads(mf_p.read_text(encoding="utf-8"))
            mf["policy"] = "0" * 64
            mf_p.write_bytes((json.dumps(mf, indent=2) + "\n").encode("utf-8"))
            rc, out, err = run_cli(bdir, rdir)
            evidence["negative_controls"]["manifest_policy_tamper"] = {"rc": rc, "stderr": err[:300]}
            assert rc == 1

            # NC6: coordinated table edit (parquet via pyarrow + jsonl + csv) + update sums parquet hash
            #      -> CLI with default independently pinned sums must reject.
            bdir, rdir = fresh_lf_copy("coordinated_table_tamper")
            pq_p = bdir / "parquet" / "languages.parquet"
            tbl = pq.read_table(pq_p)
            lang_idx = tbl.schema.get_field_index("language")
            col = tbl.column(lang_idx).to_pylist()
            col[0] = "tampered_lang_name"
            tbl2 = tbl.set_column(lang_idx, "language", pa.array(col, type=pa.string()))
            pq.write_table(tbl2, pq_p)
            rows = [json.loads(l) for l in (bdir / "jsonl" / "languages.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
            rows[0]["language"] = "tampered_lang_name"
            (bdir / "jsonl" / "languages.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
            csv_p = bdir / "csv" / "languages.csv"
            with csv_p.open(encoding="utf-8", newline="") as fh:
                rd = list(csv.DictReader(fh))
            rd[0]["language"] = "tampered_lang_name"
            cols = list(rd[0].keys())
            with csv_p.open("w", encoding="utf-8", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n")
                w.writeheader()
                w.writerows(rd)
            sums_now = json.loads((bdir / "checksums" / "sha256.json").read_text(encoding="utf-8"))
            sums_now["parquet/languages.parquet"] = va._sha256(pq_p.read_bytes())
            (bdir / "checksums" / "sha256.json").write_text(json.dumps(sums_now, indent=2), encoding="utf-8")
            rc, out, err = run_cli(bdir, rdir)  # default pinned sums
            evidence["negative_controls"]["coordinated_table_plus_sums_tamper_default_pin"] = {"rc": rc, "stderr": err[:400]}
            assert rc == 1 and "PASS" not in out and "checksum manifest fails" in err

            # Also test when sums NOT updated -> exact text canonical hash check rejects jsonl/csv edits
            bdir, rdir = fresh_lf_copy("text_table_cell_edit_no_sums_update")
            jp = bdir / "jsonl" / "languages.jsonl"
            lines = jp.read_text(encoding="utf-8").splitlines()
            r0 = json.loads(lines[0]); r0["tests"] = 999999
            lines[0] = json.dumps(r0)
            jp.write_text("\n".join(lines) + "\n", encoding="utf-8")
            rc, out, err = run_cli(bdir, rdir)
            evidence["negative_controls"]["jsonl_cell_edit_without_sums_update"] = {"rc": rc, "stderr": err[:300]}
            assert rc == 1

        evidence["all_expected_passed"] = True
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    ev_dir = ROOT / "work" / "v36" / "E04F" / "evidence"
    ev_dir.mkdir(parents=True, exist_ok=True)
    (ev_dir / "real_bundle_and_negative_controls.json").write_text(
        json.dumps(evidence, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps({
        "direct_ok": evidence["direct_verify_bundle_call"]["ok"],
        "layouts_ok": {k: v["rc"] for k, v in evidence["layouts"].items()},
        "strict_live_on_clean_lf_rc": evidence["strict_live_sources_on_clean_lf_layout"]["rc"],
        "negative_controls_rejected": sum(1 for v in evidence["negative_controls"].values() if v.get("rc", v.get("tamper_rc")) == 1),
        "all_expected_passed": evidence["all_expected_passed"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
