// Lightweight, framework-free playback tracker for Simi share/embed pages.
// Attaches to a <video> element and beacons playback events to the Insights
// API: progress heartbeats, backward-seek (rewatch) detection, completion,
// and a drop-off flush on unload via sendBeacon.

(function (global) {
  const HEARTBEAT_SEC = 5;

  function deviceHash() {
    try {
      let id = localStorage.getItem("simi_viewer_hash");
      if (!id) {
        id = "v_" + Math.random().toString(36).slice(2) + Date.now().toString(36);
        localStorage.setItem("simi_viewer_hash", id);
      }
      return id;
    } catch (e) {
      return "v_anon";
    }
  }

  function dntEnabled() {
    return (
      navigator.doNotTrack === "1" ||
      window.doNotTrack === "1" ||
      navigator.msDoNotTrack === "1"
    );
  }

  class Tracker {
    constructor({ apiBase, video, sessionToken, enabled = true }) {
      this.apiBase = apiBase.replace(/\/$/, "");
      this.video = video;
      this.sessionToken = sessionToken;
      this.enabled = enabled && !dntEnabled();
      this.lastHeartbeat = 0;
      this.lastTime = 0;
      this.completed = false;
    }

    static async startSession({ apiBase, shareToken, email }) {
      const res = await fetch(apiBase.replace(/\/$/, "") + "/v1/insights/sessions", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          share_token: shareToken,
          viewer_hash: deviceHash(),
          email: email || null,
        }),
      });
      if (!res.ok) throw new Error("Could not start session: " + res.status);
      return res.json();
    }

    _eventsUrl() {
      return `${this.apiBase}/v1/insights/sessions/${this.sessionToken}/events`;
    }

    send(payload) {
      if (!this.enabled) return;
      fetch(this._eventsUrl(), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        keepalive: true,
      }).catch(() => {});
    }

    sendBeacon(payload) {
      if (!this.enabled) return;
      try {
        const blob = new Blob([JSON.stringify(payload)], {
          type: "application/json",
        });
        navigator.sendBeacon(this._eventsUrl(), blob);
      } catch (e) {
        this.send(payload);
      }
    }

    attach() {
      const v = this.video;

      v.addEventListener("play", () => {
        this.send({ event_type: "play", current_sec: v.currentTime });
      });

      v.addEventListener("pause", () => {
        if (!v.ended) {
          this.send({ event_type: "pause", current_sec: v.currentTime });
        }
      });

      v.addEventListener("timeupdate", () => {
        const t = v.currentTime;
        if (t - this.lastHeartbeat >= HEARTBEAT_SEC) {
          this.lastHeartbeat = t;
          this.send({ event_type: "progress", current_sec: t });
        }
        this.lastTime = t;
      });

      // Detect backward seeks as rewatch signals.
      v.addEventListener("seeking", () => {
        const from = this.lastTime;
        const to = v.currentTime;
        if (to < from - 1) {
          this.send({ event_type: "rewatch", from_sec: from, to_sec: to });
        } else {
          this.send({ event_type: "seek", from_sec: from, to_sec: to });
        }
        this.lastTime = to;
      });

      v.addEventListener("ended", () => {
        this.completed = true;
        this.send({ event_type: "complete", current_sec: v.duration || v.currentTime });
        if (typeof this.onComplete === "function") this.onComplete();
      });

      // Flush a drop-off if the viewer leaves mid-video.
      const flush = () => {
        if (!this.completed && v.currentTime > 0) {
          this.sendBeacon({ event_type: "drop_off", current_sec: v.currentTime });
        }
      };
      document.addEventListener("visibilitychange", () => {
        if (document.visibilityState === "hidden") flush();
      });
      window.addEventListener("pagehide", flush);
      window.addEventListener("beforeunload", flush);
    }
  }

  global.SimiTracker = Tracker;
})(window);
