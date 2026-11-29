// Steroid Guard pages. Enhancements only: the forms post to the real backend routes.
(function () {
  "use strict";

  const form = document.getElementById("guard-form");
  const photo = document.getElementById("photo");
  const preview = document.getElementById("photo-preview");
  const submit = document.getElementById("guard-submit");

  // Shrink large phone photos before upload. The server accepts at most 2 MB.
  async function shrink(file) {
    const bitmap = await createImageBitmap(file);
    const scale = Math.min(1, 1280 / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise(function (resolve) { canvas.toBlob(resolve, "image/jpeg", 0.8); });
    return blob ? new File([blob], "photo.jpg", { type: "image/jpeg" }) : file;
  }

  if (photo) {
    photo.addEventListener("change", async function () {
      let file = photo.files[0];
      if (!file) {
        if (preview) preview.hidden = true;
        return;
      }
      try {
        file = await shrink(file);
        const transfer = new DataTransfer();
        transfer.items.add(file);
        photo.files = transfer.files;
      } catch (error) {
        // Keep the original file; the server checks the size and type either way.
      }
      if (preview) {
        preview.src = URL.createObjectURL(file);
        preview.hidden = false;
      }
    });
  }

  // Show that the AI is working, and prevent double submits.
  const target = form || document.querySelector("form.form");
  if (target && submit) {
    target.addEventListener("submit", function () {
      submit.disabled = true;
      submit.textContent = "Checking…";
    });
  }
})();
