// Read-only view of published telemetry; never turn unknown/gap/provisional buckets into zero values.
(function () {
  const root = document.querySelector('[data-metrics]');
  if (!root) return;
  const windowPicker = document.getElementById('hours');
  const status = root.querySelector('[data-field="status"]');
  const note = root.querySelector('[data-field="note"]');
  const asOf = root.querySelector('[data-field="as-of"]');
  const charts = {};
  const pct = (value) => value === null || value === undefined ? '—' : `${(value * 100).toFixed(1)}%`;
  const num = (value) => value === null || value === undefined ? '—' : value.toLocaleString();
  const localTime = (value) => value.slice(11, 16);
  const line = (label, data, color) => ({
    label, data, borderColor: color, backgroundColor: color, borderWidth: 2.5, pointRadius: 0,
    pointHoverRadius: 4, tension: 0.2, spanGaps: false,
  });
  function draw(id, labels, datasets, percentage) {
    if (!window.Chart) throw new Error('Chart library unavailable');
    if (charts[id]) charts[id].destroy();
    charts[id] = new window.Chart(document.getElementById(id), {
      type: 'line', data: {labels, datasets}, options: {
        responsive: true, maintainAspectRatio: false, animation: false,
        interaction: {mode: 'index', intersect: false},
        plugins: {legend: {position: 'bottom', labels: {color: '#243e35', usePointStyle: true}},
          tooltip: {callbacks: {label: (ctx) => `${ctx.dataset.label}: ${percentage ? pct(ctx.parsed.y / 100) : num(ctx.parsed.y)}`}}},
        scales: {x: {ticks: {maxTicksLimit: 7, color: '#4f625b'}, grid: {display: false}},
          y: {beginAtZero: true, max: percentage ? 100 : undefined, ticks: {
            color: '#4f625b', callback: (value) => percentage ? `${value}%` : value,
          }}},
      },
    });
  }
  let sequence = 0;
  async function refresh() {
    const current = ++sequence;
    try {
      const response = await fetch(`/shop/metrics/history?hours=${windowPicker.value}`, {credentials: 'same-origin'});
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const payload = await response.json();
      if (current !== sequence) return;
      const rows = payload.buckets;
      const summary = payload.summary;
      for (const field of root.querySelectorAll('[data-summary]')) {
        const name = field.dataset.summary;
        field.textContent = summary ? (['sessions', 'searches', 'clicks', 'carts', 'orders'].includes(name) ? num(summary[name]) : pct(summary[name])) : '—';
      }
      asOf.textContent = payload.as_of.replace('T', ' ').slice(0, 19);
      const finalSessions = summary ? summary.final_session_buckets : 0;
      const finalEvents = summary ? summary.final_event_buckets : 0;
      const gaps = summary ? summary.gap_buckets : 0;
      status.textContent = payload.stale ? 'Telemetry delayed' : 'Published telemetry';
      note.textContent = `${finalSessions} final session buckets · ${finalEvents} final event buckets · ${gaps} gaps. ` +
        (payload.last_flush ? `Last writer flush ${payload.last_flush.replace('T', ' ')} UTC.` : 'Waiting for the first writer flush.') +
        (payload.stale ? ' Data may be stale.' : '');
      const labels = rows.map((row) => localTime(row.start));
      draw('conversion-chart', labels, [
        line('Search → cart', rows.map((row) => row.kpi === null ? null : row.kpi * 100), '#22614c'),
        line('Click share', rows.map((row) => row.click_share === null ? null : row.click_share * 100), '#bc7442'),
      ], true);
      draw('activity-chart', labels, [
        line('Searches', rows.map((row) => row.event_final ? row.counts.ev_searches : null), '#22614c'),
        line('Clicks', rows.map((row) => row.event_final ? row.counts.ev_clicks : null), '#ca7840'),
        line('Carts', rows.map((row) => row.event_final ? row.counts.ev_carts : null), '#8b79a7'),
        line('Orders', rows.map((row) => row.event_final ? row.counts.ev_orders : null), '#4978a6'),
      ], false);
    } catch (error) {
      if (current !== sequence) return;
      status.textContent = 'Data unavailable';
      note.textContent = 'Could not load read-only telemetry. Try refreshing the page.';
    }
  }
  windowPicker.addEventListener('change', refresh);
  refresh();
  setInterval(refresh, 30_000);
})();
