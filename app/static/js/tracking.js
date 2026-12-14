let bcMap = null;
let bcVehicleMarker = null;
let bcPickupMarker = null;
let bcDeliveryMarker = null;
let bcRouteLine = null;
let bcDriverWatchId = null;

function initBananaTrackingMap() {
  const mapEl = document.getElementById("trackingMap");
  if (!mapEl) return;
  const tripId = mapEl.getAttribute("data-trip-id");
  if (!tripId) return;

  if (typeof google !== "undefined" && google.maps) {
    bcMap = new google.maps.Map(mapEl, {
      zoom: 7,
      center: { lat: 16.5062, lng: 80.6480 }, // Viewport only; no simulated vehicle marker placed
      mapTypeControl: true,
      streetViewControl: false
    });
  }

  refreshTripTelemetry(tripId);
  setInterval(() => refreshTripTelemetry(tripId), 8000);
}

function refreshTripTelemetry(tripId) {
  fetch(`/api/tracking/${tripId}`)
    .then((r) => r.json())
    .then((data) => {
      if (data.error) return;
      updateTrackingDOM(data);
      updateGoogleMapMarkers(data);
    })
    .catch(() => {});
}

function updateTrackingDOM(data) {
  const setText = (id, txt) => {
    const el = document.getElementById(id);
    if (el) el.textContent = txt;
  };

  setText("trkVehicleNumber", data.vehicle_number || "Pending");
  setText("trkDriverName", data.driver_name || "Not assigned");
  setText("trkDriverMobile", data.driver_mobile || "-");
  setText("trkStageLabel", data.stage_label || data.stage);
  setText("trkPickupLoc", data.pickup_location);
  setText("trkDeliveryLoc", data.delivery_location);

  if (data.current_latitude !== null && data.current_longitude !== null) {
    setText(
      "trkCurrentLoc",
      `${data.current_latitude.toFixed(6)}, ${data.current_longitude.toFixed(6)} (Updated: ${data.last_gps_at || "just now"})`
    );
    const extLink = document.getElementById("trkGoogleMapsExternal");
    if (extLink) {
      extLink.href = `https://www.google.com/maps?q=${data.current_latitude},${data.current_longitude}`;
      extLink.classList.remove("disabled");
    }
  } else {
    setText("trkCurrentLoc", "Waiting for live GPS signal from driver's device");
  }

  setText(
    "trkDistanceRemaining",
    data.distance_remaining_km !== null ? `${data.distance_remaining_km} km` : "Awaiting GPS coordinates"
  );
  setText(
    "trkEta",
    data.eta_minutes !== null ? (data.eta_minutes === 0 ? "Arrived" : `~${data.eta_minutes} mins`) : "Awaiting GPS coordinates"
  );

  // Update 6-stage progress pills
  const order = [
    "vehicle_assigned",
    "travelling_to_farm",
    "bananas_collected",
    "travelling_to_warehouse",
    "reached_warehouse",
    "delivery_completed"
  ];
  const currentIdx = order.indexOf(data.stage);
  order.forEach((st, idx) => {
    const el = document.getElementById(`stage-${st}`);
    if (!el) return;
    el.classList.remove("done", "current");
    if (idx < currentIdx || (data.stage === "delivery_completed" && idx === currentIdx)) {
      el.classList.add("done");
    } else if (idx === currentIdx) {
      el.classList.add("current");
    }
  });
}

function updateGoogleMapMarkers(data) {
  if (!bcMap || typeof google === "undefined" || !google.maps) return;
  const bounds = new google.maps.LatLngBounds();
  let pointsCount = 0;

  if (data.pickup_latitude !== null && data.pickup_longitude !== null) {
    const pos = { lat: data.pickup_latitude, lng: data.pickup_longitude };
    if (!bcPickupMarker) {
      bcPickupMarker = new google.maps.Marker({
        position: pos,
        map: bcMap,
        title: `Farm Pickup: ${data.pickup_location}`,
        label: "F"
      });
    } else {
      bcPickupMarker.setPosition(pos);
    }
    bounds.extend(pos);
    pointsCount++;
  }

  if (data.delivery_latitude !== null && data.delivery_longitude !== null) {
    const pos = { lat: data.delivery_latitude, lng: data.delivery_longitude };
    if (!bcDeliveryMarker) {
      bcDeliveryMarker = new google.maps.Marker({
        position: pos,
        map: bcMap,
        title: `Export Warehouse / Port: ${data.delivery_location}`,
        label: "E"
      });
    } else {
      bcDeliveryMarker.setPosition(pos);
    }
    bounds.extend(pos);
    pointsCount++;
  }

  if (data.current_latitude !== null && data.current_longitude !== null) {
    const pos = { lat: data.current_latitude, lng: data.current_longitude };
    if (!bcVehicleMarker) {
      bcVehicleMarker = new google.maps.Marker({
        position: pos,
        map: bcMap,
        title: `Vehicle ${data.vehicle_number}`,
        label: "V"
      });
    } else {
      bcVehicleMarker.setPosition(pos);
    }
    bounds.extend(pos);
    pointsCount++;
  }

  if (Array.isArray(data.breadcrumbs) && data.breadcrumbs.length > 1) {
    const path = data.breadcrumbs.map((b) => ({ lat: b.lat, lng: b.lng }));
    if (bcRouteLine) bcRouteLine.setMap(null);
    bcRouteLine = new google.maps.Polyline({
      path,
      geodesic: true,
      strokeColor: "#1b5e20",
      strokeOpacity: 0.9,
      strokeWeight: 4,
      map: bcMap
    });
  }

  if (pointsCount === 1) {
    bcMap.setCenter(bounds.getCenter());
    bcMap.setZoom(13);
  } else if (pointsCount > 1) {
    bcMap.fitBounds(bounds);
  }
}

// Driver real-time mobile GPS sharing (no simulated coordinates)
function startDriverLiveGPS(tripId, csrfToken) {
  const statusEl = document.getElementById(`gpsStatus-${tripId}`);
  if (!navigator.geolocation) {
    if (statusEl) statusEl.textContent = "Geolocation API is not supported on this device/browser.";
    return;
  }
  if (bcDriverWatchId !== null) {
    navigator.geolocation.clearWatch(bcDriverWatchId);
  }
  if (statusEl) statusEl.textContent = "Starting live GPS tracking from your device...";

  bcDriverWatchId = navigator.geolocation.watchPosition(
    (pos) => {
      const payload = {
        latitude: pos.coords.latitude,
        longitude: pos.coords.longitude,
        accuracy: pos.coords.accuracy,
        speed: pos.coords.speed
      };
      fetch(`/api/tracking/${tripId}/location`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": csrfToken
        },
        body: JSON.stringify(payload)
      })
        .then((r) => r.json())
        .then((res) => {
          if (statusEl) {
            if (res.ok) {
              statusEl.textContent = `Live GPS shared: ${payload.latitude.toFixed(6)}, ${payload.longitude.toFixed(6)} (±${Math.round(payload.accuracy || 0)} m)`;
            } else {
              statusEl.textContent = `Error saving GPS: ${res.error || "Unknown"}`;
            }
          }
        })
        .catch(() => {
          if (statusEl) statusEl.textContent = "Network error sending GPS coordinates.";
        });
    },
    (err) => {
      if (statusEl) statusEl.textContent = `GPS permission/device error: ${err.message}`;
    },
    { enableHighAccuracy: true, timeout: 15000, maximumAge: 5000 }
  );
}

function stopDriverLiveGPS(tripId) {
  if (bcDriverWatchId !== null && navigator.geolocation) {
    navigator.geolocation.clearWatch(bcDriverWatchId);
    bcDriverWatchId = null;
  }
  const statusEl = document.getElementById(`gpsStatus-${tripId}`);
  if (statusEl) statusEl.textContent = "Live GPS sharing paused.";
}
