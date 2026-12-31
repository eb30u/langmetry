"""Loopback-only, query-only API. No command, SQL or filesystem input."""

import csv
import io
import sqlite3
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlsplit

from benchmarks.v2.archive import dump, require
from benchmarks.v2.workloads import ROOT

from .evidence import comparisons
from .store import SCHEMA, connect, schema_for

ALIASES = {
    "benchmarks": "benchmark_runs",
    "metrics": "aggregated_metrics",
    "reproducibility": "validation",
}
JOINED = """SELECT a.*,b.engine,b.started,b.language,b.variant,b.kind,b.verification,b.origin,b.cohort,b.git_commit,b.source_hash,b.protocol,
 r.tool runtime,r.version runtime_version,c.tool compiler,c.version compiler_version,c.flags,h.architecture,h.fingerprint,e.system,
 u.ci_low,u.ci_high,u.bootstrap_low,u.bootstrap_high
 FROM aggregated_metrics a JOIN benchmark_runs b USING(run_id)
 JOIN runtimes r USING(run_id) JOIN compilers c USING(run_id) JOIN hardware h USING(run_id)
 JOIN environments e USING(run_id) JOIN measurement_uncertainty u ON u.aggregate_id=a.measurement_id"""


def query(db, endpoint, params):
    args = dict(params)
    limit = int(args.pop("limit", 100))
    offset = int(args.pop("offset", 0))
    require(1 <= limit <= 1000 and 0 <= offset <= 10**9, "invalid page")
    if endpoint == "compare" and "baseline" in args:
        require(
            set(args) == {"baseline", "others", "metric"}, "unsupported test options"
        )
        return comparisons(
            db, args["baseline"], args["others"].split(","), args["metric"]
        )[offset : offset + limit]
    name = ALIASES.get(endpoint, endpoint)
    if name in ("history", "compare"):
        if name == "history" and "cohort" not in args:
            cohorts = db.execute(
                "SELECT DISTINCT cohort FROM benchmark_runs LIMIT 2"
            ).fetchall()
            require(len(cohorts) <= 1, "choose one cohort")
        else:
            require(args.get("cohort"), "choose one cohort")
        sql = JOINED
    elif name == "cohorts":
        sql = """SELECT b.cohort,b.kind,b.protocol,b.engine,b.origin,e.system,h.architecture,h.fingerprint,
            h.cores,h.threads,h.ram_bytes,max(b.started) AS started,count(*) AS runs
            FROM benchmark_runs b JOIN hardware h USING(run_id) JOIN environments e USING(run_id)
            GROUP BY b.cohort"""
    elif name == "catalog":
        sql = "SELECT DISTINCT metric,unit FROM aggregated_metrics"
    elif name == "datasets":
        sql = "SELECT batch,origin,engine,protocol,started,count(*) AS runs FROM benchmark_runs GROUP BY batch,origin,engine,protocol,started"
    else:
        require(name in schema_for(db), "unknown endpoint")
        sql = f"SELECT {','.join(SCHEMA[name])} FROM {name}"
    values = []
    if name in ("compare", "history") and "runs" in args:
        values = args.pop("runs").split(",")
        require(
            1 <= len(values) <= 100 and all(len(uid) == 64 for uid in values),
            "invalid run selection",
        )
    keys = {c[0] for c in db.execute(f"SELECT * FROM ({sql}) LIMIT 0").description}
    order = args.pop(
        "sort",
        "metric"
        if name == "catalog"
        else "started"
        if name in ("history", "datasets", "compare", "cohorts")
        else "measurement_id",
    )
    direction = args.pop("direction", "asc")
    require(
        order in keys and direction in ("asc", "desc") and set(args) <= keys,
        "invalid filter",
    )
    where = " AND ".join(f"{k}=?" for k in args) or "1"
    if values:
        where += " AND run_id IN (" + ",".join("?" for _ in values) + ")"
    unique = {
        "datasets": "batch,origin,engine,protocol,started",
        "cohorts": "cohort",
        "catalog": "metric,unit",
    }.get(name, "measurement_id")
    rows = db.execute(
        f"SELECT * FROM ({sql}) WHERE {where} ORDER BY {order} {direction},{unique} LIMIT ? OFFSET ?",
        [*args.values(), *values, limit, offset],
    )
    return [dict(r) for r in rows]


def encode(rows, fmt):
    if fmt == "json":
        return "application/json", dump(rows)
    if fmt == "jsonl":
        return "application/x-ndjson", "".join(dump(r) + "\n" for r in rows)
    require(fmt == "csv", "unsupported format")
    buf = io.StringIO()
    if rows:
        w = csv.DictWriter(buf, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return "text/csv", buf.getvalue()


def permitted(headers, port):
    host = headers.get("Host")
    return (
        host in {f"127.0.0.1:{port}", f"localhost:{port}"}
        and headers.get("Origin") in (None, "http://" + host)
        and headers.get("Sec-Fetch-Site") in (None, "none", "same-origin")
    )


class LocalServer(ThreadingHTTPServer):
    """Keep slow local clients from consuming unlimited worker threads."""

    def __init__(self, *args, **kwargs):
        self.slots = threading.BoundedSemaphore(8)
        super().__init__(*args, **kwargs)

    def process_request(self, request, address):
        request.settimeout(10)
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()


def serve(path, port):
    class Handler(BaseHTTPRequestHandler):
        def handle(self):
            try:
                super().handle()
            except (ConnectionError, TimeoutError):
                # Clients can close a tab or cancel an in-flight chart request.
                return

        def do_GET(self):
            if not permitted(self.headers, self.server.server_port):
                self.send_error(403)
                return
            try:
                require(len(self.path) <= 16384, "request too long")
                u = urlsplit(self.path)
                if u.path == "/":
                    kind = "text/html"
                    body = (ROOT / "website/research.html").read_text(encoding="utf8")
                else:
                    require(u.path.startswith("/api/v3/"), "bad route")
                    items = parse_qsl(
                        u.query, max_num_fields=32, keep_blank_values=True
                    )
                    params = dict(items)
                    require(len(params) == len(items), "ambiguous parameter")
                    fmt = params.pop("format", "json")
                    with connect(path) as db:
                        deadline = time.monotonic() + 5
                        db.set_progress_handler(
                            lambda: int(time.monotonic() > deadline), 10000
                        )
                        kind, body = encode(query(db, u.path[8:], params), fmt)
            except sqlite3.Error:
                self.send_error(503, "Dataset unavailable or query budget exceeded")
                return
            except (ValueError, KeyError, OverflowError):
                self.send_error(400, "Unknown query or incompatible samples")
                return
            value = body.encode()
            self.send_response(200)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'",
            )
            self.send_header("Content-Length", str(len(value)))
            self.end_headers()
            self.wfile.write(value)

        def log_message(self, *args):
            pass

    with connect(path):
        pass
    with LocalServer(("127.0.0.1", port), Handler) as server:
        server.serve_forever()
