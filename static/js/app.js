// Shared behaviour. Nothing here enforces security; the server does that.
document.documentElement.classList.add("js");

const toggle = document.querySelector(".nav-toggle");
const nav = document.getElementById("site-nav");
if (toggle && nav) {
  toggle.addEventListener("click", () => {
    const open = nav.classList.toggle("is-open");
    toggle.setAttribute("aria-expanded", String(open));
  });
}

// <form data-confirm="Are you sure?">
document.addEventListener("submit", (event) => {
  const message = event.target.dataset.confirm;
  if (message && !window.confirm(message)) event.preventDefault();
});
document.querySelectorAll("form select").forEach(function (sel) {
  sel.addEventListener("change", function () {
    if (sel.value) sel.form.submit();
  });
});
