const TRAILER = { dry_van: 'Dry van', reefer: 'Reefer', flatbed: 'Flatbed' };
const VERDICT = { below_market: ['Below market', 'bad'], fair: ['Fair', 'ok'], above_market: ['Above market', 'good'] };
const money = (n) => '$' + Number(n).toLocaleString(undefined, { maximumFractionDigits: 0 });

async function api(path, options = {}) {
  const res = await fetch(path, { headers: { 'Content-Type': 'application/json' }, ...options });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join(', ') : data.detail;
    throw new Error(detail || 'Request failed');
  }
  return data;
}

const formData = (form) => Object.fromEntries([...new FormData(form)].filter(([, v]) => v !== ''));

async function loadCities() {
  const cities = await api('/api/cities');
  document.querySelectorAll('select.city').forEach((sel, i) => {
    for (const c of cities) sel.add(new Option(c, c));
    if (sel.name === 'destination') sel.selectedIndex = 1;
  });
}

async function refreshLoads() {
  const params = new URLSearchParams(formData(document.getElementById('filter-form')));
  const loads = await api('/api/loads?' + params);
  const body = document.getElementById('loads');
  body.innerHTML = '';
  if (!loads.length) {
    body.innerHTML = '<tr><td colspan="8" class="muted">No loads match. Post one above.</td></tr>';
    return;
  }
  for (const l of loads) {
    const [label, cls] = VERDICT[l.verdict];
    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td><strong></strong><div class="muted"></div></td>
      <td>${TRAILER[l.equipment]}</td>
      <td>${l.pickup_date}</td>
      <td>${Math.round(l.miles)}</td>
      <td>${money(l.offered_rate)}</td>
      <td>$${l.rate_per_mile.toFixed(2)}</td>
      <td><span class="tag ${cls}" title="Estimate ${money(l.estimated_rate)}">${label}</span></td>
      <td><button class="small">Book</button></td>`;
    // Text from users goes in with textContent so it can't inject HTML
    tr.querySelector('strong').textContent = `${l.origin} → ${l.destination}`;
    tr.querySelector('.muted').textContent = `${l.shipper} · ${l.weight_lbs.toLocaleString()} lbs`;
    tr.querySelector('button').onclick = () => book(l.id);
    body.appendChild(tr);
  }
}

async function book(id) {
  const carrier = prompt('Carrier name to book this load:');
  if (!carrier) return;
  try {
    await api(`/api/loads/${id}/status`, { method: 'PATCH', body: JSON.stringify({ status: 'booked', carrier }) });
    await refreshLoads();
  } catch (err) {
    alert(err.message);
  }
}

document.getElementById('estimate-form').onsubmit = async (e) => {
  e.preventDefault();
  const out = document.getElementById('estimate-result');
  try {
    const est = await api('/api/estimate?' + new URLSearchParams(formData(e.target)));
    out.textContent = `${Math.round(est.miles)} road miles · line haul ${money(est.linehaul)} + fuel ${money(est.fuel_surcharge)} = ${money(est.total)} ($${est.per_mile.toFixed(2)}/mile)`;
  } catch (err) {
    out.textContent = err.message;
  }
};

document.getElementById('post-form').onsubmit = async (e) => {
  e.preventDefault();
  const out = document.getElementById('post-result');
  const data = formData(e.target);
  data.weight_lbs = Number(data.weight_lbs);
  data.offered_rate = Number(data.offered_rate);
  try {
    const load = await api('/api/loads', { method: 'POST', body: JSON.stringify(data) });
    out.textContent = `Posted load #${load.id}. Estimated market rate: ${money(load.estimated_rate)}.`;
    e.target.reset();
    await refreshLoads();
  } catch (err) {
    out.textContent = err.message;
  }
};

document.getElementById('filter-form').onchange = refreshLoads;
loadCities().then(refreshLoads);
