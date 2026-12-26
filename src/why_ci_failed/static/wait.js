const waiting = document.querySelector(".waiting");

// Says that something happens, because a log can take a while.
for (const form of document.forms) {
  form.addEventListener("submit", () => {
    const button = form.querySelector("button");
    button.dataset.name = button.textContent;
    button.textContent = button.dataset.wait;
    button.disabled = true;
    if (waiting) waiting.textContent = waiting.dataset.text;
  });
}

// The back button of the browser brings the page back as it was left.
window.addEventListener("pageshow", () => {
  for (const button of document.querySelectorAll("button:disabled")) {
    button.textContent = button.dataset.name;
    button.disabled = false;
  }
  if (waiting) waiting.textContent = "";
});
