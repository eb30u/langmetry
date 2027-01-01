/*
 * Polycalc execution runner (web/runner.js)
 * -------------------------------------------------------------------------
 * Runs the selected language's real source code (entry.sourceText) through
 * an execution service, using the stdin protocol from spec/SPEC.md:
 *
 *   #deg              (only in DEG mode)
 *   #ans <number>     (only when ans is a non-zero finite number)
 *   <expression>
 *
 * One expression per call: every run is a fresh process, so `ans` is always
 * sent explicitly and nothing is kept on the service between calls.
 *
 * Adapters (tried in window.POLYCALC_CONFIG.prefer order, skipping any the
 * language does not declare in entry.web, and skipping "local" when no
 * apiBase is configured):
 *
 *   piston  POST <pistonBase>/execute with {language, version, files, stdin}
 *   tio     POST <tioBase> with a raw-DEFLATE encoded TIO state document
 *   local   POST <apiBase>/run with {lang, language, files, stdin, args}
 *
 * There is deliberately NO JavaScript fallback evaluator here: if no adapter
 * can run a language, run() resolves with { ok: false } and says so.
 *
 * Public API (window.PolycalcRunner):
 *   run(entry, expression, { deg, ans })  -> Promise<result>
 *   getConfiguredAdapters(entry)          -> adapter names declared + usable
 *   getAdapterPlan(entry)                 -> same, minus adapters currently
 *                                            known to be failing
 *   canRun(entry)                         -> boolean
 *   getConfig()                           -> normalized config
 *   getDisabledReason(adapter)            -> string | null
 *   resetAdapterFailures()                -> forget remembered failures
 *   buildStdin(expression, { deg, ans })  -> stdin payload string
 *
 * run() resolves (never rejects) with either
 *   { ok: true, adapter, text, raw, stdout, stderr, exitCode, warnings,
 *     attempts, durationMs }
 * or
 *   { ok: false, adapter: null, error, message, attempts, durationMs }
 * where `error` is one of "empty-expression", "no-source", "not-runnable",
 * "adapters-failed".
 */
(function (global) {
  "use strict";

  var ADAPTER_NAMES = ["piston", "tio", "local"];
  var DEFAULT_PISTON_BASE = "https://emkc.org/api/v2/piston";
  var DEFAULT_TIO_BASE = "https://tio.run/cgi-bin/run/api/no-cache/";
  var DEFAULT_TIMEOUT_MS = 45000;
  var TRANSIENT_COOLDOWN_MS = 20000;

  // pistonBase -> Promise<runtimes[]> (fetched lazily, only if version "*" is rejected)
  var pistonRuntimeCache = {};
  // adapter name -> { message, until }  (until === Infinity means "this session")
  var adapterFailures = {};

  var EXTENSIONS = {
    python: ".py", javascript: ".js", typescript: ".ts", c: ".c", "c++": ".cpp",
    csharp: ".cs", rust: ".rs", java: ".java", ruby: ".rb", go: ".go",
    php: ".php", bash: ".sh", lua: ".lua", perl: ".pl", haskell: ".hs"
  };

  // ---------------------------------------------------------------------------
  // Small helpers
  // ---------------------------------------------------------------------------

  function nowMs() {
    return Date.now();
  }

  function ServiceError(message, permanent) {
    this.name = "ServiceError";
    this.message = message;
    this.permanent = !!permanent;
  }
  ServiceError.prototype = Object.create(Error.prototype);
  ServiceError.prototype.constructor = ServiceError;

  function describeNetworkError(err) {
    if (!err) return "unknown error";
    if (err.name === "AbortError" || err.name === "TimeoutError") return "request timed out";
    return err.message || String(err);
  }

  function wrapFetchError(err) {
    if (err instanceof ServiceError) return err;
    return new ServiceError("network error or request blocked (" + describeNetworkError(err) + ")", false);
  }

  function fetchWithTimeout(url, init, timeoutMs) {
    if (typeof AbortController !== "function") return fetch(url, init);
    var controller = new AbortController();
    var timer = setTimeout(function () { controller.abort(); }, timeoutMs);
    var opts = {};
    for (var key in init) {
      if (Object.prototype.hasOwnProperty.call(init, key)) opts[key] = init[key];
    }
    opts.signal = controller.signal;
    return fetch(url, opts).then(
      function (res) { clearTimeout(timer); return res; },
      function (err) {
        clearTimeout(timer);
        if (err && (err.name === "AbortError" || err.name === "TimeoutError")) {
          throw new ServiceError("timed out after " + Math.max(1, Math.round(timeoutMs / 1000)) + " s", false);
        }
        throw err;
      }
    );
  }

  function hasText(value) {
    return value !== null && value !== undefined && value !== "";
  }

  function sourceName(entry) {
    if (entry && entry.source) return String(entry.source);
    var web = (entry && entry.web) || {};
    var ids = [web.piston, web.tio, web.local, entry && entry.slug];
    for (var i = 0; i < ids.length; i++) {
      if (ids[i] && EXTENSIONS[ids[i]]) return "main" + EXTENSIONS[ids[i]];
    }
    return "main.txt";
  }

  // ---------------------------------------------------------------------------
  // Config + adapter bookkeeping
  // ---------------------------------------------------------------------------

  function getConfig() {
    var raw = (global.POLYCALC_CONFIG && typeof global.POLYCALC_CONFIG === "object") ? global.POLYCALC_CONFIG : {};
    var prefer = Array.isArray(raw.prefer) && raw.prefer.length ? raw.prefer : ADAPTER_NAMES.slice();
    var apiBase = typeof raw.apiBase === "string" ? raw.apiBase.trim().replace(/\/+$/, "") : "";
    var timeout = Number(raw.timeoutMs);
    return {
      apiBase: apiBase,
      prefer: prefer.filter(function (name, index, list) {
        return ADAPTER_NAMES.indexOf(name) !== -1 && list.indexOf(name) === index;
      }),
      pistonBase: String(raw.pistonBase || DEFAULT_PISTON_BASE).replace(/\/+$/, ""),
      tioBase: String(raw.tioBase || DEFAULT_TIO_BASE),
      tioFlags: (raw.tioFlags && typeof raw.tioFlags === "object") ? raw.tioFlags : {},
      timeoutMs: (isFinite(timeout) && timeout > 0) ? timeout : DEFAULT_TIMEOUT_MS
    };
  }

  function failureInfo(name) {
    var info = adapterFailures[name];
    if (!info) return null;
    if (nowMs() >= info.until) {
      delete adapterFailures[name];
      return null;
    }
    return info;
  }

  function markAdapterFailure(name, message, permanent) {
    adapterFailures[name] = {
      message: message,
      until: permanent ? Infinity : nowMs() + TRANSIENT_COOLDOWN_MS
    };
  }

  function clearAdapterFailure(name) {
    delete adapterFailures[name];
  }

  function getDisabledReason(name) {
    var info = failureInfo(name);
    return info ? info.message : null;
  }

  function resetAdapterFailures() {
    adapterFailures = {};
  }

  // Adapters the language declares in entry.web (and that are configured at all).
  function getConfiguredAdapters(entry) {
    var cfg = getConfig();
    var web = (entry && entry.web && typeof entry.web === "object") ? entry.web : {};
    var out = [];
    for (var i = 0; i < cfg.prefer.length; i++) {
      var name = cfg.prefer[i];
      var id = web[name];
      if (!hasText(id)) continue; // null / absent / "" = adapter cannot run this language
      if (name === "local" && !cfg.apiBase) continue; // local server not configured
      out.push(name);
    }
    return out;
  }

  // Same as getConfiguredAdapters but drops adapters that recently failed.
  function getAdapterPlan(entry) {
    return getConfiguredAdapters(entry).filter(function (name) {
      return !failureInfo(name);
    });
  }

  function canRun(entry) {
    return !!(entry && entry.sourceText) && getAdapterPlan(entry).length > 0;
  }

  function notRunnableMessage(entry) {
    var cfg = getConfig();
    var web = (entry && entry.web) || {};
    var name = (entry && (entry.language || entry.slug)) || "This language";
    var localOnlyUnconfigured = hasText(web.local) && !cfg.apiBase && !hasText(web.piston) && !hasText(web.tio);
    if (localOnlyUnconfigured) {
      return name + " is not runnable in the browser yet (its local adapter needs an API base; pass ?api=https://your-server).";
    }
    return name + " is not runnable in the browser yet (no configured execution adapter supports it).";
  }

  // ---------------------------------------------------------------------------
  // stdin protocol
  // ---------------------------------------------------------------------------

  function buildStdin(expression, options) {
    options = options || {};
    var lines = [];
    if (options.deg) lines.push("#deg");
    if (options.ans !== null && options.ans !== undefined && options.ans !== "") {
      var ans = Number(options.ans);
      // ans defaults to 0 in every implementation, so only send it when it matters.
      if (isFinite(ans) && ans !== 0) lines.push("#ans " + String(ans));
    }
    var expr = String(expression === null || expression === undefined ? "" : expression)
      .replace(/[\r\n]+/g, " ")
      .trim();
    lines.push(expr);
    return lines.join("\n") + "\n";
  }

  // ---------------------------------------------------------------------------
  // Bytes / compression helpers (for the TIO adapter)
  // ---------------------------------------------------------------------------

  function utf8Encode(text) {
    if (typeof TextEncoder !== "undefined") return new TextEncoder().encode(text);
    // Very old fallback: build bytes from the UTF-8 percent-encoding.
    var binary = unescape(encodeURIComponent(text));
    var bytes = new Uint8Array(binary.length);
    for (var i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
    return bytes;
  }

  function utf8Decode(bytes) {
    if (typeof TextDecoder !== "undefined") return new TextDecoder("utf-8").decode(bytes);
    var binary = "";
    for (var i = 0; i < bytes.length; i++) binary += String.fromCharCode(bytes[i]);
    try { return decodeURIComponent(escape(binary)); } catch (err) { return binary; }
  }

  function utf8Length(text) {
    return utf8Encode(String(text)).length;
  }

  // Raw DEFLATE (RFC 1951) using uncompressed "stored" blocks. Always valid,
  // ~5 bytes of overhead per 64 KiB, no dependencies. Used when the browser
  // has no CompressionStream("deflate-raw").
  function storedDeflate(bytes) {
    var blocks = Math.max(1, Math.ceil(bytes.length / 65535));
    var out = new Uint8Array(bytes.length + blocks * 5);
    var o = 0;
    var i = 0;
    do {
      var len = Math.min(65535, bytes.length - i);
      var final = (i + len >= bytes.length) ? 1 : 0;
      out[o++] = final;             // BFINAL | BTYPE=00
      out[o++] = len & 0xff;
      out[o++] = (len >>> 8) & 0xff;
      out[o++] = (~len) & 0xff;
      out[o++] = ((~len) >>> 8) & 0xff;
      out.set(bytes.subarray(i, i + len), o);
      o += len;
      i += len;
    } while (i < bytes.length);
    return out.subarray(0, o);
  }

  function deflateRaw(bytes) {
    if (typeof CompressionStream === "function") {
      try {
        var stream = new Blob([bytes]).stream().pipeThrough(new CompressionStream("deflate-raw"));
        return new Response(stream).arrayBuffer().then(function (buf) {
          return new Uint8Array(buf);
        }, function () {
          return storedDeflate(bytes);
        });
      } catch (err) {
        /* "deflate-raw" not supported here: fall back to stored blocks */
      }
    }
    return Promise.resolve(storedDeflate(bytes));
  }

  // If a proxy handed us the gzip body without transparently decoding it,
  // inflate it ourselves (TIO's /api/ endpoint replies gzip-encoded).
  function maybeGunzip(bytes) {
    var isGzip = bytes.length > 2 && bytes[0] === 0x1f && bytes[1] === 0x8b;
    if (!isGzip || typeof DecompressionStream !== "function") return Promise.resolve(bytes);
    try {
      var stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
      return new Response(stream).arrayBuffer().then(function (buf) {
        return new Uint8Array(buf);
      }, function () {
        return bytes;
      });
    } catch (err) {
      return Promise.resolve(bytes);
    }
  }

  // ---------------------------------------------------------------------------
  // Shared output parsing
  // ---------------------------------------------------------------------------

  // The protocol prints one line per expression. Some toolchains print banners
  // before it (e.g. TIO's .NET Core welcome text), so prefer the last non-empty
  // line.
  function cleanOutputLines(text) {
    if (typeof text !== "string") return "";
    var lines = text.replace(/^\uFEFF/, "").split(/\r?\n/);
    for (var i = lines.length - 1; i >= 0; i--) {
      var line = lines[i].trim();
      if (line) return line;
    }
    return "";
  }

  // Normalize what an adapter captured into the shape run() returns.
  function finalizeRun(stdout, stderr, exitCode, warnings) {
    stdout = typeof stdout === "string" ? stdout : "";
    stderr = String(stderr || "").replace(/^\s+|\s+$/g, "");
    var text = cleanOutputLines(stdout);
    // Per SPEC, stdin-mode errors are printed to stdout as "Error: ..." with
    // exit code 0. A non-zero exit therefore means the implementation crashed
    // or failed to build, and anything on stdout is not a result (for example
    // a runtime banner); surface stderr instead.
    if (typeof exitCode === "number" && exitCode !== 0 && !/^Error:/i.test(text)) {
      text = "";
    }
    return {
      stdout: stdout,
      raw: stdout,
      text: text,
      stderr: stderr,
      exitCode: (typeof exitCode === "number") ? exitCode : null,
      warnings: warnings || ""
    };
  }

  // ---------------------------------------------------------------------------
  // Adapter: piston
  // ---------------------------------------------------------------------------

  function fetchPistonRuntimes(cfg) {
    var base = cfg.pistonBase;
    if (!pistonRuntimeCache[base]) {
      var pending = fetchWithTimeout(base + "/runtimes", { method: "GET" }, Math.min(cfg.timeoutMs, 15000)).then(function (res) {
        if (!res.ok) {
          throw new ServiceError("could not load runtimes (HTTP " + res.status + ")", res.status === 401 || res.status === 403 || res.status === 404);
        }
        return res.json().then(function (list) {
          return Array.isArray(list) ? list : [];
        });
      }, function (err) {
        throw wrapFetchError(err);
      });
      pistonRuntimeCache[base] = pending;
      pending.catch(function () { delete pistonRuntimeCache[base]; });
    }
    return pistonRuntimeCache[base];
  }

  function postPiston(cfg, payload) {
    return fetchWithTimeout(cfg.pistonBase + "/execute", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    }, cfg.timeoutMs).then(function (res) {
      return res.text().then(function (bodyText) {
        var data = null;
        try { data = JSON.parse(bodyText); } catch (err) { data = null; }
        return { res: res, data: data, bodyText: bodyText };
      });
    }, function (err) {
      throw wrapFetchError(err);
    });
  }

  function runViaPiston(entry, sourceText, stdin, cfg) {
    var langId = entry.web.piston;
    var payload = {
      language: langId,
      version: "*",
      files: [{ name: sourceName(entry), content: sourceText }],
      stdin: stdin,
      args: [],
      compile_timeout: 10000,
      run_timeout: 5000
    };

    return postPiston(cfg, payload).then(function (attempt) {
      var res = attempt.res;
      var data = attempt.data;
      var bodyText = attempt.bodyText;

      // Some Piston deployments reject version "*": look up the installed
      // runtime once, cache it, and retry with its concrete version.
      var retry = Promise.resolve(attempt);
      if (!res.ok && res.status === 400 && data && /version|runtime/i.test(String(data.message || ""))) {
        retry = fetchPistonRuntimes(cfg).then(function (runtimes) {
          var match = null;
          for (var i = 0; i < runtimes.length; i++) {
            if (runtimes[i] && runtimes[i].language === langId && hasText(runtimes[i].version)) {
              match = runtimes[i];
              break;
            }
          }
          if (!match || match.version === "*") return attempt;
          payload.version = match.version;
          return postPiston(cfg, payload);
        });
      }

      return retry.then(function (final) {
        res = final.res;
        data = final.data;
        bodyText = final.bodyText;

        if (!res.ok) {
          var msg = data && data.message
            ? String(data.message)
            : bodyText.replace(/\s+/g, " ").trim().slice(0, 200);
          var permanent = res.status === 401 || res.status === 403 || res.status === 404;
          throw new ServiceError("HTTP " + res.status + (msg ? ": " + msg : ""), permanent);
        }
        if (!data || typeof data !== "object") {
          throw new ServiceError("unexpected response from Piston (not JSON)", false);
        }

        var run = (data.run && typeof data.run === "object") ? data.run : null;
        if (!run) {
          var message = data.message ? String(data.message) : "response has no run result";
          throw new ServiceError("unexpected response from Piston (" + message + ")", false);
        }
        var compile = (data.compile && typeof data.compile === "object") ? data.compile : {};
        var stdout = typeof run.stdout === "string" ? run.stdout : "";
        var stderr = typeof run.stderr === "string" ? run.stderr : "";
        if (compile.code && typeof compile.stderr === "string" && compile.stderr) {
          stderr = compile.stderr + (stderr ? "\n" + stderr : "");
        }
        var exitCode = (typeof run.code === "number") ? run.code : null;
        return finalizeRun(stdout, stderr, exitCode, "");
      });
    });
  }

  // ---------------------------------------------------------------------------
  // Adapter: tio
  // ---------------------------------------------------------------------------
  //
  // TIO's run endpoint no longer accepts form fields (lang=...&code=...).
  // It now takes a state document compressed with raw DEFLATE in the request
  // body and answers with a gzip body (auto-decoded by fetch) shaped like:
  //
  //   <16-char separator><stdout><sep><stderr + timing + "Exit code: N"><sep><warnings><sep>
  //
  // State document fields used here (same encoding as TIO's own frontend):
  //   V lang         -> the TIO language id
  //   V TIO_CFLAGS   -> optional compiler flags (from config.tioFlags)
  //   F .code.tio    -> the language source code
  //   F .input.tio   -> stdin for the program (our Polycalc stdin protocol)
  //   V args         -> no command-line arguments
  //   RC             -> run, then close
  // The body is sent as text/plain so the browser treats it as a CORS
  // "simple request" and skips the preflight (TIO answers OPTIONS with 405).

  function tioField(name, value) {
    value = String(value);
    return "F" + name + "\u0000" + utf8Length(value) + "\u0000" + value;
  }

  function tioArray(name, values) {
    var out = "V" + name + "\u0000" + values.length + "\u0000";
    for (var i = 0; i < values.length; i++) out += String(values[i]) + "\u0000";
    return out;
  }

  function buildTioState(entry, sourceText, stdin, cfg) {
    var langId = entry.web.tio;
    var state = tioArray("lang", [langId]);
    var flags = cfg.tioFlags && Object.prototype.hasOwnProperty.call(cfg.tioFlags, langId) ? cfg.tioFlags[langId] : null;
    if (Array.isArray(flags) && flags.length) state += tioArray("TIO_CFLAGS", flags);
    state += tioField(".code.tio", sourceText);
    state += tioField(".input.tio", stdin);
    state += tioArray("args", []);
    state += "RC";
    return state;
  }

  function parseTioPayload(text) {
    text = String(text || "").replace(/^\uFEFF/, "");
    if (text.length < 16) return null;
    var sep = text.slice(0, 16);
    var parts = text.slice(16).split(sep);
    // parts[0] = stdout, parts[1] = stderr + timing + exit code, parts[2..] = warnings
    return {
      stdout: parts[0] || "",
      debug: parts.length > 1 ? (parts[1] || "") : "",
      warnings: parts.length > 2 ? parts.slice(2).join(sep) : ""
    };
  }

  function parseTioDebug(debug) {
    debug = String(debug || "");
    var exitCode = null;
    var match = /Exit code:\s*(-?\d+)/.exec(debug);
    if (match) exitCode = parseInt(match[1], 10);
    var stderr = debug;
    var timing = stderr.search(/(^|\n)(Real time:|User time:|Sys\. time:|CPU share:|Exit code:)/);
    if (timing >= 0) stderr = stderr.slice(0, timing);
    return {
      stderr: stderr.replace(/^\s+|\s+$/g, ""),
      exitCode: exitCode
    };
  }

  function runViaTio(entry, sourceText, stdin, cfg) {
    var state = buildTioState(entry, sourceText, stdin, cfg);
    return deflateRaw(utf8Encode(state)).then(function (body) {
      return fetchWithTimeout(cfg.tioBase, {
        method: "POST",
        headers: { "Content-Type": "text/plain" },
        body: body
      }, cfg.timeoutMs);
    }).catch(function (err) {
      throw wrapFetchError(err);
    }).then(function (res) {
      return res.arrayBuffer().then(function (buf) {
        return { res: res, bytes: new Uint8Array(buf) };
      });
    }).then(function (reply) {
      return maybeGunzip(reply.bytes).then(function (bytes) {
        var text = utf8Decode(bytes);
        var res = reply.res;
        if (!res.ok) {
          var detail = text.replace(/\s+/g, " ").trim().slice(0, 200);
          throw new ServiceError("HTTP " + res.status + (detail ? ": " + detail : ""), res.status === 401 || res.status === 403 || res.status === 404);
        }
        var parsed = parseTioPayload(text);
        if (!parsed) {
          var preview = text.replace(/\s+/g, " ").trim().slice(0, 80);
          throw new ServiceError("unexpected response from TIO (" + (preview || "empty body") + ")", false);
        }
        var dbg = parseTioDebug(parsed.debug);
        var warnings = (parsed.warnings || "").replace(/^\s+|\s+$/g, "");
        if (warnings && !dbg.stderr) dbg.stderr = warnings;
        return finalizeRun(parsed.stdout, dbg.stderr, dbg.exitCode, warnings);
      });
    });
  }

  // ---------------------------------------------------------------------------
  // Adapter: local (the owner's own server)
  // ---------------------------------------------------------------------------
  //
  // POST <apiBase>/run
  //   { lang: <slug>, language: <web.local id>,
  //     files: [{ name, content: <sourceText> }], stdin, args: [] }
  // Reply: JSON { stdout, stderr, code } (also accepts exitCode) or plain text
  // (treated as stdout).

  function runViaLocal(entry, sourceText, stdin, cfg) {
    var url = cfg.apiBase + "/run";
    var payload = {
      lang: entry.slug,
      language: entry.web.local,
      files: [{ name: sourceName(entry), content: sourceText }],
      stdin: stdin,
      args: []
    };
    return fetchWithTimeout(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    }, cfg.timeoutMs).then(function (res) {
      return res.text().then(function (bodyText) {
        if (!res.ok) {
          var detail = bodyText.replace(/\s+/g, " ").trim().slice(0, 200);
          throw new ServiceError("HTTP " + res.status + (detail ? ": " + detail : ""), res.status === 401 || res.status === 403 || res.status === 404);
        }
        var trimmed = bodyText.trim();
        var data = null;
        if (trimmed.charAt(0) === "{") {
          try { data = JSON.parse(trimmed); } catch (err) { data = null; }
        }
        var stdout = "";
        var stderr = "";
        var exitCode = null;
        if (data && typeof data === "object") {
          stdout = typeof data.stdout === "string" ? data.stdout : "";
          stderr = typeof data.stderr === "string" ? data.stderr : "";
          if (typeof data.code === "number") exitCode = data.code;
          else if (typeof data.exitCode === "number") exitCode = data.exitCode;
          if (data.error && !stderr) stderr = String(data.error);
        } else {
          stdout = bodyText; // plain-text reply = program stdout
        }
        return finalizeRun(stdout, stderr, exitCode, "");
      });
    }, function (err) {
      throw wrapFetchError(err);
    });
  }

  // ---------------------------------------------------------------------------
  // Public run()
  // ---------------------------------------------------------------------------

  function runAdapter(name, entry, sourceText, stdin, cfg) {
    if (name === "piston") return runViaPiston(entry, sourceText, stdin, cfg);
    if (name === "tio") return runViaTio(entry, sourceText, stdin, cfg);
    if (name === "local") return runViaLocal(entry, sourceText, stdin, cfg);
    return Promise.reject(new ServiceError("unknown adapter: " + name, false));
  }

  function failureResult(code, message, attempts, startedAt) {
    return {
      ok: false,
      adapter: null,
      text: "",
      raw: "",
      error: code,
      message: message,
      attempts: attempts || [],
      durationMs: nowMs() - startedAt
    };
  }

  function run(entry, expression, options) {
    options = options || {};
    var startedAt = nowMs();
    var cfg = getConfig();

    if (!entry || typeof entry !== "object") {
      return Promise.resolve(failureResult("not-runnable", "No language selected.", [], startedAt));
    }
    var expr = String(expression === null || expression === undefined ? "" : expression)
      .replace(/[\r\n]+/g, " ")
      .trim();
    if (!expr) {
      return Promise.resolve(failureResult("empty-expression", "Enter an expression to evaluate.", [], startedAt));
    }
    var langName = entry.language || entry.slug || "This language";
    if (!entry.sourceText) {
      return Promise.resolve(failureResult("no-source", langName + " has no source code to run yet.", [], startedAt));
    }

    var configured = getConfiguredAdapters(entry);
    if (!configured.length) {
      return Promise.resolve(failureResult("not-runnable", notRunnableMessage(entry), [], startedAt));
    }

    var stdin = buildStdin(expr, options);
    var attempts = [];

    // Try each configured adapter in preference order. Service-level failures
    // (network, HTTP error, unexpected reply) fall through to the next adapter;
    // a program result (even a compile error) is final.
    var index = 0;
    function next() {
      if (index >= configured.length) {
        var detail = attempts.map(function (a) { return a.adapter + ": " + a.error; }).join("; ");
        return failureResult("adapters-failed", "Could not run " + langName + " (" + detail + ")", attempts, startedAt);
      }
      var name = configured[index++];
      var known = failureInfo(name);
      if (known) {
        attempts.push({ adapter: name, error: known.message, skipped: true });
        return next();
      }
      var adapterStart = nowMs();
      var pending;
      try {
        pending = runAdapter(name, entry, entry.sourceText, stdin, cfg);
      } catch (err) {
        pending = Promise.reject(err); // keep run()'s "never rejects" promise
      }
      return Promise.resolve(pending).then(function (out) {
        clearAdapterFailure(name);
        return {
          ok: true,
          adapter: name,
          text: out.text,
          raw: out.raw,
          stdout: out.stdout,
          stderr: out.stderr || "",
          exitCode: (typeof out.exitCode === "number") ? out.exitCode : null,
          warnings: out.warnings || "",
          attempts: attempts,
          durationMs: nowMs() - adapterStart
        };
      }, function (err) {
        var wrapped = (err instanceof ServiceError) ? err : new ServiceError((err && err.message) || String(err), false);
        attempts.push({ adapter: name, error: wrapped.message, skipped: false });
        markAdapterFailure(name, wrapped.message, wrapped.permanent);
        return next();
      });
    }
    return next();
  }

  global.PolycalcRunner = {
    run: run,
    getConfig: getConfig,
    getConfiguredAdapters: getConfiguredAdapters,
    getAdapterPlan: getAdapterPlan,
    canRun: canRun,
    getDisabledReason: getDisabledReason,
    resetAdapterFailures: resetAdapterFailures,
    buildStdin: buildStdin,
    // Exposed for tests / console debugging:
    parseTioPayload: parseTioPayload,
    parseTioDebug: parseTioDebug,
    cleanOutputLines: cleanOutputLines,
    storedDeflate: storedDeflate
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = global.PolycalcRunner;
  }
})(typeof window !== "undefined" ? window : globalThis);
