/* Session notes page: post new notes without a page reload. Falls back to a normal form post. */
(function () {
  const form = document.getElementById("note-form");
  if (!form || !window.fetch) return;
  const error = document.getElementById("note-error");

  form.addEventListener("submit", async function (event) {
    event.preventDefault();
    error.textContent = "";
    const button = form.querySelector('[type="submit"]');
    button.disabled = true;
    try {
      const response = await fetch(form.action, {
        method: "POST",
        body: new FormData(form),
        headers: { Accept: "application/json", "X-Requested-With": "fetch" },
        credentials: "same-origin",
      });
      const data = await response.json().catch(function () { return {}; });
      if (response.ok) {
        form.elements.content.value = "";
        await window.LiveUpdates.channel.poll();
      } else {
        error.textContent = data.error || "The note could not be saved.";
      }
    } catch (err) {
      error.textContent = "Network error. Try again.";
    } finally {
      button.disabled = false;
    }
  });
})();
