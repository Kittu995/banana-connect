function captureBrowserGPS(latInputId, lngInputId, statusElId) {
  const statusEl = statusElId ? document.getElementById(statusElId) : null;
  if (!navigator.geolocation) {
    if (statusEl) statusEl.textContent = "Geolocation is not supported by your browser.";
    return;
  }
  if (statusEl) statusEl.textContent = "Requesting real GPS coordinates from device...";
  navigator.geolocation.getCurrentPosition(
    (pos) => {
      const lat = pos.coords.latitude.toFixed(6);
      const lng = pos.coords.longitude.toFixed(6);
      const latEl = document.getElementById(latInputId);
      const lngEl = document.getElementById(lngInputId);
      if (latEl) latEl.value = lat;
      if (lngEl) lngEl.value = lng;
      if (statusEl) {
        statusEl.textContent = `GPS captured: ${lat}, ${lng} (±${Math.round(pos.coords.accuracy)} m)`;
      }
    },
    (err) => {
      if (statusEl) statusEl.textContent = `GPS error: ${err.message}`;
    },
    { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }
  );
}

function previewSelectedImages(inputEl, previewContainerId) {
  const container = document.getElementById(previewContainerId);
  if (!container) return;
  container.innerHTML = "";
  Array.from(inputEl.files || []).forEach((file) => {
    if (!file.type.startsWith("image/")) return;
    const reader = new FileReader();
    reader.onload = (e) => {
      const img = document.createElement("img");
      img.src = e.target.result;
      img.className = "bc-thumb me-2 mb-2";
      img.alt = file.name;
      container.appendChild(img);
    };
    reader.readAsDataURL(file);
  });
}

function markAllNotificationsRead(csrfToken) {
  fetch("/notifications/read", {
    method: "POST",
    headers: {
      "X-CSRF-Token": csrfToken,
      "X-Requested-With": "fetch"
    }
  }).then(() => {
    const badge = document.getElementById("notifBadge");
    if (badge) badge.classList.add("d-none");
  });
}
