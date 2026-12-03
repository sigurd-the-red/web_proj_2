/*
 * Client side of the observer pattern.
 *
 * LiveChannel is the subject: it polls the campaign's change feed
 * (GET /campaigns/<id>/updates) and, whenever a panel's data is out of date, notifies that
 * panel's observers with the fresh HTML. Any element with data-live-panel="<name>" is
 * registered as an observer automatically and has its contents replaced; other scripts can
 * call channel.subscribe(name, callback) to react to the same changes.
 *
 * Page config (window.LIVE_UPDATES): { url, cursor, session?, heartbeat?, interval?, pauseWhenHidden? }
 */
(function () {
  "use strict";

  class LiveChannel {
    constructor(config) {
      this.url = config.url;
      this.cursor = config.cursor;
      this.session = config.session;
      this.heartbeat = Boolean(config.heartbeat);
      this.interval = config.interval || 5000;
      this.pauseWhenHidden = config.pauseWhenHidden !== false;
      this.observers = new Map(); // panel name -> [callback(html, counts)]
      this.paramProviders = []; // functions returning extra query parameters for each poll
      this.timer = null;
      this.busy = false;
      this.again = false;
      this.stopped = false;
    }

    subscribe(panel, callback) {
      if (!this.observers.has(panel)) this.observers.set(panel, []);
      this.observers.get(panel).push(callback);
      return () => {
        const list = this.observers.get(panel) || [];
        const index = list.indexOf(callback);
        if (index !== -1) list.splice(index, 1);
      };
    }

    /** Add query parameters to every poll: fn() returns an object (null/undefined values are skipped). */
    addParams(provider) {
      this.paramProviders.push(provider);
    }

    notify(panel, html, counts) {
      (this.observers.get(panel) || []).forEach((callback) => {
        try {
          callback(html, counts);
        } catch (error) {
          console.error("Live panel observer failed", error);
        }
      });
    }

    async fetchOnce() {
      const params = new URLSearchParams();
      params.set("panels", Array.from(this.observers.keys()).join(","));
      if (this.cursor !== undefined && this.cursor !== null) params.set("after", this.cursor);
      if (this.session !== undefined && this.session !== null) params.set("session", this.session);
      if (this.heartbeat) params.set("heartbeat", "1");
      this.paramProviders.forEach((provider) => {
        Object.entries(provider() || {}).forEach(([key, value]) => {
          if (value !== undefined && value !== null) params.set(key, value);
        });
      });

      let response;
      try {
        response = await fetch(this.url + "?" + params.toString(), {
          headers: { Accept: "application/json" },
          credentials: "same-origin",
          cache: "no-store",
        });
      } catch (error) {
        return; // transient network error: try again on the next tick
      }
      if (response.redirected || [401, 403, 404].includes(response.status)) {
        // Signed out, removed from the campaign, or the campaign/session was deleted.
        this.stop();
        window.location.reload();
        return;
      }
      if (!response.ok) return;
      let data;
      try {
        data = await response.json();
      } catch (error) {
        return;
      }
      this.cursor = data.cursor;
      const counts = data.counts || {};
      Object.entries(data.panels || {}).forEach(([panel, html]) => this.notify(panel, html, counts));
    }

    /** Fetch now (coalescing overlapping calls into at most one follow-up). */
    async poll() {
      if (this.busy) {
        this.again = true;
        return;
      }
      this.busy = true;
      try {
        do {
          this.again = false;
          await this.fetchOnce();
        } while (this.again && !this.stopped);
      } finally {
        this.busy = false;
      }
    }

    schedule() {
      clearTimeout(this.timer);
      if (this.stopped) return;
      this.timer = setTimeout(async () => {
        if (!(this.pauseWhenHidden && document.hidden)) await this.poll();
        this.schedule();
      }, this.interval);
    }

    start() {
      this.stopped = false;
      document.addEventListener("visibilitychange", () => {
        if (!document.hidden && !this.stopped) this.poll();
      });
      this.schedule();
    }

    stop() {
      this.stopped = true;
      clearTimeout(this.timer);
    }
  }

  const config = window.LIVE_UPDATES;
  if (!config) return;
  const channel = new LiveChannel(config);

  // Every [data-live-panel] element observes the panel of the same name.
  document.querySelectorAll("[data-live-panel]").forEach((element) => {
    channel.subscribe(element.dataset.livePanel, (html) => {
      element.innerHTML = html; // server-rendered and auto-escaped by Jinja
    });
  });
  // Badges such as the participant / active-user counts.
  const names = new Set(Array.from(channel.observers.keys()));
  names.forEach((panel) => {
    channel.subscribe(panel, (_html, counts) => {
      if (counts[panel] === undefined) return;
      document.querySelectorAll('[data-count-for="' + panel + '"]').forEach((badge) => {
        badge.textContent = counts[panel];
      });
    });
  });

  window.LiveUpdates = { channel: channel, LiveChannel: LiveChannel };
  channel.start();
})();
