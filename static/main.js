(function () {
  "use strict";

  const POLL_INTERVAL_MS = 15000; // 15 seconds
  const eventsBody = document.getElementById("events-body");
  const statusText = document.getElementById("status-text");
  const statusIndicator = document.getElementById("status-indicator");
  const refreshButton = document.getElementById("refresh-button");

  let lastTimestamp = null;
  const seenRequestIds = new Set();

  function setStatus(text, state) {
    statusText.textContent = text;
    statusIndicator.className = "status-indicator " + state;
  }

  function formatTimestamp(isoString) {
    try {
      const date = new Date(isoString);
      if (Number.isNaN(date.getTime())) {
        return isoString;
      }
      return date.toISOString().replace(".000Z", "Z");
    } catch (e) {
      return isoString;
    }
  }

  function buildMessage(evt) {
    const ts = formatTimestamp(evt.timestamp);
    const author = evt.author || "Unknown";
    const fromBranch = evt.from_branch || "";
    const toBranch = evt.to_branch || "";

    switch ((evt.action || "").toUpperCase()) {
      case "PULL_REQUEST":
        return `${author} submitted a pull request from "${fromBranch}" to "${toBranch}" on ${ts}`;
      case "MERGE":
        return `${author} merged branch "${fromBranch}" to "${toBranch}" on ${ts}`;
      case "PUSH":
      default:
        return `${author} pushed to "${toBranch}" on ${ts}`;
    }
  }

  function prependEvents(events) {
    if (!events || events.length === 0) {
      return;
    }

    const placeholder = eventsBody.querySelector(".placeholder-row");
    if (placeholder) {
      placeholder.remove();
    }

    const fragment = document.createDocumentFragment();

    events.forEach((evt) => {
      if (!evt || !evt.request_id) {
        return;
      }
      if (seenRequestIds.has(evt.request_id)) {
        return; // avoid showing duplicates
      }
      seenRequestIds.add(evt.request_id);

      const row = document.createElement("tr");
      row.innerHTML = `
        <td>${buildMessage(evt)}</td>
        <td>${(evt.action || "").toUpperCase()}</td>
        <td>${evt.author || ""}</td>
        <td>${formatTimestamp(evt.timestamp)}</td>
      `;
      fragment.appendChild(row);

      if (!lastTimestamp || evt.timestamp > lastTimestamp) {
        lastTimestamp = evt.timestamp;
      }
    });

    if (fragment.childNodes.length > 0) {
      eventsBody.insertBefore(fragment, eventsBody.firstChild);
    }
  }

  async function fetchEvents() {
    const params = new URLSearchParams();
    if (lastTimestamp) {
      params.set("since", lastTimestamp);
    }
    params.set("limit", "50");

    const url = "/api/events?" + params.toString();

    try {
      setStatus("Fetching latest events…", "status-loading");
      const response = await fetch(url, { cache: "no-store" });
      if (!response.ok) {
        throw new Error("HTTP " + response.status);
      }
      const data = await response.json();
      const events = Array.isArray(data.events) ? data.events : [];

      // Server returns newest first; keep that ordering.
      prependEvents(events);
      setStatus("Up to date (auto-refresh every 15s)", "status-ok");
    } catch (err) {
      console.error("Failed to fetch events", err);
      setStatus("Error talking to server. Check backend.", "status-error");
    }
  }

  function startPolling() {
    fetchEvents();
    setInterval(fetchEvents, POLL_INTERVAL_MS);
  }

  if (refreshButton) {
    refreshButton.addEventListener("click", fetchEvents);
  }

  document.addEventListener("DOMContentLoaded", startPolling);
})();

