/* AMR Bridge - language dropdown (English / Kannada / Hindi).
 *
 * Adds a small selector at the top right of every page. Translation is done in the
 * browser by Google's website translator, so it needs an internet connection and is
 * machine translation (not clinically reviewed). English is the original text.
 * The choice is remembered in a cookie, so it carries across pages.
 */
(function () {
  "use strict";

  var LANGS = [["en", "English"], ["kn", "\u0C95\u0CA8\u0CCD\u0CA8\u0CA1"], ["hi", "\u0939\u093F\u0928\u094D\u0926\u0940"]];

  function currentLang() {
    var m = document.cookie.match(/(?:^|;\s*)googtrans=\/[a-z-]+\/([a-z-]+)/i);
    return m && m[1] !== "en" ? m[1] : "en";
  }

  function setCookie(value) {
    var host = location.hostname;
    var expiry = value ? "" : "; expires=Thu, 01 Jan 1970 00:00:00 GMT";
    var v = value || "";
    document.cookie = "googtrans=" + v + "; path=/" + expiry;
    document.cookie = "googtrans=" + v + "; path=/; domain=" + host + expiry;
  }

  // Hide Google's own banner and widget; our dropdown replaces them.
  var style = document.createElement("style");
  style.textContent =
    "#google_translate_element{display:none}" +
    "iframe.goog-te-banner-frame,.skiptranslate>iframe{display:none!important}" +
    "body{top:0!important}" +
    "#amr-lang{position:fixed;top:.5rem;right:.5rem;z-index:1000;background:#fff;" +
    "border:1px solid #cbd5e1;border-radius:8px;padding:.15rem .4rem;box-shadow:0 1px 4px rgba(0,0,0,.15)}" +
    "#amr-lang select{border:0;background:transparent;font:inherit;padding:.25rem;cursor:pointer}";
  document.head.appendChild(style);

  // The dropdown (marked "do not translate" so its labels stay as written).
  var wrap = document.createElement("div");
  wrap.id = "amr-lang";
  wrap.className = "notranslate";
  wrap.setAttribute("translate", "no");
  var select = document.createElement("select");
  select.setAttribute("aria-label", "Language");
  LANGS.forEach(function (l) {
    var o = document.createElement("option");
    o.value = l[0]; o.textContent = l[1];
    select.appendChild(o);
  });
  var active = currentLang();
  select.value = active;
  select.addEventListener("change", function () {
    setCookie(select.value === "en" ? "" : "/en/" + select.value);
    location.reload();
  });
  wrap.appendChild(select);
  document.body.appendChild(wrap);

  // Only load Google's translator when a non-English language is chosen.
  if (active !== "en") {
    var holder = document.createElement("div");
    holder.id = "google_translate_element";
    document.body.appendChild(holder);
    window.amrTranslateInit = function () {
      new window.google.translate.TranslateElement(
        { pageLanguage: "en", includedLanguages: "en,kn,hi", autoDisplay: false },
        "google_translate_element"
      );
    };
    var s = document.createElement("script");
    s.src = "https://translate.google.com/translate_a/element.js?cb=amrTranslateInit";
    s.async = true;
    document.head.appendChild(s);
  }
})();
