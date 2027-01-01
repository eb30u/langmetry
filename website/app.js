/*
 * Polycalc playground UI (web/app.js)
 * -------------------------------------------------------------------------
 * Wires the calculator UI to the selected language's real implementation
 * through window.PolycalcRunner. All dynamic text is written with
 * textContent (never innerHTML), so source code, results and error messages
 * from remote services cannot inject markup.
 *
 * Display formatting:
 *   - standard mode: up to 12 significant digits, no trailing zeros
 *   - ENG mode:      engineering notation with exponents that are multiples
 *                    of 3, e.g. 1234 -> "1.234e3", 0.5 -> "500e-3"
 * The raw output returned by the language is always what goes to the live
 * output log; only the calculator display is formatted.
 */
(function () {
  "use strict";

  var MAX_HISTORY = 50;

  var state = {
    languages: [],
    current: null,
    deg: false,          // false = RAD, true = DEG
    eng: false,          // false = standard display, true = engineering notation
    ans: 0,              // previous successful numeric result
    lastValue: null,     // numeric value currently shown (re-rendered on ENG toggle)
    running: false
  };

  var dom = {};

  // ---------------------------------------------------------------------------
  // Pure helpers: numbers + formatting
  // ---------------------------------------------------------------------------

  // Accept plain decimal / scientific numbers only (no hex, Infinity, NaN).
  function parseNumeric(text) {
    if (typeof text !== "string") return null;
    var trimmed = text.trim();
    if (!trimmed) return null;
    if (!/^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$/.test(trimmed)) return null;
    var value = Number(trimmed);
    return isFinite(value) ? value : null;
  }

  function trimZeros(text) {
    if (text.indexOf(".") === -1) return text;
    text = text.replace(/0+$/, "");
    if (text.charAt(text.length - 1) === ".") text = text.slice(0, -1);
    return text;
  }

  function normalizeExponent(exp) {
    return exp.replace(/^\+/, "").replace(/^(-?)0+(\d)/, "$1$2");
  }

  // Up to 12 significant digits, no trailing zeros, no "-0".
  function formatStandard(value) {
    if (typeof value !== "number" || !isFinite(value)) return String(value);
    if (value === 0) return "0"; // also catches -0
    var text = value.toPrecision(12);
    var eIndex = text.indexOf("e");
    if (eIndex !== -1) {
      var mantissa = trimZeros(text.slice(0, eIndex));
      var exponent = normalizeExponent(text.slice(eIndex + 1));
      return mantissa + "e" + exponent;
    }
    text = trimZeros(text);
    return text === "-0" ? "0" : text;
  }

  // Engineering notation: 12 significant digits, exponent a multiple of 3.
  function formatEngineering(value) {
    if (typeof value !== "number" || !isFinite(value)) return String(value);
    if (value === 0) return "0";
    var sign = value < 0 ? "-" : "";
    var exponential = Math.abs(value).toExponential(11); // 12 significant digits
    var parts = exponential.split("e");
    var digits = parts[0].replace(".", "");             // 12 digits, no decimal point
    var exp = parseInt(parts[1], 10);
    var engExp = Math.floor(exp / 3) * 3;
    var intCount = exp - engExp + 1;                    // 1..3 integer digits
    var intPart = digits.slice(0, intCount);
    var fracPart = digits.slice(intCount).replace(/0+$/, "");
    return sign + intPart + (fracPart ? "." + fracPart : "") + "e" + engExp;
  }

  function formatResult(value) {
    return state.eng ? formatEngineering(value) : formatStandard(value);
  }

  function shorten(text, max) {
    text = String(text === null || text === undefined ? "" : text);
    if (text.length <= max) return text;
    return text.slice(0, Math.max(0, max - 1)).trimEnd() + "…";
  }

  // Best single-line summary of a compiler/runtime stderr: the first line that
  // actually mentions an error, else the first non-empty line.
  function errorSummary(text) {
    var lines = String(text || "").split(/\r?\n/);
    var first = "";
    var seen = 0;
    for (var i = 0; i < lines.length && seen < 8; i++) {
      var line = lines[i].trim();
      if (!line) continue;
      seen += 1;
      if (!first) first = line;
      if (/error/i.test(line)) return line;
    }
    return first;
  }

  function formatSeconds(ms) {
    var seconds = (Number(ms) || 0) / 1000;
    if (seconds < 10) return seconds.toFixed(2) + " s";
    return seconds.toFixed(1) + " s";
  }

  function testTotal(entry) {
    return (Number(entry.passed) || 0) + (Number(entry.failed) || 0) + (Number(entry.skipped) || 0);
  }

  // ---------------------------------------------------------------------------
  // DOM helpers
  // ---------------------------------------------------------------------------

  function $(id) {
    return document.getElementById(id);
  }

  function setDisplay(text, isError) {
    if (!dom.display) return;
    dom.display.textContent = text;
    dom.display.classList.toggle("error", !!isError);
    dom.display.classList.toggle("is-error", !!isError);
    dom.display.dataset.state = isError ? "error" : "ok";
  }

  function setStatus(text, kind) {
    if (!dom.langStatus) return;
    dom.langStatus.textContent = text;
    dom.langStatus.classList.remove("ok", "warn", "error", "ready", "runnable", "unavailable");
    if (kind === "ok") {
      dom.langStatus.classList.add("ok");
      dom.langStatus.dataset.state = "runnable";
    } else if (kind === "warn") {
      dom.langStatus.classList.add("warn");
      dom.langStatus.dataset.state = "warn";
    } else {
      dom.langStatus.classList.add("error");
      dom.langStatus.dataset.state = "error";
    }
  }

  function appendOutput(text, className) {
    if (!dom.outputLog) return;
    var line = document.createElement("div");
    line.className = className || "output-info";
    line.textContent = text;
    dom.outputLog.appendChild(line);
    dom.outputLog.scrollTop = dom.outputLog.scrollHeight;
  }

  function clearOutputLog() {
    if (dom.outputLog) dom.outputLog.textContent = "";
  }

  function addHistory(expression, resultText, isError) {
    if (!dom.history) return;
    var item = document.createElement("li");
    var button = document.createElement("button");
    button.type = "button";
    button.title = "Put this expression back in the input";

    var exprSpan = document.createElement("span");
    exprSpan.className = "expr";
    exprSpan.textContent = expression;

    var resultSpan = document.createElement("span");
    resultSpan.className = "result" + (isError ? " error" : "");
    resultSpan.textContent = "= " + resultText;

    button.appendChild(exprSpan);
    button.appendChild(resultSpan);
    button.addEventListener("click", function () {
      if (!dom.expression) return;
      dom.expression.value = expression;
      dom.expression.focus();
      try { dom.expression.setSelectionRange(expression.length, expression.length); } catch (err) { /* ignore */ }
    });
    item.appendChild(button);

    if (dom.history.firstChild) dom.history.insertBefore(item, dom.history.firstChild);
    else dom.history.appendChild(item);

    while (dom.history.children.length > MAX_HISTORY) {
      dom.history.removeChild(dom.history.lastChild);
    }
  }

  // ---------------------------------------------------------------------------
  // Modes / badges
  // ---------------------------------------------------------------------------

  function syncModeButtons() {
    if (dom.degToggle) {
      dom.degToggle.textContent = state.deg ? "DEG" : "RAD";
      dom.degToggle.classList.toggle("active", state.deg);
      dom.degToggle.setAttribute("aria-pressed", state.deg ? "true" : "false");
      dom.degToggle.title = state.deg
        ? "Angle mode: degrees (click to switch to radians)"
        : "Angle mode: radians (click to switch to degrees)";
    }
    if (dom.engToggle) {
      dom.engToggle.textContent = state.eng ? "ENG" : "STD";
      dom.engToggle.classList.toggle("active", state.eng);
      dom.engToggle.setAttribute("aria-pressed", state.eng ? "true" : "false");
      dom.engToggle.title = state.eng
        ? "Showing engineering notation (click for standard notation)"
        : "Showing standard notation (click for engineering notation)";
    }
  }

  function updateStatusBadge() {
    var entry = state.current;
    if (!entry) {
      setStatus("No language selected", "error");
      return;
    }
    var runner = window.PolycalcRunner;
    var passed = Number(entry.passed) || 0;
    var failed = Number(entry.failed) || 0;
    var coverage = "tests " + passed + "/" + testTotal(entry);
    if (failed > 0) coverage += " (" + failed + " failed)";

    if (!runner) {
      setStatus("runner failed to load", "error");
      return;
    }
    if (!entry.sourceText) {
      setStatus("no source code yet · " + coverage, "warn");
      return;
    }
    var configured = runner.getConfiguredAdapters(entry);
    if (!configured.length) {
      setStatus("not runnable in browser yet · " + coverage, "warn");
      return;
    }
    var plan = runner.getAdapterPlan(entry);
    if (!plan.length) {
      setStatus("adapters unavailable · " + coverage, "error");
      return;
    }
    setStatus("runnable via " + plan.join(" → ") + " · " + coverage, failed > 0 ? "warn" : "ok");
  }

  // ---------------------------------------------------------------------------
  // Language list + source pane
  // ---------------------------------------------------------------------------

  function loadLanguages() {
    if (Array.isArray(window.POLYCALC_LANGUAGES)) {
      return Promise.resolve(window.POLYCALC_LANGUAGES);
    }
    // languages.js did not load: fall back to languages.json (http/https only;
    // fetch is usually blocked on file://).
    if (typeof fetch !== "function") {
      return Promise.reject(new Error("language data is not available"));
    }
    return fetch("languages.json", { cache: "no-store" }).then(function (res) {
      if (!res.ok) throw new Error("HTTP " + res.status);
      return res.json();
    }).then(function (data) {
      if (!Array.isArray(data)) throw new Error("languages.json is not a list");
      return data;
    });
  }

  function languageOptionLabel(entry) {
    var name = entry.language || entry.slug || "?";
    var bits = [];
    if (entry.status) bits.push(String(entry.status));
    var total = testTotal(entry);
    bits.push(total ? (Number(entry.passed) || 0) + "/" + total + " tests" : "no tests");
    return name + " — " + bits.join(" · ");
  }

  function isRunnableEntry(entry) {
    var runner = window.PolycalcRunner;
    return !!(runner && entry && entry.sourceText && runner.canRun(entry));
  }

  function populateLanguages() {
    if (!dom.langSelect) return;
    dom.langSelect.textContent = "";
    state.languages.forEach(function (entry) {
      var option = document.createElement("option");
      option.value = entry.slug;
      option.textContent = languageOptionLabel(entry);
      dom.langSelect.appendChild(option);
    });
    if (!state.languages.length) {
      var placeholder = document.createElement("option");
      placeholder.value = "";
      placeholder.textContent = "No languages found";
      dom.langSelect.appendChild(placeholder);
      dom.langSelect.disabled = true;
    } else {
      dom.langSelect.disabled = false;
    }
  }

  function selectInitialLanguage() {
    if (!state.languages.length) {
      state.current = null;
      if (dom.sourceCode) dom.sourceCode.textContent = "// No language data found. Run tests/engine.py (or tools/run_tests.py) to generate website/languages.js.";
      if (dom.sourceTitle) dom.sourceTitle.textContent = "No source available";
      setStatus("languages data unavailable", "error");
      return;
    }
    var pick = null;
    var i;
    for (i = 0; i < state.languages.length; i++) {
      if (state.languages[i].slug === "python" && isRunnableEntry(state.languages[i])) {
        pick = state.languages[i];
        break;
      }
    }
    if (!pick) {
      for (i = 0; i < state.languages.length; i++) {
        if (isRunnableEntry(state.languages[i])) {
          pick = state.languages[i];
          break;
        }
      }
    }
    if (!pick) pick = state.languages[0];
    if (dom.langSelect) dom.langSelect.value = pick.slug;
    applyLanguage(pick.slug);
  }

  function findLanguage(slug) {
    for (var i = 0; i < state.languages.length; i++) {
      if (state.languages[i].slug === slug) return state.languages[i];
    }
    return null;
  }

  function applyLanguage(slug) {
    var entry = findLanguage(slug);
    if (!entry) return;
    state.current = entry;

    if (dom.sourceCode) {
      dom.sourceCode.textContent = entry.sourceText
        || ("// Source code for " + (entry.language || entry.slug) + " is not available yet.");
    }
    if (dom.sourceTitle) {
      dom.sourceTitle.textContent = entry.source
        ? "implementations/" + entry.slug + "/" + entry.source
        : (entry.language || entry.slug) + " — no source file";
    }

    // Switching languages starts a fresh live-output pane.
    clearOutputLog();
    updateStatusBadge();
  }

  // ---------------------------------------------------------------------------
  // Expression input + keypad
  // ---------------------------------------------------------------------------

  function selection(input) {
    var length = input.value.length;
    var start = typeof input.selectionStart === "number" ? input.selectionStart : length;
    var end = typeof input.selectionEnd === "number" ? input.selectionEnd : length;
    return { start: Math.max(0, Math.min(start, length)), end: Math.max(0, Math.min(end, length)) };
  }

  function insertAtCursor(text) {
    var input = dom.expression;
    if (!input) return;
    var sel = selection(input);
    var value = input.value;
    input.value = value.slice(0, sel.start) + text + value.slice(sel.end);
    var caret = sel.start + text.length;
    input.focus();
    try { input.setSelectionRange(caret, caret); } catch (err) { /* ignore */ }
  }

  function backspace() {
    var input = dom.expression;
    if (!input) return;
    var sel = selection(input);
    var start = sel.start;
    var end = sel.end;
    var value = input.value;
    if (start === end && start > 0) start -= 1;
    if (start !== end) input.value = value.slice(0, start) + value.slice(end);
    input.focus();
    try { input.setSelectionRange(start, start); } catch (err) { /* ignore */ }
  }

  function clearExpression() {
    if (dom.expression) {
      dom.expression.value = "";
      dom.expression.focus();
    }
    state.lastValue = null;
    setDisplay("0", false);
  }

  function findKeyButton(node) {
    while (node && node !== dom.keypad) {
      if (node.nodeType === 1 && node.dataset && (node.dataset.key !== undefined || node.dataset.action !== undefined)) {
        return node;
      }
      node = node.parentNode;
    }
    return null;
  }

  function handleKeypadClick(event) {
    var button = findKeyButton(event.target);
    if (!button) return;
    if (button.dataset.key !== undefined) {
      insertAtCursor(button.dataset.key);
      return;
    }
    var action = button.dataset.action;
    if (action === "clear") clearExpression();
    else if (action === "backspace") backspace();
    else if (action === "ans") insertAtCursor("ans");
    else if (action === "equals") evaluate();
  }

  // ---------------------------------------------------------------------------
  // Evaluation
  // ---------------------------------------------------------------------------

  function adapterInfoLine(result) {
    var parts = ["adapter: " + (result.adapter || "none"), formatSeconds(result.durationMs)];
    if (Array.isArray(result.attempts) && result.attempts.length) {
      var notes = result.attempts.map(function (attempt) {
        return attempt.adapter + (attempt.skipped ? " skipped" : " failed") + " (" + shorten(attempt.error, 90) + ")";
      });
      parts.push(notes.join("; "));
    }
    return parts.join(" · ");
  }

  function adapterFailureSummary(result, langName) {
    if (result.error === "adapters-failed" && Array.isArray(result.attempts) && result.attempts.length) {
      var names = [];
      result.attempts.forEach(function (attempt) {
        if (names.indexOf(attempt.adapter) === -1) names.push(attempt.adapter);
      });
      return "could not run " + langName + " (" + names.join(", ") + " unavailable)";
    }
    return result.message || "could not run expression";
  }

  function handleResult(expression, result) {
    var langName = state.current ? (state.current.language || state.current.slug) : "language";

    // Adapter-level failure: nothing ran (not runnable, network, service error).
    if (!result || !result.ok) {
      var full = (result && result.message) || "could not run expression";
      var shortMsg = adapterFailureSummary(result || {}, langName);
      state.lastValue = null;
      setDisplay("Error: " + shortMsg, true);
      appendOutput("Error: " + full, "output-error");
      appendOutput(adapterInfoLine(result || {}), "output-info");
      addHistory(expression, "Error: " + shorten(shortMsg, 90), true);
      return;
    }

    var rawLine = typeof result.text === "string" ? result.text : "";
    var info = adapterInfoLine(result);

    if (rawLine) {
      // The language implementation itself printed an error line.
      if (/^Error:/i.test(rawLine)) {
        state.lastValue = null;
        setDisplay(rawLine, true);
        appendOutput(rawLine, "output-error");
        appendOutput(info, "output-info");
        addHistory(expression, rawLine, true);
        return;
      }

      // Raw result goes to the log; the display gets the formatted value.
      appendOutput(rawLine, "output-result");
      appendOutput(info, "output-info");
      var value = parseNumeric(rawLine);
      if (value !== null) {
        state.ans = value;
        state.lastValue = value;
        var formatted = formatResult(value);
        setDisplay(formatted, false);
        addHistory(expression, formatted, false);
      } else {
        state.lastValue = null;
        setDisplay(rawLine, false);
        addHistory(expression, rawLine, false);
      }
      return;
    }

    // The program ran but printed nothing to stdout.
    if (result.stderr) {
      var line = errorSummary(result.stderr) || "unknown error";
      state.lastValue = null;
      setDisplay("Error: " + line, true);
      appendOutput(result.stderr, "output-error");
      appendOutput(info, "output-info");
      addHistory(expression, "Error: " + shorten(line, 90), true);
      return;
    }

    var emptyMsg = "Error: no output from " + langName
      + (typeof result.exitCode === "number" && result.exitCode !== 0 ? " (exit code " + result.exitCode + ")" : "");
    state.lastValue = null;
    setDisplay(emptyMsg, true);
    appendOutput(emptyMsg, "output-error");
    appendOutput(info, "output-info");
    addHistory(expression, emptyMsg, true);
  }

  function evaluate() {
    if (state.running) return Promise.resolve();
    var input = dom.expression;
    var expression = input ? input.value.trim() : "";
    if (!expression) {
      setDisplay("Error: empty expression", true);
      if (input) input.focus();
      return Promise.resolve();
    }
    var entry = state.current;
    if (!entry) {
      setDisplay("Error: no language selected", true);
      return Promise.resolve();
    }
    var runner = window.PolycalcRunner;
    if (!runner) {
      setDisplay("Error: runner failed to load", true);
      return Promise.resolve();
    }

    state.running = true;
    setDisplay("…", false);
    appendOutput("> " + expression, "output-expr");

    var pending;
    try {
      pending = runner.run(entry, expression, { deg: state.deg, ans: state.ans });
    } catch (err) {
      pending = Promise.reject(err);
    }
    return Promise.resolve(pending).then(function (result) {
      state.running = false;
      handleResult(expression, result);
      updateStatusBadge();
    }, function (err) {
      state.running = false;
      var message = (err && err.message) || String(err);
      handleResult(expression, { ok: false, error: "runner-exception", message: message, attempts: [], durationMs: 0 });
      updateStatusBadge();
    });
  }

  // ---------------------------------------------------------------------------
  // Event wiring + boot
  // ---------------------------------------------------------------------------

  function bindEvents() {
    if (dom.form) {
      dom.form.addEventListener("submit", function (event) {
        event.preventDefault();
        evaluate();
      });
    }

    if (dom.expression) {
      dom.expression.addEventListener("keydown", function (event) {
        if (event.key === "Escape" || event.key === "Esc") {
          event.preventDefault();
          clearExpression();
        }
        // Enter submits the form natively (there is a submit button).
      });
    }

    if (dom.keypad) {
      dom.keypad.addEventListener("click", handleKeypadClick);
    }

    if (dom.langSelect) {
      dom.langSelect.addEventListener("change", function () {
        applyLanguage(dom.langSelect.value);
      });
    }

    if (dom.degToggle) {
      dom.degToggle.addEventListener("click", function () {
        state.deg = !state.deg;
        syncModeButtons();
      });
    }

    if (dom.engToggle) {
      dom.engToggle.addEventListener("click", function () {
        state.eng = !state.eng;
        syncModeButtons();
        // Re-render the numeric result currently on the display in the new notation.
        if (state.lastValue !== null && !state.running) {
          setDisplay(formatResult(state.lastValue), false);
        }
      });
    }
  }

  function init() {
    dom.langSelect = $("lang-select");
    dom.langStatus = $("lang-status");
    dom.display = $("display");
    dom.form = $("calc-form");
    dom.expression = $("expression");
    dom.keypad = $("keypad");
    dom.degToggle = $("deg-toggle");
    dom.engToggle = $("eng-toggle");
    dom.history = $("history");
    dom.sourceCode = $("source-code");
    dom.sourceTitle = $("source-title");
    dom.outputLog = $("output-log");

    bindEvents();
    syncModeButtons();

    if (!window.PolycalcRunner) {
      setStatus("runner failed to load", "error");
      return;
    }

    loadLanguages().then(function (languages) {
      state.languages = languages;
      populateLanguages();
      selectInitialLanguage();
    }, function (err) {
      state.languages = [];
      populateLanguages();
      selectInitialLanguage();
      setStatus("languages data unavailable (" + ((err && err.message) || "load error") + ")", "error");
    });
  }

  // Small debugging/testing surface (the page itself does not depend on it).
  window.PolycalcApp = {
    formatStandard: formatStandard,
    formatEngineering: formatEngineering,
    parseNumeric: parseNumeric,
    evaluate: evaluate,
    getState: function () { return state; }
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
