// Laboratory dashboard. Enhancements only: every form posts to the real backend routes.
(function () {
  "use strict";

  // Dates cannot be in the future (the server checks this too).
  const today = new Date().toISOString().slice(0, 10);
  const collected = document.getElementById("collected_on");
  const reported = document.getElementById("reported_on");
  if (collected) collected.max = today;
  if (reported) reported.max = today;

  // Reporting date cannot be before the collection date.
  if (collected && reported) {
    collected.addEventListener("change", function () {
      reported.min = collected.value || "";
    });
  }

  // Filter cases by status.
  const buttons = document.querySelectorAll("[data-filter]");
  const cases = document.querySelectorAll(".case[data-status]");
  buttons.forEach(function (button) {
    button.addEventListener("click", function () {
      const filter = button.dataset.filter;
      buttons.forEach(function (b) {
        b.setAttribute("aria-pressed", String(b === button));
      });
      cases.forEach(function (card) {
        card.hidden = filter !== "all" && card.dataset.status !== filter;
      });
    });
  });

  // Move focus to the first field when a result form opens.
  document.querySelectorAll("details.result-entry").forEach(function (details) {
    details.addEventListener("toggle", function () {
      if (!details.open) return;
      const first = details.querySelector("input");
      if (first) first.focus();
    });
  });
})();
