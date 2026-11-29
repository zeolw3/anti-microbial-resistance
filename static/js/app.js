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

// Confirm forms that have data-confirm
document.addEventListener("submit", (event) => {
  const form = event.target;
  const message = form.dataset.confirm;

  if (message && !window.confirm(message)) {
    event.preventDefault();
  }
});

// Switch demo role automatically when selected
const identitySelect = document.getElementById("identity");

if (identitySelect && identitySelect.form) {
  const switchButton = identitySelect.form.querySelector(
    'button[type="submit"]'
  );

  if (switchButton) switchButton.hidden = true;

  identitySelect.addEventListener("change", () => {
    if (identitySelect.value) {
      identitySelect.form.requestSubmit();
    }
  });
}
