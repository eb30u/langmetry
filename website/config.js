/*
 * Polycalc web configuration (web/config.js)
 * -------------------------------------------------------------------------
 * Plain static file: edit by hand, no build step. Everything is optional;
 * the defaults below are what GitHub Pages uses.
 *
 * window.POLYCALC_CONFIG:
 *
 *   apiBase   Base URL of your own Polycalc execution server (the "local"
 *             adapter). Empty string = local adapter disabled, which is the
 *             default so the page needs no backend.
 *             Override at runtime with ?api=https://calc.example.com
 *             (handy while developing against a local server).
 *             While developing you can also set the localStorage key
 *             "polycalc.apiBase"; ?api= always wins over localStorage.
 *
 *   prefer    Order in which execution adapters are tried. An adapter is
 *             skipped when the selected language's meta.json "web" map does
 *             not declare it (null/absent), and "local" is skipped while
 *             apiBase is empty. Known adapters: "piston", "tio", "local".
 *
 *   pistonBase  Base URL of the Piston API. Note: the public instance
 *             (emkc.org) became whitelist-only in February 2026 and answers
 *             HTTP 401, so the runner automatically falls through to the
 *             next adapter. Point this at a self-hosted Piston instance to
 *             use the piston adapter for real.
 *
 *   tioBase   Try It Online run endpoint (POST, raw-DEFLATE state body).
 *
 *   tioFlags  Extra TIO_CFLAGS passed to TIO per TIO language id. TIO's C
 *             driver does not link libm by default, so C needs "-lm".
 *
 *   timeoutMs Per-request timeout for adapter HTTP calls.
 */
(function () {
  "use strict";

  var config = {
    apiBase: "",
    prefer: ["piston", "tio", "local"],
    pistonBase: "https://emkc.org/api/v2/piston",
    tioBase: "https://tio.run/cgi-bin/run/api/no-cache/",
    tioFlags: {
      "c-gcc": ["-lm"],
      "c-clang": ["-lm"],
      "c-tcc": ["-lm"]
    },
    timeoutMs: 45000
  };

  var explicitApi = false;

  // ?api=https://... (or ?api= to force-disable local despite localStorage).
  try {
    if (typeof location !== "undefined" && location.search) {
      var params = new URLSearchParams(location.search);
      if (params.has("api")) {
        explicitApi = true;
        config.apiBase = String(params.get("api") || "").trim().replace(/\/+$/, "");
      }
    }
  } catch (err) {
    /* URLSearchParams or location unavailable: keep defaults */
  }

  // Optional developer override stored in localStorage.
  if (!explicitApi) {
    try {
      if (typeof localStorage !== "undefined") {
        var stored = localStorage.getItem("polycalc.apiBase");
        if (stored) {
          stored = String(stored).trim();
          if (stored === "off" || stored === "none" || stored === "false") stored = "";
          config.apiBase = stored.replace(/\/+$/, "");
        }
      }
    } catch (err) {
      /* localStorage may be blocked (file://, private mode): keep default */
    }
  }

  window.POLYCALC_CONFIG = config;
})();
