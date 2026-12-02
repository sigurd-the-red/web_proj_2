/* Live Session screen: the dice form and the "leave" beacon. Panels refresh via live_updates.js. */
(function () {
  const cfg = window.LIVE_CONFIG;
  const rollForm = document.getElementById("roll-form");
  const rollError = document.getElementById("roll-error");

  rollForm.addEventListener("submit", async function (event) {
    event.preventDefault();
    rollError.textContent = "";
    const button = rollForm.querySelector('[type="submit"]');
    button.disabled = true;
    try {
      const response = await fetch(rollForm.action, {
        method: "POST",
        body: new FormData(rollForm),
        headers: { Accept: "application/json" },
        credentials: "same-origin",
      });
      const data = await response.json().catch(function () { return {}; });
      if (!response.ok) rollError.textContent = data.error || "The roll could not be made.";
      // Show the new roll right away instead of waiting for the next tick.
      await window.LiveUpdates.channel.poll();
    } catch (err) {
      rollError.textContent = "Network error. Try again.";
    } finally {
      button.disabled = false;
    }
  });

  function leave() {
    const data = new FormData();
    data.append("csrf_token", cfg.csrfToken);
    navigator.sendBeacon(cfg.leaveUrl, data);
  }
  window.addEventListener("pagehide", leave);
})();
