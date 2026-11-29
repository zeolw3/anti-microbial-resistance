/* Doctor dashboard behaviour. Progressive enhancement only: the pages work without it. */
(function () {
  "use strict";

  // Dashboard: filter the patient table.
  var filter = document.getElementById("patient-filter");
  var table = document.getElementById("patient-table");
  if (filter && table) {
    var rows = table.querySelectorAll("tbody tr");
    var empty = document.getElementById("filter-empty");
    filter.addEventListener("input", function () {
      var q = filter.value.trim().toLowerCase();
      var shown = 0;
      rows.forEach(function (row) {
        var match = !q || (row.getAttribute("data-search") || "").indexOf(q) !== -1;
        row.hidden = !match;
        if (match) shown++;
      });
      if (empty) empty.hidden = shown !== 0;
    });
  }

  // Detail page: character counter and double-submit guard on the clinical note form.
  var noteForm = document.querySelector(".note-form");
  if (noteForm) {
    var text = noteForm.querySelector("textarea");
    var count = document.getElementById("note-count");
    var update = function () {
      if (count) count.textContent = text.value.length + " / " + text.maxLength;
    };
    text.addEventListener("input", update);
    update();

    noteForm.addEventListener("submit", function (e) {
      if (!text.value.trim()) {
        e.preventDefault();
        text.focus();
        return;
      }
      var btn = noteForm.querySelector("button[type=submit]");
      if (btn) {
        btn.disabled = true;
        btn.textContent = "Saving...";
      }
    });
  }
})();
