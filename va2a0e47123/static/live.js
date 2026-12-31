"use strict";
const $ = (s, el = document) => el.querySelector(s), $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const hm = m => { m = ((Math.round(m) % 1440) + 1440) % 1440; return String(m / 60 | 0).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0"); };
const api = async (path, post) => {
  const r = await fetch("/api/" + path, post ? { method: "POST" } : {}), j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof j.detail === "string" ? j.detail : "The server could not do that");
  return j;
};
const toast = t => { $(".toast")?.remove(); const e = document.createElement("div"); e.className = "toast"; e.textContent = t; document.body.append(e); setTimeout(() => e.remove(), 4200); };
const band = m => m < 5 ? 0 : m < 30 ? 1 : 2, says = m => m < 5 ? "on time" : `${m} min late`;
const remember = (k, v) => { try { return v === undefined ? localStorage.getItem(k) : localStorage.setItem(k, v); } catch { return null; } };

let W, S = [], N = null, trains = [], area = "SA", tab = "ahead", picked = null, route = null, link = null, view = { x: 0, y: 0, k: 1 }, anim = null, dpr = 1, vw = 0, vh = 0, asking = false;
const map = $("#map"), ctx = map.getContext("2d");
const COS = Math.cos(13 * Math.PI / 180), P = (lon, lat) => [(lon - 78.5) * COS * 100, (13 - lat) * 100];
const sx = x => (x - view.x) * view.k + vw / 2, sy = y => (y - view.y) * view.k + vh / 2;

/* The real clock, always Indian time, whatever the computer is set to */
const IST = () => { const d = new Date(Date.now() + 330 * 60000); return { sec: d.getUTCHours() * 3600 + d.getUTCMinutes() * 60 + d.getUTCSeconds() + d.getUTCMilliseconds() / 1000, d }; };
const minuteNow = () => IST().sec / 60;

/* Map */
const wide = () => innerWidth > 820;
function room() {                                       // the part of the window not covered by the bar and the panels
  const top = $("#topbar").offsetHeight, side = $("#panel");
  return innerWidth > 820 ? { l: 20, r: side.offsetWidth + 34, t: top + 16, b: 20 } : { l: 0, r: 0, t: top + 12, b: innerHeight - side.offsetTop + 8 };
}
function look(x0, y0, x1, y1, quick) {
  const p = room(), w = vw - p.l - p.r, h = vh - p.t - p.b, k = Math.min(w / (x1 - x0), h / (y1 - y0)) * .96;
  const to = { k, x: (x0 + x1) / 2 + (p.r - p.l) / 2 / k, y: (y0 + y1) / 2 + (p.b - p.t) / 2 / k };
  if (quick || matchMedia("(prefers-reduced-motion: reduce)").matches) { view = to; anim = null; } else anim = { from: { ...view }, to, t: performance.now() };
}
const lookAll = q => { const xs = [], ys = []; for (const r of W.land.state) for (const c of r) { const [x, y] = P(...c); xs.push(x); ys.push(y); } look(Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys), q); };
const lookArea = q => { const [x, y] = S[W.index.get(area)], r = W.area_km * .95; look(x - r, y - r, x + r, y + r, q); };
const DAY = { sea: "#c3dcdf", near: "#e1eae6", land: "#f6f9f4", edge: "#a0b8ba", track: "#62767e", text: "#283a42", halo: "#f6f9f4" };
const NIGHT = { sea: "#0c222b", near: "#122c36", land: "#1b3a45", edge: "#375c68", track: "#7a98a3", text: "#d6e4e8", halo: "#16303a" };
function shapes() {
  const make = rings => { const p = new Path2D(); for (const r of rings) { r.forEach((c, i) => { const [x, y] = P(...c); i ? p.lineTo(x, y) : p.moveTo(x, y); }); p.closePath(); } return p; };
  W.path = { state: make(W.land.state), near: make(W.land.near) }; W.track = [new Path2D(), new Path2D()];
  for (const [a, b, n] of W.links) { const p = W.track[n > 1 ? 1 : 0]; p.moveTo(...S[a]); p.lineTo(...S[b]); }
}
function where(t, m) {
  const a = S[t.a]; if (t.b < 0) return a;
  let at = m; if (at < t.enter - 720) at += 1440;                 // just after midnight
  const b = S[t.b], f = Math.max(0, Math.min(1, (at - t.enter) / Math.max(1, t.leave - t.enter)));
  return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f];
}
function draw() {
  const m = minuteNow(), night = m < 360 || m >= 1110, c = night ? NIGHT : DAY; document.body.classList.toggle("night", night);
  const css = getComputedStyle(document.body), col = ["--ok", "--mid", "--bad"].map(v => css.getPropertyValue(v).trim()), k = view.k;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.fillStyle = c.sea; ctx.fillRect(0, 0, vw, vh);
  ctx.save(); ctx.translate(vw / 2 - view.x * k, vh / 2 - view.y * k); ctx.scale(k, k); ctx.lineJoin = ctx.lineCap = "round";
  ctx.fillStyle = c.near; ctx.fill(W.path.near); ctx.strokeStyle = c.edge; ctx.globalAlpha = .5; ctx.lineWidth = .8 / k; ctx.stroke(W.path.near); ctx.globalAlpha = 1;
  ctx.fillStyle = c.land; ctx.fill(W.path.state); ctx.lineWidth = 1.2 / k; ctx.stroke(W.path.state);
  const [hx, hy] = S[W.index.get(area)]; ctx.beginPath(); ctx.arc(hx, hy, W.area_km * .9, 0, 7); ctx.fillStyle = night ? "rgba(255,181,46,.08)" : "rgba(255,190,20,.17)"; ctx.fill();
  ctx.strokeStyle = night ? "rgba(255,181,46,.6)" : "rgba(168,120,0,.6)"; ctx.lineWidth = 1.5 / k; ctx.setLineDash([6 / k, 5 / k]); ctx.stroke(); ctx.setLineDash([]);
  const w = Math.max(.7, Math.min(2.1, k / 1.6));
  ctx.strokeStyle = c.track; ctx.globalAlpha = .85; ctx.lineWidth = w / k; ctx.stroke(W.track[0]); ctx.lineWidth = w * 2.6 / k; ctx.stroke(W.track[1]);
  ctx.globalAlpha = 1; ctx.strokeStyle = c.land; ctx.lineWidth = w * .9 / k; ctx.stroke(W.track[1]);
  if (route) { ctx.beginPath(); route.forEach((s, i) => i ? ctx.lineTo(...S[s]) : ctx.moveTo(...S[s])); ctx.strokeStyle = css.getPropertyValue("--blue"); ctx.globalAlpha = .5; ctx.lineWidth = 7 / k; ctx.stroke(); ctx.globalAlpha = 1; }
  if (link) { ctx.beginPath(); ctx.moveTo(...S[link[0]]); ctx.lineTo(...S[link[1]]); ctx.strokeStyle = css.getPropertyValue("--lamp"); ctx.lineWidth = 10 / k; ctx.globalAlpha = .75; ctx.stroke(); ctx.globalAlpha = 1; }
  ctx.restore();
  const seen = (x, y, q = 20) => x > -q && y > -q && x < vw + q && y < vh + q;
  if (k > 2.6) for (let i = 0; i < S.length; i++) { const x = sx(S[i][0]), y = sy(S[i][1]); if (!seen(x, y)) continue; ctx.beginPath(); ctx.arc(x, y, W.stations[i][5] ? 4 : k > 6 ? 3 : 1.9, 0, 7); ctx.fillStyle = c.land; ctx.fill(); ctx.strokeStyle = c.text; ctx.lineWidth = 1.1; ctx.stroke(); }
  const size = Math.max(2.7, Math.min(6.4, 1.9 + k * .75));
  for (const t of [...trains].sort((a, b) => a.real - b.real || a.late - b.late)) {
    const [mx, my] = where(t, m), x = t.x = sx(mx), y = t.y = sy(my); if (!seen(x, y)) continue;
    const r = size * (t.real ? 1.25 : 1); ctx.beginPath();
    if (t.b >= 0) { const an = Math.atan2(S[t.b][1] - S[t.a][1], S[t.b][0] - S[t.a][0]); ctx.save(); ctx.translate(x, y); ctx.rotate(an); ctx.moveTo(r * 1.75, 0); ctx.lineTo(r * .35, r); ctx.lineTo(-r * 1.1, r); ctx.lineTo(-r * 1.1, -r); ctx.lineTo(r * .35, -r); ctx.closePath(); ctx.restore(); }
    else ctx.arc(x, y, r, 0, 7);
    ctx.fillStyle = t.real ? col[band(t.late)] : c.land; ctx.fill(); ctx.strokeStyle = t.real ? c.halo : css.getPropertyValue("--soft"); ctx.lineWidth = t.real ? 1.1 : 1.6; ctx.stroke();
    if (t.k === picked) { ctx.beginPath(); ctx.arc(x, y, r + 6, 0, 7); ctx.strokeStyle = css.getPropertyValue("--ink"); ctx.lineWidth = 2.5; ctx.stroke(); }
  }
  const boxes = [], put = (x, y, text, font, force) => {
    ctx.font = font; const q = ctx.measureText(text).width, b = [x + 9, y - 9, x + 11 + q, y + 9];
    if (!seen(x, y, 0) || (!force && boxes.some(o => b[0] < o[2] && b[2] > o[0] && b[1] < o[3] && b[3] > o[1]))) return;
    boxes.push(b); ctx.lineWidth = 3.5; ctx.strokeStyle = c.halo; ctx.strokeText(text, x + 10, y + 5); ctx.fillStyle = c.text; ctx.fillText(text, x + 10, y + 5);
  };
  ctx.lineJoin = "round"; const p = trains.find(t => t.k === picked); if (p?.x) put(p.x + 3, p.y - 12, p.id, "700 15px Anek", true);
  for (const i of W.cities) put(sx(S[i][0]), sy(S[i][1]), W.stations[i][1], `600 ${k > 2.6 ? 16 : 14.5}px Anek`);
  if (k > 4.2) for (let i = 0; i < S.length; i++) if (!W.cityset.has(i)) put(sx(S[i][0]), sy(S[i][1]), W.stations[i][1], "450 14px Anek");
  if (k < 2.2 && vw > 820) { ctx.font = "500 15px Anek"; ctx.fillStyle = c.text; ctx.globalAlpha = .5; ctx.textAlign = "center"; for (const [n, lo, la] of W.region.labels) { const [x, y] = P(lo, la); ctx.fillText(n, sx(x), sy(y)); } ctx.textAlign = "left"; ctx.globalAlpha = 1; }
}
let lastDraw = 0;
function loop(t) {
  if (anim) { const f = Math.min(1, (t - anim.t) / 650), e = 1 - (1 - f) ** 3; for (const q of ["x", "y", "k"]) view[q] = anim.from[q] + (anim.to[q] - anim.from[q]) * e; if (f === 1) anim = null; }
  if (anim || dragging || t - lastDraw > 200) {                    // trains move slowly in real life, five pictures a second is enough
    lastDraw = t; draw(); const { sec, d } = IST(); $("#time").textContent = hm(sec / 60 | 0) + ":" + String(sec % 60 | 0).padStart(2, "0");
    $("#date").textContent = d.toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" });
  }
  requestAnimationFrame(loop);
}

/* Data */
async function pull() {
  try { N = await api("now"); trains = N.trains.map(([k, id, name, kind, cls, a, b, enter, leave, late, real]) => ({ k, id, name, kind, cls, a, b, enter, leave, late, real })); source(); }
  catch (e) { toast("The live page stopped answering. Is the server still running?"); }
}
const areaName = () => W.stations[W.index.get(area)][1];
function source() {
  const n = N.trains.length, ago = N.updated === null ? "" : N.updated < 60 ? "just now" : `${Math.round(N.updated / 60)} min ago`;
  const head = `<p><b>${n}</b> trains should be on the line now. ${N.real ? `<b>${N.real}</b> show their real delay, updated ${ago}.` : "All are shown where the timetable puts them."}</p>`;
  if (W.region.sample) $("#source").innerHTML = head + `<p class="soft sm">This page follows the real clock, but the trains are invented.</p>`;
  else if (W.region.web && !N.has_key) {
    if ($("#keybox")) return;                                        // do not disturb someone who is typing
    $("#source").innerHTML = head + `<div id="keybox"></div>`; window.keyForm?.($("#keybox"), async () => { $("#keybox").remove(); await pull(); refresh(); });
  }
  else if (!N.has_key) $("#source").innerHTML = head + `<p class="soft sm">To see real delays, add your RailRadar key to the <code>RAIL_API_KEY</code> line of the <code>.env</code> file, then reload this page.</p>`;
  else {
    $("#source").innerHTML = head + `<div class="row"><button class="primary" id="ask"></button><span class="soft sm">Uses up to 3 of your ${N.left} requests</span></div>${trouble ? `<p class="trouble" role="alert"><b>No real delays.</b> ${esc(trouble)} ${W.region.web ? "" : "To find the cause, close this program and double-click <code>check_live.bat</code>."}</p>` : ""}`;
    if (W.region.web) { $("#source").insertAdjacentHTML("beforeend", `<button class="link sm" id="forget">Remove my key from this browser</button>`); $("#forget").onclick = async () => { await window.forgetKey(); trouble = ""; pull(); }; }
    $("#ask").textContent = asking ? "Asking" : `Get real delays near ${areaName()}`; $("#ask").disabled = asking || N.left < 1; $("#ask").onclick = refresh;
  }
}
let trouble = "";
async function refresh() {
  asking = true; trouble = ""; source();
  try {
    const r = await api(`now/refresh/${area}`, true); await pull();
    trouble = r.problem || ""; toast(r.problem || (r.matched ? `Real delays for ${r.matched} trains, from ${r.stations.join(", ")}` : "No live reports for these stations right now")); show();
  } catch (e) { trouble = e.message; }
  asking = false; source();
}

/* Panels */
function why(c) {                                          // one honest sentence about the size of the gain
  const me = c.options[c.choice], best = c.options.reduce((a, o) => o.extra < a.extra ? o : a), next = c.options.filter(o => o !== me).reduce((a, o) => o.extra < a.extra ? o : a);
  const track = c.facts.track.replace(/ Jn/g, ""), n = me.extra - next.extra;
  if (n === 0) { const worst = c.options.reduce((a, o) => o.extra > a.extra ? o : a); return `On ${track}. Letting ${next.train} go first is just as good${worst.extra > me.extra ? `, but ${worst.train} first would cost ${worst.extra - me.extra} weighted late minutes` : ""}.`; }
  return best === me || n <= 0 ? `On ${track}. This gives ${-n} fewer weighted late minutes nearby than letting ${next.train} go first.`
    : `On ${track}. This keeps the normal priority. The simulation favours ${best.train} by ${me.extra - best.extra} weighted late minutes, so check this one yourself.`;
}
const body = $("#body");
const bind = () => $$("[data-k]", body).forEach(b => b.onclick = () => pick(b.dataset.k));
async function show() {
  const mine = tab; link = null;
  if (mine === "ahead") {
    if (!body.dataset.ahead) body.innerHTML = `<p class="soft">Working out the next hour near ${esc(areaName())}</p>`;
    try {
      const r = await api(`now/ahead/${area}`); if (tab !== mine) return; body.dataset.ahead = 1;
      body.innerHTML = `<p class="soft">${r.choices.length ? `Within ${W.area_km} km of ${esc(areaName())}, these trains will want the same track. Advice from the agent:` : ""}</p>` + (r.choices.map((c, i) => {
        const t = c.options.find(o => o.k === c.options[c.choice].k);
        return `<article class="choice"><time>${hm(c.at)}</time><div><h2>${t.goes_now ? "Send" : "Wait for"} ${esc(t.train)}${t.goes_now ? " first" : ""}</h2><p class="soft">${esc(t.name)}</p><p>${esc(why(c))}</p>
          <p class="soft">${c.real === c.options.length ? "Uses real delays for these trains" : c.real ? `Uses real delays for ${c.real} of these ${c.options.length} trains` : "Assumes these trains run to the timetable"}</p><button class="show" data-i="${i}">Show on the map</button></div></article>`;
      }).join("") || `<h1>No hard choices</h1><p class="lead">Nothing near ${esc(areaName())} needs a difficult decision before ${hm(r.minute + 60)}. Choose a busier place on the map, such as Chennai or Vijayawada.</p>`)
        + `<p class="soft sm" style="margin-top:16px">For study only. Freight trains, signals and track repairs are not known here, and nothing is sent to Indian Railways.</p>`;
      $$(".show", body).forEach(b => b.onclick = () => { link = r.choices[+b.dataset.i].link; const [a, z] = link.map(i => S[i]), x = (a[0] + z[0]) / 2, y = (a[1] + z[1]) / 2; look(x - 22, y - 22, x + 22, y + 22); });
    } catch (e) { body.innerHTML = `<p>${esc(e.message)}</p>`; }
  } else if (mine === "station") board(await api(`now/board/${area}`), mine);
  else if (mine === "find") {
    body.innerHTML = `<label for="q" style="margin-top:0">Train number, name or place</label><input type="search" id="q" autocomplete="off" placeholder="12676, Vande Bharat, Kochi"><div class="list" id="hits"></div>`;
    const q = $("#q"); let n = 0; q.oninput = async () => {
      const mark = ++n, r = q.value.trim().length > 1 ? await api("now/find?q=" + encodeURIComponent(q.value)) : []; if (mark !== n) return;
      $("#hits").innerHTML = r.map(([k, id, name, kind, late, real, on, due]) => `<button data-k="${esc(k)}"><b>${esc(id)}</b><span>${esc(name)}</span><span class="lateness ${real ? ["", "mid", "bad"][band(late)] : ""}">${real ? says(late) : on ? "on the line" : hm(due)}</span><small>${esc(kind)}${on ? "" : `, enters at ${hm(due)}`}</small></button>`).join("") || (q.value.trim().length > 1 ? `<p class="soft">No train on the line or due in the next four hours matches.</p>` : ""); bind();
    }; q.focus();
  }
}
function board(r, mine) {
  if (tab !== mine) return;
  body.innerHTML = `<h1>${esc(areaName())}</h1>${N.has_key ? `<div class="row" style="margin-top:8px"><button class="plain" id="real">${r.fresh ? "Real delays are up to date" : "Get real delays here"}</button><span class="soft sm">${r.fresh ? "" : "Uses 1 request"}</span></div>` : ""}
    <div class="led"><table><tr><th>Train</th><th></th><th class="n">Time</th><th class="n">Expected</th></tr>` + (r.rows.map(([k, id, name, to, due, late, real, last, pf]) =>
    `<tr data-k="${esc(k)}"><td class="no">${esc(id)}</td><td>${esc(name)}<small>${last ? "ends here" : "to " + esc(to)}${pf ? `, platform ${esc(pf)}` : ""}</small></td><td class="n">${hm(due)}</td><td class="n ${real ? late < 5 ? "good" : "late" : "unknown"}">${real ? hm(due + late) : "not known"}</td></tr>`).join("") || `<tr><td colspan="4">No train stops here in the next three hours.</td></tr>`) + `</table></div>`;
  bind(); const b = $("#real"); if (b) { b.disabled = r.fresh; b.onclick = async () => { b.disabled = true; b.textContent = "Asking"; try { board(await api(`now/board/${area}`, true), mine); pull(); } catch (e) { toast(e.message); show(); } }; }
}
async function pick(k) {
  let r; try { r = await api("now/train/" + encodeURIComponent(k)); } catch (e) { return toast(e.message); }
  picked = k; route = r.path; link = null; tab = "train"; tabs();
  const next = r.stops.findIndex(s => !s[3]);
  body.innerHTML = `<button class="plain" id="back">Back</button><h1 style="margin-top:14px">${esc(r.id)}</h1><p class="lead">${esc(r.name)}</p><p class="soft">${esc(r.kind)}, ${esc(r.from)} to ${esc(r.to)}</p>
    <p style="margin-top:10px">${r.real ? `<span class="lateness ${["", "mid", "bad"][band(r.late)]}">${says(r.late)}</span> as reported at ${esc(r.seen[0])}, ${r.seen[1] < 1 ? "just now" : r.seen[1] + " min ago"}` : "Its real delay is not known, so this follows the timetable."}</p>
    <ol class="stops">${r.stops.map(([s, due, halts, gone], i) => halts || i === next ? `<li class="${gone ? "gone" : ""} ${i === next ? "now" : ""} ${halts ? "" : "pass"}"><span>${hm(due)}</span><i></i><span>${esc(W.stations[s][1])}</span><span class="soft">${!gone && r.real && r.late >= 1 ? "expect " + hm(due + r.late) : ""}</span></li>` : "").join("")}</ol>`;
  $("#back").onclick = () => { picked = route = null; tab = "ahead"; tabs(); show(); };
  const xs = r.path.map(i => S[i][0]), ys = r.path.map(i => S[i][1]); look(Math.min(...xs) - 8, Math.min(...ys) - 8, Math.max(...xs) + 8, Math.max(...ys) + 8);
}
const tabs = () => $$("[role=tab]").forEach(b => b.setAttribute("aria-selected", b.dataset.tab === tab));
$$("[role=tab]").forEach(b => b.onclick = () => { tab = b.dataset.tab; picked = route = null; delete body.dataset.ahead; tabs(); body.scrollTop = 0; show(); });

/* Choosing a place */
function setArea(c, stay) {
  area = c; remember("live-area", c); const s = W.stations[W.index.get(c)]; $("#board-ta").textContent = s[2]; $("#board-ta").hidden = !s[2]; $("#board-en").textContent = s[1];
  delete body.dataset.ahead; if (tab === "train") { tab = "ahead"; picked = route = null; tabs(); } if (N) { source(); show(); } if (!stay) lookArea();
}
$("#board").onclick = () => {
  const d = $("#dialog"); d.innerHTML = `<h1>Watch another place</h1><label for="pq">Station</label><input type="search" id="pq" autocomplete="off"><div class="pick"></div><div class="row"><button class="plain" id="shut">Close</button></div>`;
  const fill = () => { const q = $("#pq").value.toLowerCase().trim(), all = q ? W.stations.map((s, i) => i).filter(i => W.stations[i][6] && (W.stations[i][1].toLowerCase().includes(q) || W.stations[i][2].includes(q) || W.stations[i][0].toLowerCase() === q)) : W.cities;
    $(".pick").innerHTML = all.slice(0, 60).map(i => `<button data-c="${W.stations[i][0]}"><span>${esc(W.stations[i][1])}</span><span class="soft">${esc(W.stations[i][2])}</span></button>`).join("") || `<p class="soft">No station with that name.</p>`; $$(".pick button").forEach(b => b.onclick = () => { d.close(); setArea(b.dataset.c); }); };
  fill(); d.showModal(); $("#pq").oninput = fill; $("#shut").onclick = () => d.close(); $("#pq").focus();
};
$("#dialog").onclick = e => { if (e.target.id === "dialog") e.target.close(); };

/* Mouse and touch */
let dragging = null, moved = 0; const touches = new Map();
const near = (x, y) => { let best = null, d = 14; for (const t of trains) { const q = Math.hypot((t.x ?? -99) - x, (t.y ?? -99) - y); if (q < d) { d = q; best = t; } } return best; };
const nearStation = (x, y) => { let best = null, d = 12; if (view.k > 2.6) S.forEach((s, i) => { const q = Math.hypot(sx(s[0]) - x, sy(s[1]) - y); if (q < d) { d = q; best = i; } }); else for (const i of W.cities) { const q = Math.hypot(sx(S[i][0]) - x, sy(S[i][1]) - y); if (q < d) { d = q; best = i; } } return best; };
const zoom = (x, y, f) => { anim = null; const k = Math.max(.4, Math.min(40, view.k * f)); view.x += (x - vw / 2) * (1 / view.k - 1 / k); view.y += (y - vh / 2) * (1 / view.k - 1 / k); view.k = k; };
map.onpointerdown = e => { map.setPointerCapture(e.pointerId); touches.set(e.pointerId, [e.clientX, e.clientY]); dragging = [e.clientX, e.clientY]; moved = 0; anim = null; };
map.onpointermove = e => {
  if (touches.has(e.pointerId)) {
    const old = touches.get(e.pointerId), two = [...touches.entries()].find(([i]) => i !== e.pointerId); touches.set(e.pointerId, [e.clientX, e.clientY]);
    if (two) { const o = two[1], a = Math.hypot(old[0] - o[0], old[1] - o[1]), b = Math.hypot(e.clientX - o[0], e.clientY - o[1]); if (a > 5) zoom((e.clientX + o[0]) / 2, (e.clientY + o[1]) / 2, b / a); moved = 99; }
    else { view.x -= (e.clientX - old[0]) / view.k; view.y -= (e.clientY - old[1]) / view.k; moved += Math.abs(e.clientX - old[0]) + Math.abs(e.clientY - old[1]); }
    return;
  }
  const t = near(e.clientX, e.clientY), s = t ? null : nearStation(e.clientX, e.clientY), tip = $("#tip"); map.classList.toggle("hit", !!t || s !== null); tip.classList.toggle("on", !!t || s !== null);
  if (t || s !== null) { tip.innerHTML = t ? `<b>${esc(t.id)}</b> ${esc(t.name)}<br>${t.real ? says(t.late) : "timetable position, delay not known"}` : esc(W.stations[s][1]); tip.style.left = Math.max(120, Math.min(innerWidth - 120, e.clientX)) + "px"; tip.style.top = e.clientY + "px"; }
};
const lift = e => { touches.delete(e.pointerId); if (!touches.size) { if (dragging && moved < 6 && e.type === "pointerup") { const t = near(e.clientX, e.clientY), s = t ? null : nearStation(e.clientX, e.clientY); if (t) pick(t.k); else if (s !== null && W.stations[s][6]) setArea(W.stations[s][0], true); } dragging = null; } };
map.onpointerup = map.onpointercancel = lift; map.onpointerleave = () => $("#tip").classList.remove("on");
map.addEventListener("wheel", e => { e.preventDefault(); zoom(e.clientX, e.clientY, Math.exp(-e.deltaY * .0014)); }, { passive: false });
$("#z-in").onclick = () => zoom(vw / 2, vh / 2, 1.5); $("#z-out").onclick = () => zoom(vw / 2, vh / 2, 1 / 1.5); $("#z-state").onclick = () => lookAll(); $("#z-area").onclick = () => lookArea();
function size() { dpr = Math.min(2, devicePixelRatio || 1); vw = innerWidth; vh = innerHeight; map.width = vw * dpr; map.height = vh * dpr; }
addEventListener("resize", size);

(async () => {
  size(); W = await api("world"); W.index = new Map(W.stations.map((s, i) => [s[0], i])); W.cityset = new Set(W.cities); S = W.stations.map(s => P(s[3], s[4])); shapes();
  const saved = remember("live-area"); area = W.index.has(saved) ? saved : W.index.has("SA") ? "SA" : W.stations[0][0];
  $("#grab").onclick = e => { const small = document.body.classList.toggle("bigmap"); e.currentTarget.setAttribute("aria-expanded", !small); $("#grab span").textContent = small ? "More details" : "More map"; lookAll(); };
  lookAll(true); setArea(area, true); requestAnimationFrame(loop); await pull(); show(); const want = new URLSearchParams(location.search).get("train"); if (want) pick(want);
  setInterval(pull, 30000); setInterval(() => { if (!document.hidden && (tab === "ahead" || tab === "station")) show(); }, 120000);
})().catch(e => toast("The page could not load: " + e.message));
