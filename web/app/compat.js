// KREEKET Web – kontrola prohlížeče (GPLv3)
// nekompatibilní prohlížeč: záměrně staré ES5 (projde parserem všude)
(function () {
  var ok = typeof WebAssembly === "object" && typeof BigInt !== "undefined" && !!window.fetch
    && !!window.Promise && typeof HTMLDialogElement !== "undefined";
  if (ok) return;
  window.KREEKET_FATAL = true;
  var lang = (navigator.language || "en").slice(0, 2), msg = "This browser can't run KREEKET Web. Use a current Chrome, Edge, Firefox or Safari.";
  try { var w = WEB_STRINGS["web.compat_fatal"]; msg = w[lang] || w.en; } catch (e) { /* starý prohlížeč */ }
  document.getElementById("load-msg").textContent = msg;
  document.getElementById("load-msg").className = "fatal";
})();
