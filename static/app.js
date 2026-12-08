(() => {
  const STORAGE_KEY = 'railgaadi_simple_v1';
  const DARK_STYLE = 'https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json';

  const state = {
    trainNumber: null,
    journeyDate: localIsoDate(),
    readOnlyShare: false,
    liveData: null,
    map: null,
    trainMarker: null,
    stationMarkers: [],
    followMode: true,
    showRoute: true,
    showStations: true,
    pollTimer: null,
  };

  // --- Local Storage Helpers ---
  function loadStore() {
    try {
      return JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}');
    } catch {
      return {};
    }
  }

  function saveStore(data) {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(data));
  }

  function getFavourites() {
    return loadStore().favourites || [];
  }

  function getRecents() {
    return loadStore().recents || [];
  }

  function isFavourite(trainNumber) {
    return getFavourites().some((f) => f.trainNumber === trainNumber);
  }

  function toggleFavourite(train) {
    const store = loadStore();
    const favs = store.favourites || [];
    const exists = favs.some((f) => f.trainNumber === train.trainNumber);
    store.favourites = exists
      ? favs.filter((f) => f.trainNumber !== train.trainNumber)
      : [{ ...train, savedAt: new Date().toISOString() }, ...favs];
    saveStore(store);
    renderDashboardLists();
    updateFavButton();
  }

  function addRecent(train) {
    const store = loadStore();
    const recents = (store.recents || []).filter((r) => r.trainNumber !== train.trainNumber);
    store.recents = [{ ...train, searchedAt: new Date().toISOString() }, ...recents].slice(0, 8);
    saveStore(store);
    renderDashboardLists();
  }

  // --- DOM Helpers ---
  const $ = (id) => document.getElementById(id);

  function localIsoDate(date = new Date()) {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, '0');
    const day = String(date.getDate()).padStart(2, '0');
    return `${year}-${month}-${day}`;
  }

  function escapeHtml(value) {
    return String(value ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#039;');
  }

  function showDashboard() {
    if (state.pollTimer) clearInterval(state.pollTimer);
    state.pollTimer = null;
    $('trackingView').classList.add('hidden');
    $('dashboardView').classList.remove('hidden');
    $('favToggleBtn').classList.remove('hidden');
    $('shareBtn').classList.remove('hidden');
    renderDashboardLists();
  }

  function showTracking() {
    $('dashboardView').classList.add('hidden');
    $('trackingView').classList.remove('hidden');
  }

  // --- Dashboard Rendering ---
  function renderTrainCard(item, showRemoveFav = false) {
    const div = document.createElement('div');
    div.className = 'surface-card flex items-center justify-between gap-3 rounded-xl border border-[#E2E8F0] bg-white p-3 hover:border-[#93C5FD] hover:bg-blue-50/40';
    div.innerHTML = `
      <button type="button" class="train-card-track min-w-0 flex-1 text-left">
        <div class="flex items-center gap-2">
          <span class="rounded bg-[#0F172A] px-2 py-0.5 text-[11px] font-bold text-white">${escapeHtml(item.trainNumber)}</span>
          <span class="text-sm font-semibold text-[#0F172A]">${escapeHtml(item.trainName)}</span>
        </div>
        <div class="mt-1 text-xs text-[#64748B]">${escapeHtml(item.source || '')} → ${escapeHtml(item.destination || '')}</div>
      </button>
      ${showRemoveFav ? '<button type="button" class="remove-fav text-xs text-red-500 hover:underline px-2 py-1">Remove</button>' : '<span aria-hidden="true" class="text-xs font-medium text-[#2563EB]">Track →</span>'}
    `;
    div.querySelector('.train-card-track').addEventListener('click', () => {
      openTrain(item.trainNumber, $('journeyDateInput').value || state.journeyDate);
    });
    const removeButton = div.querySelector('.remove-fav');
    if (removeButton) removeButton.addEventListener('click', () => toggleFavourite(item));
    return div;
  }

  function renderDashboardLists() {
    const favBox = $('favouritesList');
    const favs = getFavourites();
    favBox.innerHTML = favs.length ? '' : '<p class="text-xs text-[#94A3B8]">No favourite trains yet. Track a train and click ☆ Save.</p>';
    favs.forEach((f) => favBox.appendChild(renderTrainCard(f, true)));

    const recBox = $('recentList');
    const recents = getRecents();
    recBox.innerHTML = recents.length ? '' : '<p class="text-xs text-[#94A3B8]">No recent searches yet.</p>';
    recents.forEach((r) => recBox.appendChild(renderTrainCard(r, false)));
  }

  // --- Search ---
  async function performSearch(query) {
    if (!query.trim()) return;
    showDashboard();
    const box = $('searchResultsBox');
    const list = $('searchResultsList');
    box.classList.remove('hidden');
    list.innerHTML = '<div class="text-xs text-[#64748B]">Searching trains...</div>';

    try {
      const res = await fetch(`/api/v1/trains/search?q=${encodeURIComponent(query.trim())}`);
      const json = await res.json();
      if (!res.ok) throw new Error(json?.error?.message || 'Search failed');

      const results = json.data || [];
      list.innerHTML = results.length ? '' : '<div class="text-xs text-[#64748B]">No trains found matching your query.</div>';
      results.forEach((item) => {
        const card = document.createElement('button');
        card.type = 'button';
        card.className = 'text-left rounded-xl border border-[#E2E8F0] bg-white/90 p-3.5 shadow-sm hover:border-[#93C5FD] hover:bg-white hover:-translate-y-0.5 transition cursor-pointer';
        card.innerHTML = `
          <div class="flex items-center justify-between">
            <span class="rounded bg-[#2563EB] px-2 py-0.5 text-[11px] font-bold text-white">${escapeHtml(item.trainNumber)}</span>
            <span class="text-[11px] text-[#64748B]">${escapeHtml(item.trainType || '')}</span>
          </div>
          <div class="mt-1.5 text-sm font-semibold text-[#0F172A] truncate">${escapeHtml(item.trainName)}</div>
          <div class="mt-0.5 text-xs text-[#64748B] truncate">${escapeHtml(item.source)} → ${escapeHtml(item.destination)}</div>
        `;
        card.addEventListener('click', () => {
          openTrain(item.trainNumber, $('journeyDateInput').value || state.journeyDate);
        });
        list.appendChild(card);
      });
    } catch (err) {
      list.innerHTML = `<div class="text-xs text-red-600">${err.message}</div>`;
    }
  }

  // --- Live Tracking ---
  async function openTrain(trainNumber, journeyDate, readOnlyShare = false) {
    state.trainNumber = trainNumber;
    state.journeyDate = journeyDate || localIsoDate();
    state.readOnlyShare = readOnlyShare;
    showTracking();
    await fetchLiveTrain();

    if (state.pollTimer) clearInterval(state.pollTimer);
    state.pollTimer = setInterval(fetchLiveTrain, 30000);
  }

  async function fetchLiveTrain() {
    if (!state.trainNumber) return;
    $('trackingError').classList.add('hidden');
    $('refreshBtn').textContent = 'Refreshing...';

    try {
      const res = await fetch(
        `/api/v1/trains/${encodeURIComponent(state.trainNumber)}/live?date=${encodeURIComponent(state.journeyDate)}`
      );
      const json = await res.json();
      if (!res.ok) throw new Error(json?.error?.message || 'Unable to load train status.');

      state.liveData = json.data;
      renderLiveTracking(state.liveData);
    } catch (err) {
      $('trackingError').textContent = err.message;
      $('trackingError').classList.remove('hidden');
    } finally {
      $('refreshBtn').textContent = 'Refresh';
    }
  }

  function statusBadgeClass(code) {
    if (code === 'ON_TIME' || code === 'EARLY' || code === 'COMPLETED') return 'bg-green-100 text-green-800';
    if (code === 'DELAYED') return 'bg-amber-100 text-amber-800';
    if (code === 'CANCELLED') return 'bg-red-100 text-red-800';
    return 'bg-slate-100 text-slate-700';
  }

  function updateFavButton() {
    if (!state.trainNumber) return;
    const fav = isFavourite(state.trainNumber);
    $('favToggleBtn').textContent = fav ? '★ Saved' : '☆ Save';
    $('favToggleBtn').setAttribute('aria-pressed', String(fav));
  }

  function renderLiveTracking(data) {
    const { status, route } = data;
    if (!state.readOnlyShare) {
      addRecent({
        trainNumber: status.trainNumber,
        trainName: status.trainName,
        source: route.sourceStationName,
        destination: route.destinationStationName,
      });
    }

    $('trackTrainNumber').textContent = status.trainNumber;
    $('trackTrainName').textContent = status.trainName;
    $('trackRouteSubtitle').textContent = `${route.sourceStationName} → ${route.destinationStationName} (${status.journeyDate})`;

    const badge = $('trackStatusBadge');
    badge.textContent = status.statusMessage || status.status;
    badge.className = `rounded-full px-2.5 py-0.5 text-xs font-semibold ${statusBadgeClass(status.status)}`;

    const updatedTime = status.lastUpdatedAt
      ? new Date(status.lastUpdatedAt).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' })
      : '--';
    $('trackUpdatedLabel').textContent = `${status.providerName} • Updated ${updatedTime}${status.isStale ? ' (Cached)' : ''}`;

    updateFavButton();

    $('metricCurrentStation').textContent = status.currentStation
      ? `${status.currentStation.stationName} (${status.currentStation.stationCode})`
      : '--';
    $('metricNextStation').textContent = status.nextStation
      ? `${status.nextStation.stationName} (${status.nextStation.stationCode})`
      : 'Destination reached';
    $('metricProgress').textContent = `${status.progressPercentage}%`;
    $('metricProgress').setAttribute('aria-valuenow', String(status.progressPercentage));
    $('metricProgressBar').style.width = `${status.progressPercentage}%`;
    $('metricDistance').textContent = `${status.distanceCoveredKm} / ${status.totalDistanceKm} km`;
    $('positionSourceLabel').textContent = status.position ? `• ${status.position.label}` : '';

    renderTimeline(route.stations || []);
    renderMap(route, status);
    fetchWeather(status.currentStation, status.nextStation);
  }

  function renderTimeline(stations) {
    $('stationCountLabel').textContent = `${stations.length} stops`;
    const list = $('timelineList');
    list.innerHTML = '';

    stations.forEach((s) => {
      const isCurrent = s.status === 'CURRENT';
      const isDone = s.status === 'COMPLETED';
      const dotColor = isCurrent ? 'bg-[#2563EB] ring-4 ring-blue-100' : isDone ? 'bg-[#22C55E]' : 'bg-[#CBD5E1]';
      const arr = s.actualArrival || s.estimatedArrival || s.scheduledArrival || '--';
      const dep = s.actualDeparture || s.estimatedDeparture || s.scheduledDeparture || '--';

      const row = document.createElement('div');
      row.className = `flex gap-3 rounded-xl p-3 border transition ${isCurrent ? 'border-[#93C5FD] bg-blue-50/60 shadow-sm' : 'border-transparent hover:border-[#E2E8F0] hover:bg-[#F8FAFC]'}`;
      row.innerHTML = `
        <div class="flex flex-col items-center pt-1.5">
          <span class="h-2.5 w-2.5 rounded-full ${dotColor}"></span>
        </div>
        <div class="flex-1 min-w-0">
          <div class="flex items-center justify-between gap-2">
            <div class="text-xs font-semibold text-[#0F172A] truncate">${escapeHtml(s.stationName)} <span class="text-[#64748B]">(${escapeHtml(s.stationCode)})</span></div>
            <span class="text-[11px] text-[#64748B]">${Math.round(s.distanceFromSourceKm)} km</span>
          </div>
          <div class="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-[#64748B]">
            <span>Arr: <strong class="text-[#0F172A]">${arr}</strong></span>
            <span>Dep: <strong class="text-[#0F172A]">${dep}</strong></span>
            ${s.platform ? `<span>PF ${s.platform}</span>` : ''}
            ${s.delayMinutes > 0 ? `<span class="text-amber-700 font-medium">+${Math.round(s.delayMinutes)}m</span>` : ''}
          </div>
        </div>
      `;
      list.appendChild(row);
    });
  }

  async function fetchWeather(currentStation, nextStation) {
    const loadCard = async (station, elId, forecast) => {
      const el = $(elId);
      if (!station) {
        el.textContent = 'Station unavailable';
        return;
      }
      try {
        const res = await fetch(
          `/api/v1/weather/coordinates?lat=${station.latitude}&lon=${station.longitude}&name=${encodeURIComponent(station.stationName)}&forecast=${forecast}`
        );
        const json = await res.json();
        if (!res.ok) throw new Error(json?.error?.message || 'Weather unavailable');
        const w = json.data;
        el.innerHTML = `
          <div class="flex items-center justify-between">
            <div>
              <div class="text-lg font-bold text-[#0F172A]">${Math.round(w.temperature)}°C</div>
              <div class="text-xs capitalize text-[#64748B]">${escapeHtml(w.condition)} • ${escapeHtml(station.stationName)}</div>
            </div>
            <div class="text-right text-xs text-[#64748B]">
              <div>Humidity: ${w.humidity}%</div>
              <div>Wind: ${w.windSpeed} km/h</div>
            </div>
          </div>
        `;
      } catch (err) {
        el.innerHTML = `<span class="text-xs text-[#64748B]">${err.message}</span>`;
      }
    };

    loadCard(currentStation, 'currentWeatherBox', false);
    loadCard(nextStation, 'nextWeatherBox', true);
  }

  // --- MapLibre + Turf.js ---
  function initMapIfNeeded() {
    if (state.map) return;
    state.map = new maplibregl.Map({
      container: 'mapContainer',
      style: DARK_STYLE,
      center: [78.9629, 20.5937],
      zoom: 4.3,
    });
    state.map.addControl(new maplibregl.NavigationControl(), 'top-left');
  }

  function renderMap(route, status) {
    initMapIfNeeded();
    const map = state.map;

    const draw = () => {
      const coords = route.geometry?.coordinates || [];
      let completedCoords = [];
      let remainingCoords = coords;

      if (coords.length >= 2 && status.position && window.turf) {
        try {
          const line = turf.lineString(coords);
          const pt = turf.point([status.position.longitude, status.position.latitude]);
          const snapped = turf.nearestPointOnLine(line, pt);
          const slicedDone = turf.lineSlice(turf.point(coords[0]), snapped, line);
          const slicedRem = turf.lineSlice(snapped, turf.point(coords[coords.length - 1]), line);
          completedCoords = slicedDone.geometry.coordinates;
          remainingCoords = slicedRem.geometry.coordinates;
        } catch {
          remainingCoords = coords;
        }
      }

      const setSource = (id, lineCoords, color) => {
        const geojson = {
          type: 'Feature',
          geometry: { type: 'LineString', coordinates: lineCoords },
        };
        if (map.getSource(id)) {
          map.getSource(id).setData(geojson);
        } else {
          map.addSource(id, { type: 'geojson', data: geojson });
          map.addLayer({
            id,
            type: 'line',
            source: id,
            layout: { 'line-cap': 'round', 'line-join': 'round', visibility: state.showRoute ? 'visible' : 'none' },
            paint: { 'line-color': color, 'line-width': 4, 'line-opacity': 0.9 },
          });
        }
      };

      setSource('route-remaining', remainingCoords, '#3B82F6');
      setSource('route-completed', completedCoords, '#22C55E');

      // Station markers
      state.stationMarkers.forEach((m) => m.remove());
      state.stationMarkers = [];
      if (state.showStations) {
        (route.stations || []).forEach((s) => {
          const el = document.createElement('div');
          el.className = 'h-2.5 w-2.5 rounded-full border border-white cursor-pointer';
          el.style.backgroundColor = s.status === 'COMPLETED' ? '#22C55E' : s.status === 'CURRENT' ? '#2563EB' : '#94A3B8';
          const marker = new maplibregl.Marker({ element: el })
            .setLngLat([s.longitude, s.latitude])
            .setPopup(new maplibregl.Popup({ offset: 8 }).setHTML(`<strong>${escapeHtml(s.stationName)}</strong> (${escapeHtml(s.stationCode)})`))
            .addTo(map);
          state.stationMarkers.push(marker);
        });
      }

      // Train marker
      if (state.trainMarker) state.trainMarker.remove();
      if (status.position) {
        const el = document.createElement('div');
        el.innerHTML = `
          <div style="position:relative;width:30px;height:30px;display:flex;align-items:center;justify-content:center;">
            <span class="train-pulse" style="position:absolute;inset:0;border-radius:9999px;background:rgba(34,197,94,0.4);"></span>
            <span style="position:relative;width:16px;height:16px;border-radius:9999px;background:#22C55E;border:2.5px solid #FFFFFF;box-shadow:0 2px 8px rgba(0,0,0,0.5);"></span>
          </div>
        `;
        state.trainMarker = new maplibregl.Marker({ element: el })
          .setLngLat([status.position.longitude, status.position.latitude])
          .addTo(map);

        if (state.followMode) {
          map.flyTo({ center: [status.position.longitude, status.position.latitude], zoom: Math.max(map.getZoom(), 7) });
        }
      } else if (coords.length >= 2) {
        fitRouteBounds(coords);
      }
    };

    if (map.isStyleLoaded()) {
      draw();
    } else {
      map.once('load', draw);
    }
  }

  function fitRouteBounds(coords) {
    if (!state.map || !coords.length) return;
    const bounds = coords.reduce((b, c) => b.extend(c), new maplibregl.LngLatBounds(coords[0], coords[0]));
    state.map.fitBounds(bounds, { padding: 48 });
  }

  // --- Event Listeners ---
  $('journeyDateInput').value = state.journeyDate;

  $('homeBtn').addEventListener('click', showDashboard);
  $('backBtn').addEventListener('click', showDashboard);
  $('clearSearchBtn').addEventListener('click', () => $('searchResultsBox').classList.add('hidden'));
  $('clearRecentBtn').addEventListener('click', () => {
    const store = loadStore();
    store.recents = [];
    saveStore(store);
    renderDashboardLists();
  });

  $('heroSearchForm').addEventListener('submit', (e) => {
    e.preventDefault();
    performSearch($('heroSearchInput').value);
  });

  $('headerSearchForm').addEventListener('submit', (e) => {
    e.preventDefault();
    performSearch($('headerSearchInput').value);
  });

  $('refreshBtn').addEventListener('click', fetchLiveTrain);

  $('favToggleBtn').addEventListener('click', () => {
    if (!state.liveData) return;
    const { status, route } = state.liveData;
    toggleFavourite({
      trainNumber: status.trainNumber,
      trainName: status.trainName,
      source: route.sourceStationName,
      destination: route.destinationStationName,
    });
  });

  $('followBtn').addEventListener('click', () => {
    state.followMode = !state.followMode;
    $('followBtn').textContent = `Follow: ${state.followMode ? 'ON' : 'OFF'}`;
    $('followBtn').setAttribute('aria-pressed', String(state.followMode));
  });

  $('toggleRouteBtn').addEventListener('click', () => {
    state.showRoute = !state.showRoute;
    $('toggleRouteBtn').textContent = `Route: ${state.showRoute ? 'ON' : 'OFF'}`;
    $('toggleRouteBtn').setAttribute('aria-pressed', String(state.showRoute));
    const vis = state.showRoute ? 'visible' : 'none';
    ['route-completed', 'route-remaining'].forEach((id) => {
      if (state.map?.getLayer(id)) state.map.setLayoutProperty(id, 'visibility', vis);
    });
  });

  $('toggleStationsBtn').addEventListener('click', () => {
    state.showStations = !state.showStations;
    $('toggleStationsBtn').textContent = `Stations: ${state.showStations ? 'ON' : 'OFF'}`;
    $('toggleStationsBtn').setAttribute('aria-pressed', String(state.showStations));
    if (state.liveData) renderMap(state.liveData.route, state.liveData.status);
  });

  $('fitRouteBtn').addEventListener('click', () => {
    state.followMode = false;
    $('followBtn').textContent = 'Follow: OFF';
    const coords = state.liveData?.route?.geometry?.coordinates || [];
    fitRouteBounds(coords);
  });

  $('shareBtn').addEventListener('click', async () => {
    if (!state.trainNumber) return;
    try {
      const res = await fetch('/api/v1/shares', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ trainNumber: state.trainNumber, journeyDate: state.journeyDate }),
      });
      const json = await res.json();
      if (!res.ok || !json?.data?.shareId) {
        throw new Error(json?.error?.message || json?.detail || 'Unable to create share link.');
      }
      const shareUrl = `${window.location.origin}/?share=${json.data.shareId}`;
      $('shareLinkInput').value = shareUrl;
      $('shareModal').classList.remove('hidden');
      $('shareModal').classList.add('flex');
      $('closeShareBtn').focus();
    } catch (err) {
      alert(err.message || 'Unable to create share link.');
    }
  });

  $('copyShareBtn').addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText($('shareLinkInput').value);
      $('copyShareBtn').textContent = 'Copied!';
    } catch {
      $('shareLinkInput').select();
      $('copyShareBtn').textContent = 'Press Ctrl+C';
    }
    setTimeout(() => ($('copyShareBtn').textContent = 'Copy'), 1500);
  });

  $('closeShareBtn').addEventListener('click', () => {
    $('shareModal').classList.add('hidden');
    $('shareModal').classList.remove('flex');
    $('shareBtn').focus();
  });

  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && !$('shareModal').classList.contains('hidden')) {
      $('closeShareBtn').click();
    }
  });

  // --- Initial Boot (check ?share= or ?train=) ---
  const params = new URLSearchParams(window.location.search);
  const shareId = params.get('share');
  const trainParam = params.get('train');
  if (shareId) {
    fetch(`/api/v1/shares/${encodeURIComponent(shareId)}`)
      .then((r) => r.json())
      .then((json) => {
        if (json?.data?.share) {
          state.trainNumber = json.data.share.trainNumber;
          state.journeyDate = json.data.share.journeyDate;
          state.readOnlyShare = true;
          showTracking();
          $('favToggleBtn').classList.add('hidden');
          $('shareBtn').classList.add('hidden');
          state.liveData = json.data.live;
          renderLiveTracking(state.liveData);
          state.pollTimer = setInterval(fetchLiveTrain, 30000);
        } else {
          showDashboard();
        }
      })
      .catch(showDashboard);
  } else if (trainParam) {
    openTrain(trainParam, params.get('date') || state.journeyDate);
  } else {
    renderDashboardLists();
  }
})();
