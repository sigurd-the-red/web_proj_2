/*
 * Roll history pages without a page reload.
 *
 * The rolls panel (see sessions/_rolls.html) shows ROLLS_PER_PAGE rolls per page. Clicking a
 * page link fetches that page from /sessions/<id>/rolls and swaps it in. The page being
 * viewed is remembered and sent with every live update (rolls_page), so polling keeps refreshing
 * the page you are looking at instead of jumping back to the newest one. Viewing the newest page
 * means "follow": when a new page starts, you move on to it.
 *
 * Page config (window.ROLLS_PAGER): { url }. Needs live_updates.js to be loaded first.
 */
(function () {
  "use strict";
  const config = window.ROLLS_PAGER;
  const holder = document.querySelector("[data-roll-panel]");
  if (!config || !holder || !window.LiveUpdates) return;
  const channel = window.LiveUpdates.channel;

  function metaOf(root) {
    const el = root.querySelector(".roll-page");
    return el ? { page: Number(el.dataset.page), pages: Number(el.dataset.pages) } : null;
  }

  let selected = null; // page number being viewed, or null to follow the newest page
  let token = 0; // identifies the latest click, so a slow answer cannot overwrite a newer one
  const initial = metaOf(holder);
  if (initial && initial.page < initial.pages) selected = initial.page;

  channel.addParams(() => (selected === null ? {} : { rolls_page: selected }));

  channel.subscribe("rolls", (html) => {
    const incoming = document.createElement("template");
    incoming.innerHTML = html;
    const meta = metaOf(incoming.content);
    // An answer for a page the reader has already left is ignored.
    if (selected !== null && meta && meta.page !== selected) return;
    holder.innerHTML = html;
  });

  holder.addEventListener("click", async (event) => {
    const link = event.target.closest("a[data-roll-page]");
    if (!link || !holder.contains(link)) return;
    event.preventDefault();
    const page = Number(link.dataset.rollPage);
    const current = metaOf(holder);
    if (current && page === current.page) return;

    const mine = ++token;
    const follow = Boolean(current) && page >= current.pages;
    selected = follow ? null : page;
    const fromBottom = link.closest(".roll-pager") !== holder.querySelector(".roll-pager");
    try {
      const url = config.url + (follow ? "" : "?page=" + page);
      const response = await fetch(url, {
        headers: { Accept: "application/json" },
        credentials: "same-origin",
        cache: "no-store",
      });
      if (!response.ok) return; // keep what is shown; the next live update corrects it
      const data = await response.json();
      if (mine !== token) return;
      holder.innerHTML = data.html;
      if (fromBottom) holder.scrollIntoView({ block: "start", behavior: "smooth" });
    } catch (error) {
      /* transient network error: the next live update shows the selected page */
    }
  });
})();
