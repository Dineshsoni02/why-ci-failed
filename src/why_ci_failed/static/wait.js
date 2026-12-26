// Says that something happens, because a log can take a while.
for (const form of document.forms) {
  form.addEventListener("submit", () => {
    const button = form.querySelector("button");
    button.dataset.name = button.textContent;
    button.textContent = button.dataset.wait;
    button.disabled = true;
    document.getElementById("waiting").textContent =
      "This can take up to two minutes when a model service is busy.";
  });
}

// The back button of the browser brings the page back as it was left.
window.addEventListener("pageshow", () => {
  for (const button of document.querySelectorAll("button:disabled")) {
    button.textContent = button.dataset.name;
    button.disabled = false;
  }
  document.getElementById("waiting").textContent = "";
});
