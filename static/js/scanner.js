/* AMR Bridge - "Scan strip or box" helper for the patient's antibiotic form.
 *
 * Takes a photo (phone camera or file), reads the printed text in the browser with
 * Tesseract.js, matches it to a generic antibiotic name and PRE-FILLS the form field.
 * The patient must still check the value and press Save. The photo never leaves the
 * device. If anything fails, the form keeps working by typing, as before.
 * Synthetic demo: not a medical device.
 */
(function () {
  "use strict";

  /* alias (lower case, letters/digits only) -> generic name used by the app */
  var ALIASES = {
    // generic names and common spellings
    azithromycin: "azithromycin", ciprofloxacin: "ciprofloxacin", amoxicillin: "amoxicillin",
    amoxycillin: "amoxicillin", levofloxacin: "levofloxacin", doxycycline: "doxycycline",
    cefalexin: "cefalexin", cephalexin: "cefalexin", nitrofurantoin: "nitrofurantoin",
    cefixime: "cefixime", cefuroxime: "cefuroxime", ofloxacin: "ofloxacin",
    metronidazole: "metronidazole", clarithromycin: "clarithromycin",
    erythromycin: "erythromycin", cotrimoxazole: "cotrimoxazole", norfloxacin: "norfloxacin",
    ceftriaxone: "ceftriaxone", cefpodoxime: "cefpodoxime", clindamycin: "clindamycin",
    linezolid: "linezolid",
    // common brand names (review this list against your own medicines)
    azithral: "azithromycin", zithromax: "azithromycin", azee: "azithromycin",
    ciplox: "ciprofloxacin", cifran: "ciprofloxacin",
    augmentin: "amoxicillin", clavam: "amoxicillin", moxclav: "amoxicillin", novamox: "amoxicillin",
    levoflox: "levofloxacin", tavanic: "levofloxacin",
    taxim: "cefixime", zifi: "cefixime",
    zocef: "cefuroxime", ceftum: "cefuroxime",
    flagyl: "metronidazole", metrogyl: "metronidazole",
    septran: "cotrimoxazole", bactrim: "cotrimoxazole",
    zenflox: "ofloxacin", oflox: "ofloxacin",
    sporidex: "cefalexin", phexin: "cefalexin"
  };
  var KEYS = Object.keys(ALIASES);

  function distance(a, b) {
    var prev = [], cur = [], i, j;
    for (j = 0; j <= b.length; j++) prev[j] = j;
    for (i = 1; i <= a.length; i++) {
      cur = [i];
      for (j = 1; j <= b.length; j++) {
        cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      }
      prev = cur;
    }
    return prev[b.length];
  }

  /* Returns [{generic, brand, exact}] best first. Pure function: easy to test. */
  function match(text) {
    var clean = String(text || "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
    var joined = clean.replace(/ /g, "");
    var tokens = clean.split(" ").filter(function (t) { return t.length >= 5; });
    var hits = {};   // alias -> exact?

    KEYS.forEach(function (key) { if (key.length >= 5 && joined.indexOf(key) !== -1) hits[key] = true; });
    tokens.forEach(function (tok) {
      KEYS.forEach(function (key) {
        if (key.length < 7 || Math.abs(tok.length - key.length) > 2) return;
        if (distance(tok, key) <= (key.length >= 10 ? 2 : 1) && !(key in hits)) hits[key] = false;
      });
    });

    // "ofloxacin" sits inside "ciprofloxacin": drop an alias contained in a longer matched one.
    var matched = Object.keys(hits);
    matched = matched.filter(function (k) {
      return !matched.some(function (other) { return other !== k && other.indexOf(k) !== -1; });
    });

    var found = {}, order = [];
    matched.forEach(function (key) {
      var generic = ALIASES[key];
      if (!found[generic]) { found[generic] = { generic: generic, brand: key === generic ? "" : key, exact: hits[key] }; order.push(generic); }
      else if (hits[key]) { found[generic].exact = true; }
    });
    return order.map(function (g) { return found[g]; })
      .sort(function (a, b) { return (b.exact ? 1 : 0) - (a.exact ? 1 : 0); });
  }

  if (typeof window === "undefined") { module.exports = { match: match }; return; }
  window.AMRScanner = { match: match };

  /* ---------- page integration ---------- */

  var FIELD_SELECTORS = ['[name="antibiotic_name"]', '#antibiotic_name', '[name="antibiotic"]', '#antibiotic'];
  var BRAND_SELECTORS = ['[name="brand_name"]', '#brand_name'];
  var TESS_URL = "https://cdn.jsdelivr.net/npm/tesseract.js@5.1.1/dist/tesseract.min.js";

  function find(list) {
    for (var i = 0; i < list.length; i++) { var el = document.querySelector(list[i]); if (el) return el; }
    return null;
  }

  function setValue(el, value) {
    if (!el || !value) return false;
    if (el.tagName === "SELECT") {
      var hit = null;
      Array.prototype.forEach.call(el.options, function (o) {
        if (!hit && (o.value.toLowerCase() === value || o.text.toLowerCase().indexOf(value) !== -1)) hit = o;
      });
      if (!hit) return false;
      el.value = hit.value;
    } else {
      el.value = value;
    }
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  }

  function loadTesseract() {
    if (window.Tesseract) return Promise.resolve();
    return new Promise(function (resolve, reject) {
      var s = document.createElement("script");
      s.src = TESS_URL; s.onload = resolve;
      s.onerror = function () { reject(new Error("Could not load the text reader. Check the internet connection.")); };
      document.head.appendChild(s);
    });
  }

  function shrink(file) {
    return new Promise(function (resolve, reject) {
      var img = new Image(), url = URL.createObjectURL(file);
      img.onload = function () {
        var scale = Math.min(1, 1600 / Math.max(img.width, img.height));
        var c = document.createElement("canvas");
        c.width = Math.round(img.width * scale); c.height = Math.round(img.height * scale);
        var ctx = c.getContext("2d");
        ctx.filter = "grayscale(1) contrast(1.4)";   // ignored on browsers that lack it
        ctx.drawImage(img, 0, 0, c.width, c.height);
        URL.revokeObjectURL(url);
        c.toBlob(function (b) { b ? resolve(b) : reject(new Error("Could not read the photo.")); }, "image/png");
      };
      img.onerror = function () { URL.revokeObjectURL(url); reject(new Error("Could not open that photo.")); };
      img.src = url;
    });
  }

  function init() {
    var field = find(FIELD_SELECTORS);
    if (!field || document.getElementById("amr-scan")) return;
    var brand = find(BRAND_SELECTORS);

    var box = document.createElement("div");
    box.id = "amr-scan";
    box.style.cssText = "margin:.5rem 0 1rem;padding:.7rem 1rem;border:1px dashed var(--border,#cbd5e1);border-radius:var(--radius,8px);background:var(--bg,#f8fafc)";

    var btn = document.createElement("button");
    btn.type = "button"; btn.className = "btn btn--secondary"; btn.textContent = "Scan strip or box";
    var file = document.createElement("input");
    file.type = "file"; file.accept = "image/*"; file.setAttribute("capture", "environment"); file.hidden = true;
    var status = document.createElement("p");
    status.setAttribute("role", "status"); status.setAttribute("aria-live", "polite");
    status.style.margin = ".5rem 0 0"; status.className = "muted";
    status.textContent = "Take a clear, well-lit photo of the printed name. Your photo stays on this device.";
    var chips = document.createElement("div");
    chips.style.cssText = "display:flex;flex-wrap:wrap;gap:.4rem;margin-top:.4rem";

    box.appendChild(btn); box.appendChild(file); box.appendChild(status); box.appendChild(chips);
    (field.closest(".field, .form-group, label, div") || field).parentNode.insertBefore(box, field.closest(".field, .form-group, label, div") || field);

    function apply(c) {
      var ok = setValue(field, c.generic);
      if (c.brand) setValue(brand, c.brand.charAt(0).toUpperCase() + c.brand.slice(1));
      status.textContent = ok
        ? "Filled in: " + c.generic + ". Please check it matches your medicine, then fill in the dates and save."
        : "Detected: " + c.generic + ". Type it into the antibiotic field.";
    }

    btn.addEventListener("click", function () { file.value = ""; file.click(); });

    file.addEventListener("change", function () {
      var f = file.files && file.files[0];
      if (!f) return;
      chips.textContent = ""; btn.disabled = true; status.textContent = "Reading the photo... the first scan can take a little while.";
      var worker;
      shrink(f).then(function (blob) {
        return loadTesseract().then(function () { return window.Tesseract.createWorker("eng"); })
          .then(function (w) { worker = w; return w.recognize(blob); });
      }).then(function (result) {
        var found = match(result.data.text);
        if (!found.length) {
          status.textContent = "No antibiotic name recognised. Try a closer, brighter photo of the printed name, or type it in.";
        } else if (found.length === 1) {
          apply(found[0]);
        } else {
          status.textContent = "More than one medicine was recognised. Choose the right one:";
          found.slice(0, 4).forEach(function (c) {
            var b = document.createElement("button");
            b.type = "button"; b.className = "btn"; b.textContent = c.generic;
            b.addEventListener("click", function () { apply(c); chips.textContent = ""; });
            chips.appendChild(b);
          });
        }
        if (/clavul/i.test(result.data.text)) {
          status.textContent += " This pack also seems to contain clavulanic acid; check the full name.";
        }
      }).catch(function (e) {
        status.textContent = (e && e.message ? e.message : "Scanning failed") + " You can still type the name.";
      }).then(function () {
        btn.disabled = false;
        if (worker) worker.terminate();
      });
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})();
