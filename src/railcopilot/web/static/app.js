"use strict";
const $ = (s, el = document) => el.querySelector(s), $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const clock = m => { m = ((Math.round(m) % 1440) + 1440) % 1440; return String(m / 60 | 0).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0"); };
const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const band = m => m < 5 ? 0 : m < 30 ? 1 : 2;
const lateText = m => m < 1 ? "on time" : `${Math.round(m)} min late`;
const lateTag = m => `<span class="lateness ${["", "mid", "bad"][band(m)]}">${lateText(m)}</span>`;
const api = async (path, data) => {
  const r = await fetch("/api/" + path, data ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) } : {});
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof j.detail === "string" ? j.detail : "The server could not do that");
  return j;
};
const toast = t => { $(".toast")?.remove(); const e = document.createElement("div"); e.className = "toast"; e.textContent = t; document.body.append(e); setTimeout(() => e.remove(), 3200); };

let W, day, now = 0, server = 0, playing = false, speed = 4, busy = false, tab = "control", selected = null, live = null, register = null;
let show = [true, true, true], frame = null, trains = new Map(), view = { x: 0, y: 0, k: 1 }, hover = null, route = null, epoch = 0;

/* ---------- map projection ---------- */
const COS = Math.cos(11 * Math.PI / 180), P = (lon, lat) => [(lon - 78.5) * COS * 100, (11 - lat) * 100];
let S = [];                                             // station positions
const map = $("#map"), ctx = map.getContext("2d");
let dpr = 1, vw = 0, vh = 0, anim = null;
const sx = x => (x - view.x) * view.k + vw / 2, sy = y => (y - view.y) * view.k + vh / 2;

function room() {                                       // the part of the window not covered by the bar and the panels
  const top = $("#topbar").offsetHeight, side = $("#panel");
  return innerWidth > 820 ? { l: 20, r: side.offsetWidth + 34, t: top + 16, b: 96 } : { l: 0, r: 0, t: top + 12, b: innerHeight - side.offsetTop + 8 };
}
function look(x0, y0, x1, y1, quick) {
  const p = room(), w = vw - p.l - p.r, h = vh - p.t - p.b, k = Math.min(w / (x1 - x0), h / (y1 - y0)) * .96;
  const to = { k, x: (x0 + x1) / 2 + (p.r - p.l) / 2 / k, y: (y0 + y1) / 2 + (p.b - p.t) / 2 / k };
  if (quick || matchMedia("(prefers-reduced-motion: reduce)").matches) { view = to; anim = null; }
  else anim = { from: { ...view }, to, t: performance.now() };
}
const lookState = q => { const b = [Infinity, Infinity, -Infinity, -Infinity]; for (const r of W.land.state) for (const c of r) { const [x, y] = P(...c); b[0] = Math.min(b[0], x); b[1] = Math.min(b[1], y); b[2] = Math.max(b[2], x); b[3] = Math.max(b[3], y); } look(...b, q); };
const lookArea = () => { const [x, y] = S[code(day.area)], r = W.area_km * .95; look(x - r, y - r, x + r, y + r); };
const code = c => W.index.get(c);

/* ---------- light through the day ---------- */
const rgb = (c, a = 1) => `rgba(${c[0]},${c[1]},${c[2]},${a})`;
const LIGHT = { sea: [195, 220, 223], near: [225, 234, 230], land: [246, 249, 244], edge: [160, 184, 186], track: [98, 118, 126], text: [40, 58, 66], halo: [246, 249, 244] };
const NIGHT = { sea: [12, 34, 43], near: [18, 44, 54], land: [27, 58, 69], edge: [55, 92, 104], track: [122, 152, 163], text: [214, 228, 232], halo: [22, 48, 58] };
const DUSK = { sea: [44, 66, 92], near: [62, 74, 100], land: [84, 88, 112], edge: [120, 118, 140], track: [205, 188, 184], text: [252, 240, 228], halo: [58, 62, 86] };
const DAWN = { sea: [205, 209, 214], near: [234, 226, 218], land: [253, 246, 236], edge: [180, 178, 178], track: [110, 116, 124], text: [48, 52, 62], halo: [253, 246, 236] };
// Four designed moods. The map eases from one to the next in real time, so it never rests on a muddy mix.
function mood(m) { const h = ((m % 1440) + 1440) % 1440 / 60; return h < 5.2 || h >= 19.3 ? "night" : h < 7 ? "dawn" : h < 18 ? "day" : "dusk"; }
const MOODS = { day: LIGHT, dawn: DAWN, dusk: DUSK, night: NIGHT };
let ink = null;
function palette(m) {
  const name = mood(m), to = MOODS[name]; if (!ink) ink = JSON.parse(JSON.stringify(to));
  for (const k in to) ink[k] = ink[k].map((v, i) => Math.abs(to[k][i] - v) < .6 ? to[k][i] : v + (to[k][i] - v) * .07);
  const c = {}; for (const k in ink) c[k] = ink[k].map(Math.round); c.night = name === "night" || name === "dusk"; return c;
}

/* ---------- drawing ---------- */
function shapes() {
  const make = rings => { const p = new Path2D(); for (const r of rings) { r.forEach((c, i) => { const [x, y] = P(...c); i ? p.lineTo(x, y) : p.moveTo(x, y); }); p.closePath(); } return p; };
  W.path = { state: make(W.land.state), near: make(W.land.near) };
  W.track = [new Path2D(), new Path2D(), new Path2D()];
  for (const [a, b, n] of W.links) { const p = W.track[n === 1 ? 0 : n === 2 ? 1 : 2]; p.moveTo(...S[a]); p.lineTo(...S[b]); }
}
function where(t) {                                     // a train's position right now
  const a = S[t.a]; if (t.b < 0) return a;
  const b = S[t.b], f = Math.max(0, Math.min(1, (now - t.enter) / Math.max(1, t.leave - t.enter))), e = f * f * (3 - 2 * f) * .35 + f * .65;
  return [a[0] + (b[0] - a[0]) * e, a[1] + (b[1] - a[1]) * e];
}
function draw() {
  const c = palette(now), css = getComputedStyle(document.body), col = ["--ok", "--mid", "--bad"].map(v => css.getPropertyValue(v).trim());
  if (document.body.classList.contains("night") !== c.night) document.body.classList.toggle("night", c.night);
  const k = view.k;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.fillStyle = rgb(c.sea); ctx.fillRect(0, 0, vw, vh);
  ctx.save(); ctx.translate(vw / 2 - view.x * k, vh / 2 - view.y * k); ctx.scale(k, k); ctx.lineJoin = ctx.lineCap = "round";
  ctx.fillStyle = rgb(c.near); ctx.fill(W.path.near); ctx.strokeStyle = rgb(c.edge, .5); ctx.lineWidth = .8 / k; ctx.stroke(W.path.near);
  ctx.fillStyle = rgb(c.land); ctx.fill(W.path.state); ctx.strokeStyle = rgb(c.edge); ctx.lineWidth = 1.4 / k; ctx.stroke(W.path.state);
  // your area
  const [hx, hy] = S[code(day.area)]; ctx.beginPath(); ctx.arc(hx, hy, W.area_km * .9, 0, 7); ctx.fillStyle = c.night ? "rgba(255,207,13,.07)" : "rgba(255,207,13,.17)"; ctx.fill();
  ctx.strokeStyle = c.night ? "rgba(255,207,13,.55)" : "rgba(168,130,0,.6)"; ctx.lineWidth = 1.5 / k; ctx.setLineDash([6 / k, 5 / k]); ctx.stroke(); ctx.setLineDash([]);
  // storm
  const st = day.storm;
  if (st && now >= st.start && now < st.end) {
    const [x, y] = P(st.lon, st.lat), r = (st.kind === "rain" ? 70 : 130) * .9;
    const g = ctx.createRadialGradient(x, y, 0, x, y, r); const base = c.night ? "150,185,205" : "52,84,106";
    g.addColorStop(0, `rgba(${base},.42)`); g.addColorStop(.75, `rgba(${base},.26)`); g.addColorStop(1, `rgba(${base},0)`);
    ctx.fillStyle = g; ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.fill();
    ctx.save(); ctx.beginPath(); ctx.arc(x, y, r * .88, 0, 7); ctx.clip(); ctx.strokeStyle = `rgba(${base},.5)`; ctx.lineWidth = 1 / k; ctx.beginPath();
    if (st.kind === "cyclone") { for (let a = 0; a < 5; a++) for (let q = 0; q < 1; q += .04) { const an = a * 1.257 + q * 4.2 - now * .02, rr = r * (.08 + q * .8); q ? ctx.lineTo(x + Math.cos(an) * rr, y + Math.sin(an) * rr) : ctx.moveTo(x + Math.cos(an) * rr, y + Math.sin(an) * rr); } }
    else { const gap = 13; for (let i = -r; i < r; i += gap) for (let j = -r; j < r; j += gap) { const f = (j + now * 3 + i * 7) % (2 * r) - r; ctx.moveTo(x + i, y + f); ctx.lineTo(x + i - 1.6, y + f + 5); } }
    ctx.stroke(); ctx.restore();
  }
  // tracks
  const w = Math.max(.75, Math.min(2.1, k / 1.6));
  ctx.strokeStyle = rgb(c.track, .85); ctx.lineWidth = w / k; ctx.stroke(W.track[0]);
  ctx.lineWidth = (w * 2.6) / k; ctx.stroke(W.track[1]); ctx.lineWidth = (w * 3.8) / k; ctx.stroke(W.track[2]);
  ctx.strokeStyle = rgb(c.land); ctx.lineWidth = (w * .9) / k; ctx.stroke(W.track[1]); ctx.lineWidth = (w * 1.9) / k; ctx.stroke(W.track[2]);
  ctx.strokeStyle = rgb(c.track, .85); ctx.lineWidth = (w * .6) / k; ctx.stroke(W.track[2]);
  if (route) { ctx.beginPath(); route.forEach((s, i) => i ? ctx.lineTo(...S[s]) : ctx.moveTo(...S[s])); ctx.strokeStyle = css.getPropertyValue("--blue"); ctx.globalAlpha = .55; ctx.lineWidth = 7 / k; ctx.stroke(); ctx.globalAlpha = 1; }
  const dec = frame?.decision;
  if (dec) { const [a, b] = dec.link.map(i => S[i]); ctx.beginPath(); ctx.moveTo(...a); ctx.lineTo(...b); ctx.strokeStyle = css.getPropertyValue("--lamp"); ctx.lineWidth = Math.max(9 / k, 1); ctx.globalAlpha = .75; ctx.stroke(); ctx.globalAlpha = 1; }
  ctx.restore();

  // stations
  const seen = (x, y, m = 20) => x > -m && y > -m && x < vw + m && y < vh + m;
  if (k > 2.6) for (let i = 0; i < S.length; i++) {
    const x = sx(S[i][0]), y = sy(S[i][1]); if (!seen(x, y)) continue;
    ctx.beginPath(); ctx.arc(x, y, W.stations[i][5] ? 4 : k > 6 ? 3 : 1.9, 0, 7); ctx.fillStyle = rgb(c.land); ctx.fill(); ctx.strokeStyle = rgb(c.text, .8); ctx.lineWidth = 1.2; ctx.stroke();
  }
  // trains
  const options = new Set(dec ? dec.options.map(o => o.k) : []), marks = [];
  for (const t of trains.values()) {
    if (!show[band(t.late)] && t.k !== selected && !options.has(t.k)) { t.x = null; continue; }
    const [mx, my] = where(t), x = sx(mx), y = sy(my); t.x = x; t.y = y;
    if (seen(x, y)) marks.push(t);
  }
  marks.sort((a, b) => a.late - b.late);
  const size = Math.max(3.1, Math.min(6.4, 2.2 + k * .62));
  if (c.night) for (const t of marks) { const g = ctx.createRadialGradient(t.x, t.y, 0, t.x, t.y, size * 3.2); g.addColorStop(0, col[band(t.late)] + "66"); g.addColorStop(1, col[band(t.late)] + "00"); ctx.fillStyle = g; ctx.fillRect(t.x - size * 3.2, t.y - size * 3.2, size * 6.4, size * 6.4); }
  for (const t of marks) {
    const b = band(t.late), r = size * (b === 2 ? 1.22 : 1) * (t.cls === 1 ? 1.25 : 1);
    ctx.beginPath();
    if (t.b >= 0) { const an = Math.atan2(S[t.b][1] - S[t.a][1], S[t.b][0] - S[t.a][0]); ctx.save(); ctx.translate(t.x, t.y); ctx.rotate(an); ctx.moveTo(r * 1.75, 0); ctx.lineTo(r * .35, r); ctx.lineTo(-r * 1.1, r); ctx.lineTo(-r * 1.1, -r); ctx.lineTo(r * .35, -r); ctx.closePath(); ctx.restore(); }
    else ctx.arc(t.x, t.y, r, 0, 7);
    ctx.fillStyle = col[b]; ctx.fill(); ctx.strokeStyle = rgb(c.halo); ctx.lineWidth = 1.1; ctx.stroke();
    if (t.k === selected || options.has(t.k)) { ctx.beginPath(); ctx.arc(t.x, t.y, r + 6, 0, 7); ctx.strokeStyle = css.getPropertyValue(options.has(t.k) ? "--lamp" : "--ink"); ctx.lineWidth = 2.5; ctx.stroke(); }
  }
  // names: most important first, skip any that would overlap
  const boxes = [], put = (x, y, text, font, force) => {
    ctx.font = font; const w = ctx.measureText(text).width, b = [x + 9, y - 9, x + 11 + w, y + 9];
    if (!force && boxes.some(o => b[0] < o[2] && b[2] > o[0] && b[1] < o[3] && b[3] > o[1])) return;
    if (!seen(x, y, 0)) return; boxes.push(b);
    ctx.lineWidth = 3.5; ctx.strokeStyle = rgb(c.halo, .92); ctx.strokeText(text, x + 10, y + 5); ctx.fillStyle = rgb(c.text); ctx.fillText(text, x + 10, y + 5);
  };
  ctx.lineJoin = "round";
  for (const t of marks) if (options.has(t.k) || t.k === selected) put(t.x + 3, t.y - 12, t.id, `700 15px Anek`, true);
  const name = i => W.stations[i][1];
  for (const i of W.cities) put(sx(S[i][0]), sy(S[i][1]), name(i), `600 ${k > 2.6 ? 16 : 15}px Anek`);
  if (k > 4.2) for (let i = 0; i < S.length; i++) if (!W.cityset.has(i)) put(sx(S[i][0]), sy(S[i][1]), name(i), `450 14px Anek`);
  if (k < 2.6 && vw > 820) { ctx.font = "500 15px Anek"; ctx.fillStyle = rgb(c.text, .5); ctx.textAlign = "center"; for (const [n, lo, la] of W.region.labels) { const [x, y] = P(lo, la); ctx.fillText(n, sx(x), sy(y)); } ctx.textAlign = "left"; }
}

/* ---------- keeping time ---------- */
let last = performance.now();
function loop(t) {
  const dt = Math.min(.1, (t - last) / 1000); last = t;
  if (anim) { const f = Math.min(1, (t - anim.t) / 650), e = 1 - (1 - f) ** 3; for (const q of ["x", "y", "k"]) view[q] = anim.from[q] + (anim.to[q] - anim.from[q]) * e; if (f === 1) anim = null; }
  if (playing && frame && !frame.decision) { now = Math.min(server, now + dt * speed); if (server - now < speed * .9 && !frame.over) pull(); }
  else if (frame?.decision) now = Math.min(server, now + dt * Math.max(speed, 4));
  $("#time").textContent = clock(now); draw(); if (t - strip.at > 400) strip(t); requestAnimationFrame(loop);
}
async function pull() {
  if (busy) return; busy = true; const e = epoch;
  try { const f = await api("advance", { to: Math.floor(server + Math.max(1, speed)) }); if (e === epoch) take(f); }
  catch (err) { setPlaying(false); toast("The control room stopped answering. Is the server still running?"); }
  busy = false;
}
function take(f, jump) {
  const old = frame?.decision; frame = f; server = f.t; if (jump) now = f.t;
  const keep = new Map();
  for (const [k, a, b, enter, leave, late] of f.trains) { const r = day.roster[k]; keep.set(k, { k, a, b, enter, leave, late, id: r[0], name: r[1], kind: r[2], cls: r[3] }); }
  trains = keep; f.late.forEach((n, i) => $("#n" + i).textContent = n);
  $("#count").innerHTML = `<b>${f.trains.length}</b> running<br><b>${f.done.toLocaleString("en-IN")}</b> of ${day.total.toLocaleString("en-IN")} finished`;
  $("[data-tab=control]").classList.toggle("alert", !!f.decision && tab !== "control");
  $("#play").classList.toggle("waiting", !!f.decision); $("#play").setAttribute("aria-label", f.decision ? "The clock waits for your decision" : playing ? "Pause" : "Play"); $("#play").title = f.decision ? "The clock waits for your decision" : "";
  if (f.over && playing) { setPlaying(false); toast("The day is finished"); }
  if (tab === "control" && (f.decision !== null || old || jump)) panel();
  if (f.decision && !old && innerWidth > 820) { const [a, b] = f.decision.link.map(i => S[i]), x = sx((a[0] + b[0]) / 2), y = sy((a[1] + b[1]) / 2), p = room(); if (x < p.l || y < p.t || x > vw - p.r || y > vh - p.b) lookArea(); }
}
function setPlaying(v) { playing = v; $("#play").classList.toggle("paused", !v); $("#play").setAttribute("aria-label", v ? "Pause" : "Play"); }

function strip(t = 0) {                                 // trains on the line through the day
  strip.at = t; const el = $("#load"), w = el.clientWidth, h = el.clientHeight, c = el.getContext("2d"), css = getComputedStyle(document.body);
  if (el.width !== Math.round(w * dpr)) { el.width = Math.round(w * dpr); el.height = Math.round(h * dpr); }
  c.setTransform(dpr, 0, 0, dpr, 0, 0); c.clearRect(0, 0, w, h); if (!day) return;
  const top = Math.max(...day.load), bw = w / 96, base = h - 14;
  if (day.storm) { c.fillStyle = css.getPropertyValue("--wash"); c.fillRect(day.storm.start / 1440 * w, 0, (day.storm.end - day.storm.start) / 1440 * w, base); }
  day.load.forEach((n, i) => { c.fillStyle = css.getPropertyValue(i * 15 <= now ? "--blue" : "--line"); const y = n / top * (base - (day.storm ? 15 : 4)); c.fillRect(i * bw + .5, base - y, bw - 1, y); });
  c.fillStyle = css.getPropertyValue("--soft"); c.font = "12.5px Anek";
  for (let q = 0; q <= 24; q += w < 260 ? 12 : 6) { c.textAlign = q === 0 ? "left" : q === 24 ? "right" : "center"; c.fillText(String(q).padStart(2, "0") + ":00", q / 24 * w, h - 1); }
  if (day.storm) { c.textAlign = "center"; c.fillStyle = css.getPropertyValue("--ink"); c.fillText(day.storm.kind === "rain" ? "Heavy rain" : "Cyclone", (day.storm.start + day.storm.end) / 2880 * w, 12); }
  if (now < 1440) { c.fillStyle = css.getPropertyValue("--ink"); c.fillRect(now / 1440 * w - 1, 0, 2, base); }
}
async function jump(to) {
  setPlaying(false); epoch++; let f = frame;
  try { while (f.t < to && !f.over && !f.decision) f = await api("advance", { to }); take(f, true); } catch (e) { toast(e.message); }
}

const sheet = after => { $("#grab").onclick = e => { const small = document.body.classList.toggle("bigmap"); e.currentTarget.setAttribute("aria-expanded", !small); $("#grab span").textContent = small ? "More details" : "More map"; after(); }; };
const seen = (k, v) => { try { return v === undefined ? localStorage.getItem(k) : localStorage.setItem(k, v); } catch { return null; } };

/* ---------- the side panel ---------- */
const body = $("#body");
function open(name) { tab = name; $$("[role=tab]").forEach(b => b.setAttribute("aria-selected", b.dataset.tab === name)); if (name === "control") $("[data-tab=control]").classList.remove("alert"); panel(); body.scrollTop = 0; }
function panel() { ({ control, find, chart, whatif, results })[tab](); }
const boardHTML = (i, small = true) => { const s = W.stations[i]; return `<span class="nameboard ${small ? "small" : ""}">${s[2] ? `<span class="ta">${s[2]}</span>` : ""}<span class="en">${esc(s[1])}</span></span>`; };

const WELCOME = `<section id="welcome"><h2>You are the controller</h2><ol><li>Trains run through one simulated day. Colour shows how late they are.</li><li>When two trains want the same track in your yellow circle, the clock stops.</li><li>Accept the advice, or choose another train and see what happens.</li></ol><div class="row"><button class="primary" id="gotit">Got it</button><a href="/story">Watch the 2-minute demo</a></div></section>`;
function control() {
  if (selected !== null) return trainCard();
  const d = frame?.decision, t = frame?.tally || {};
  if (!d) {
    const near = [...trains.values()].filter(q => day.areaset.has(q.a)).sort((a, b) => b.late - a.late);
    body.innerHTML = `${seen("welcome") ? "" : WELCOME}<h1>${frame?.over ? "The day is finished" : "All clear in your area"}</h1>
      <p class="lead">${playing ? "The clock stops when a choice needs you." : "Press play to run the day."}</p>
      <label for="ask">Ask me about</label><select id="ask"><option value="important">Choices that matter</option><option value="every">Every choice in my area</option><option value="never">Nothing, let the agent decide</option></select>
      <h2>${near.length} trains in your area</h2><div class="list">${near.slice(0, 40).map(row).join("")}</div>
      <p class="soft sm" style="margin-top:14px">You accepted ${t.accepted || 0} and changed ${t.changed || 0} recommendations. The agent made ${(t.agent || 0).toLocaleString("en-IN")} routine choices across ${W.region.place}.</p>`;
    if ($("#gotit")) $("#gotit").onclick = () => { seen("welcome", "1"); $("#welcome").remove(); setPlaying(true); panel(); };
    $("#ask").value = day.ask; $("#ask").onchange = async e => { try { const r = await api("settings", { ask: e.target.value }); day.ask = r.ask; take(r); } catch (x) { toast(x.message); } };
    return;
  }
  const best = d.options[d.choice], f = d.facts, others = d.options.map((o, i) => [o, i]).filter(([, i]) => i !== d.choice), most = Math.max(...d.options.map(o => o.extra), 1);
  const [reason, rule] = d.text.split(" Rule to remember: "), LATE = `<abbr title="Minutes late, multiplied by the importance of the train: 5 for premium trains, 1 for freight">weighted late minutes</abbr>`;
  const cost = o => `<span class="cost">${o.extra ? "+" + o.extra : "Least delay"}</span><i class="meter"><i style="width:${Math.max(2, 100 * o.extra / most)}%"></i></i>`;
  const facts = o => `<small>${esc(o.name)}</small><small>${esc(o.kind)}, <span class="lateness ${["", "mid", "bad"][band(o.late_now)]}">${lateText(o.late_now)}</span></small>`;
  body.innerHTML = `<p class="ask">Your decision at ${clock(server)}</p><h1>${best.goes_now ? `Send ${esc(best.train)} first` : `Wait for ${esc(best.train)}`}</h1>
    <p class="where">${esc(f.track.replace(/ Jn/g, ""))}, ${f.single_line ? "single line" : "double line"}</p>
    <button class="option best" id="accept"><b>${best.goes_now ? "Send" : "Wait for"} ${esc(best.train)}</b>${cost(best)}${facts(best)}<em>Accept the advice</em></button>
    <h2>Or choose yourself</h2>${others.map(([o, i]) => `<button class="option" data-i="${i}"><b>${o.goes_now ? "Send" : "Wait for"} ${esc(o.train)}</b>${cost(o)}${facts(o)}</button>`).join("")}
    <p class="soft sm unit">Numbers are extra ${LATE} nearby, in simulation.</p>
    <details class="whybox"><summary>Why this advice?</summary><p id="reason">${esc(reason)}</p>
      <p class="soft sm">${d.override ? `The agent disagrees with the normal priority rule. Expected gain: ${d.gain}.` : d.agrees ? "The agent and the normal priority rule agree." : `The agent suggested ${esc(d.proposal)}, but the gain in simulation was too small, so the normal rule stands.`}</p>
      ${W.region.web ? "" : `<button class="plain sm" id="why">Ask the LLM to explain</button>`}</details>
    <details><summary>Railway rules that apply</summary>${rule && !d.rules.length ? `<p>${esc(rule)}</p>` : ""}${d.rules.map(r => `<div class="rule"><b>${esc(r.id)}: ${esc(r.title)}.</b> ${esc(r.text)} ${r.url ? `<a href="${esc(r.url)}" target="_blank" rel="noopener">Source</a>` : ""}</div>`).join("")}</details>`;
  if (seen("why-open")) $(".whybox").open = true; $(".whybox").ontoggle = e => seen("why-open", e.target.open ? "1" : "");
  const go = async i => { $$("button", body).forEach(b => b.disabled = true); try { epoch++; const r = await api("decide", { choice: i }); now = server; take(r); setPlaying(true); panel(); } catch (e) { toast(e.message); panel(); } };
  $("#accept").onclick = () => go(d.choice); $$(".option[data-i]").forEach(b => b.onclick = () => go(+b.dataset.i));
  if (!W.region.web) $("#why").onclick = async e => { e.target.disabled = true; e.target.textContent = "Writing"; try { const r = await api("explain", {}); $("#reason").textContent = r.text; toast(r.text_source === "template" ? (r.problems.length ? "LLM text not used: " + r.problems[0] : "No LLM is set up. See the README.") : "Written by the LLM and fact-checked"); } catch (x) { toast(x.message); } if (e.target.isConnected) { e.target.textContent = "Ask the LLM to explain"; e.target.disabled = false; } };
}
const row = t => `<button data-k="${t.k}"><b>${esc(t.id)}</b><span>${esc(t.name)}</span>${lateTag(t.late)}<small>${esc(t.kind)}, near ${esc(W.stations[t.a][1])}, to ${esc(day.roster[t.k][6])}</small></button>`;

async function trainCard() {
  const k = selected; let r; try { r = await api("live/" + k); } catch (e) { selected = null; route = null; return toast(e.message); }
  if (selected !== k || tab !== "control") return; live = r; route = r.stops.map(s => s[0]);
  const top = body.scrollTop, same = body.dataset.k === String(k); body.dataset.k = k;
  const next = r.stops.findIndex(s => !s[4]);
  body.innerHTML = `<button class="plain sm" id="back">Back to my area</button>
    <h1 style="margin-top:14px">${esc(r.id)}</h1><p class="lead">${esc(r.name)}</p>
    <p class="soft">${esc(r.kind)}, ${esc(r.scope)}<br>${esc(r.from)} to ${esc(r.to)}</p>
    <p style="margin-top:8px">${r.status === "finished" ? `Finished its trip in ${esc(W.region.place)}.` : r.status === "not started" ? `Not in ${esc(W.region.place)} yet.` : r.status === "running" ? "Running now." : `Standing at ${esc(W.stations[r.stops[r.pos][0]][1])}.`} ${r.status === "finished" ? "" : lateTag(r.late)}</p>
    ${r.days ? `<p class="soft sm">Runs ${r.days.length === 7 ? "every day" : "on " + r.days.map(d => DAYS[d].slice(0, 3)).join(", ")}${r.also.length ? `. Joined with ${esc(r.also.join(", "))}` : ""}</p>` : ""}
    <button class="plain sm" id="allstops" style="margin-top:14px">${trainCard.all ? "Show only its stops" : "Show stations it passes too"}</button>
    <ol class="stops">${r.stops.map((s, i) => `<li class="${s[4] ? "gone" : ""} ${s[3] ? "" : "pass"} ${i === (r.status === "at a station" ? r.pos : -1) ? "now" : ""}"><span>${clock(s[2])}</span><i></i><span>${esc(W.stations[s[0]][1])}</span><span class="soft sm">${!s[3] ? "" : s[4] ? (s[5] != null && i ? "came " + clock(s[5]) : "left") : s[5] - s[1] > 0 ? "expect " + clock(s[5]) : ""}</span></li>`).filter((_, i) => trainCard.all || r.stops[i][3] || (i === r.pos && r.status !== "finished" && r.status !== "not started")).join("")}</ol>`;
  $("#allstops").onclick = () => { trainCard.all = !trainCard.all; trainCard(); };
  $("#back").onclick = () => { selected = null; route = null; panel(); };
  if (same) body.scrollTop = top; else if (next > 8 && trainCard.all) $$(".stops li")[next - 3]?.scrollIntoView({ block: "center" });
}
async function pickTrain(k) { selected = k; if (tab !== "control") { tab = "control"; $$("[role=tab]").forEach(b => b.setAttribute("aria-selected", b.dataset.tab === "control")); } await trainCard(); if (route) { const xs = route.map(s => S[s][0]), ys = route.map(s => S[s][1]); look(Math.min(...xs) - 12, Math.min(...ys) - 12, Math.max(...xs) + 12, Math.max(...ys) + 12); } }

const F = { q: "", kind: "", scope: "", off: false };
async function find() {
  if (!register) { body.innerHTML = "<p>Loading the list of trains</p>"; try { register = await api("register"); } catch (e) { return toast(e.message); } if (tab !== "find") return; }
  const used = register.filter(r => r[6] !== "not used"), kinds = [...new Set(used.map(r => r[2]))].map(k => [k, used.filter(r => r[2] === k).length]).sort((a, b) => b[1] - a[1]);
  const scopes = [["within " + W.region.place, "Within"], ["from " + W.region.place, "Leaving"], ["to " + W.region.place, "Arriving"], ["passes through", "Passing through"]];
  body.innerHTML = `<h1>${used.length.toLocaleString("en-IN")} trains</h1><p class="lead">${W.region.sample ? "All invented for this demo, on lines between real towns." : `Every listed train that runs in, to, from or through ${esc(W.region.place)}, in one week.`}</p>
    <label for="q">Train number, name or station</label><input type="search" id="q" value="${esc(F.q)}" placeholder="12637, Pandian, Madurai" autocomplete="off">
    <div class="chips" id="scopes">${scopes.map(([v, n]) => `<button data-v="${v}" aria-pressed="${F.scope === v}">${n} ${used.filter(r => r[8] === v).length.toLocaleString("en-IN")}</button>`).join("")}</div>
    <div class="chips" id="kinds">${kinds.map(([v, n]) => `<button data-v="${esc(v)}" aria-pressed="${F.kind === v}">${esc(v)} ${n.toLocaleString("en-IN")}</button>`).join("")}</div><div id="hits"></div>`;
  $("#q").oninput = e => { F.q = e.target.value; hits(); };
  for (const g of ["scope", "kind"]) $$(`#${g}s button`).forEach(b => b.onclick = () => { F[g] = F[g] === b.dataset.v ? "" : b.dataset.v; $$(`#${g}s button`).forEach(x => x.setAttribute("aria-pressed", x.dataset.v === F[g])); hits(); });
  hits(); $("#q").focus({ preventScroll: true });
}
function hits() {
  const words = F.q.toLowerCase().split(/\s+/).filter(Boolean), out = register.filter(r => (F.off ? r[6] === "not used" : r[6] !== "not used") && (!F.kind || r[2] === F.kind) && (!F.scope || r[8] === F.scope) && words.every(w => `${r[0]} ${r[1]} ${r[2]} ${r[3]} ${r[4]} ${r[10]}`.toLowerCase().includes(w)));
  const today = new Map(); day.roster.forEach((r, k) => { if (r[7]) today.set(r[0], k); });
  $("#hits").innerHTML = `<h2>${out.length.toLocaleString("en-IN")} ${out.length === 1 ? "match" : "matches"}</h2>${out.length ? "" : "<p>Try a train number, or part of a station name.</p>"}<div class="list">${out.slice(0, 80).map(r => { const mate = r[7].match(/with (\S+)/)?.[1], k = today.get(r[0]) ?? today.get(mate); return `<button ${k !== undefined ? `data-k="${k}"` : 'class="off"'}><b>${esc(r[0])}</b><span>${esc(r[1])}</span><span class="sm soft">${r[6] === "not used" ? "" : k !== undefined ? "Today" : "Not today"}</span><small>${esc(r[3])} to ${esc(r[4])}. ${r[5].split(" ").length === 7 ? "Every day" : esc(r[5].split(" ").join(", "))}${r[7] ? ". " + esc(r[7][0].toUpperCase() + r[7].slice(1)) : ""}</small></button>`; }).join("")}</div>
    ${out.length > 80 ? `<p class="soft sm" style="margin-top:10px">Showing the first 80. Type more to narrow it down.</p>` : ""}<button class="plain sm" id="off" style="margin-top:16px">${F.off ? "Show running trains" : `Show ${register.filter(r => r[6] === "not used").length} trains left out`}</button>`;
  $("#off").onclick = () => { F.off = !F.off; hits(); };
}

const C = { a: null, b: null };
async function chart() {
  const js = W.stations.map((s, i) => i).filter(i => W.stations[i][5] || W.cityset.has(i)).sort((a, b) => W.stations[a][1].localeCompare(W.stations[b][1]));
  if (!C.a) { C.a = day.area; const [x, y] = S[code(C.a)]; C.b = W.stations[js.filter(i => i !== code(C.a)).sort((p, q) => Math.abs(Math.hypot(S[p][0] - x, S[p][1] - y) - 60) - Math.abs(Math.hypot(S[q][0] - x, S[q][1] - y) - 60))[0]][0]; }
  const sel = v => js.map(i => `<option value="${W.stations[i][0]}" ${W.stations[i][0] === v ? "selected" : ""}>${esc(W.stations[i][1])}</option>`).join("");
  body.innerHTML = `<h1>Control chart</h1><p class="lead">Time runs across, stations run down. Each line is a train.</p>
    <div class="row" style="flex-wrap:nowrap"><select id="ca" aria-label="From">${sel(C.a)}</select><select id="cb" aria-label="To">${sel(C.b)}</select></div><canvas id="chart"></canvas>
    <p class="soft sm" style="margin-top:8px">Solid lines have happened. Faint lines are expected. On a single line (thin rule at the left), trains can cross only at a station.</p>`;
  $("#ca").onchange = e => { C.a = e.target.value; chart(); }; $("#cb").onchange = e => { C.b = e.target.value; chart(); };
  let d; try { d = await api(`chart?a=${C.a}&b=${C.b}`); } catch (e) { const p = document.createElement("p"); p.textContent = e.message + "."; $("#chart")?.replaceWith(p); return; }
  const el = $("#chart"); if (!el) return; const w = el.clientWidth, n = d.stations.length, h = Math.max(430, n * 15 + 40); el.style.height = h + "px"; el.width = w * dpr; el.height = h * dpr;
  const c = el.getContext("2d"), css = getComputedStyle(document.body), v = q => css.getPropertyValue(q).trim(), L = 104, T = 8, B = 22, X = m => L + (m - d.t + 120) / 240 * (w - L - 4), Y = i => { const lo = Math.floor(i), f = i - lo; const y = d.km[lo] + ((d.km[lo + 1] ?? d.km[lo]) - d.km[lo]) * f; return T + y / d.km[n - 1] * (h - T - B); };
  c.scale(dpr, dpr); c.font = "12.5px Anek"; let ly = -99;
  for (let i = 0; i < n; i++) { c.fillStyle = v("--line"); c.fillRect(L, Y(i), w - L, 1); if (Y(i) - ly > 12) { c.fillStyle = v("--soft"); c.textAlign = "right"; c.fillText(W.stations[d.stations[i]][1].slice(0, 16), L - 9, Y(i) + 4); ly = Y(i); } if (i < n - 1) { c.fillStyle = v("--soft"); c.fillRect(L - 4, Y(i), d.single[i] ? 1 : 3.5, Y(i + 1) - Y(i)); } }
  c.textAlign = "center"; for (let m = Math.ceil((d.t - 120) / 30) * 30; m <= d.t + 120; m += 30) { c.fillStyle = v("--line"); c.fillRect(X(m), T, 1, h - T - B); if (m % 60 === 0) { c.fillStyle = v("--soft"); c.fillText(clock(m), Math.min(w - 16, X(m)), h - 6); } }
  c.save(); c.beginPath(); c.rect(L, 0, w - L, h - B); c.clip();
  for (const [id, cls, segs] of d.lines) for (const [t0, s0, t1, s1, future] of segs) { c.beginPath(); c.moveTo(X(t0), Y(s0)); c.lineTo(X(t1), Y(s1)); c.globalAlpha = future ? .42 : 1; c.lineWidth = cls <= 2 ? 2.6 : cls === 5 ? 1.2 : 1.7; c.strokeStyle = s1 > s0 ? v("--blue") : v("--mid"); c.stroke(); }
  c.globalAlpha = 1; c.fillStyle = v("--ink"); c.fillRect(X(d.t) - .75, T, 1.5, h - T - B); c.restore();
}

function whatif() {
  const near = [...trains.values()].filter(t => t.b < 0 && day.areaset.has(t.a)).sort((a, b) => a.id.localeCompare(b.id));
  body.innerHTML = `<h1>What if</h1><p class="lead">Try a change in a copy of the railway. The live day does not change.</p>
    <label for="wx">Weather over your area for the next 3 hours</label><select id="wx"><option value="none">No change</option><option value="rain">Heavy rain, 60 km/h limit</option><option value="cyclone">Cyclone, 30 km/h limit</option><option value="clear">Clear</option></select>
    <label for="hold">Hold a train at its station</label><select id="hold"><option value="">Nobody</option>${near.map(t => `<option value="${t.k}">${esc(t.id)} at ${esc(W.stations[t.a][1])}</option>`).join("")}</select>
    <label for="mins">Hold for <span id="mv">20</span> minutes</label><input type="range" id="mins" min="5" max="60" step="5" value="20">
    <div class="row"><button class="primary" id="try">Run 3 hours ahead</button></div><div id="wr"></div>`;
  $("#mins").oninput = e => $("#mv").textContent = e.target.value;
  $("#try").onclick = async e => {
    e.target.disabled = true; try {
      const r = await api("whatif", { weather: $("#wx").value, hold: $("#hold").value === "" ? null : +$("#hold").value, minutes: +$("#mins").value }), diff = r.after - r.before, top = Math.max(r.before, r.after, 1);
      $("#wr").innerHTML = `<h2>${diff === 0 ? "No difference" : diff > 0 ? `${diff.toLocaleString("en-IN")} more weighted late minutes` : `${(-diff).toLocaleString("en-IN")} fewer weighted late minutes`}</h2>
        <p>${r.later} of ${r.trains} nearby trains would run at least 5 minutes later.</p><table><tr><td>As it is</td><td style="width:50%"><div class="bar"><i style="width:${r.before / top * 100}%"></i></div></td><td class="n">${r.before.toLocaleString("en-IN")}</td></tr><tr><td>With the change</td><td><div class="bar me"><i style="width:${r.after / top * 100}%"></i></div></td><td class="n">${r.after.toLocaleString("en-IN")}</td></tr></table>
        ${r.worst.length ? `<h2>Most affected trains</h2><table>${r.worst.map(q => `<tr><td><b>${esc(q[0])}</b></td><td>${esc(q[1])}</td><td class="n">${q[2] > 0 ? "+" : ""}${q[2]} min</td></tr>`).join("")}</table>` : ""}`;
    } catch (x) { toast(x.message); } e.target.disabled = false;
  };
}

async function results() {
  let r; try { r = await api("results"); } catch (e) { return toast(e.message); } if (tab !== "results") return;
  const all = (r.summary || []).filter(x => x.weather === "all"), c = r.coverage, base = "Patient priority", score = x => 100 + +x.vs_patient_pct, top = Math.max(...all.map(score), 1);
  const label = { FCFS: "First come, first served", Priority: "Fixed priority", [base]: "Priority that can wait", "Look-ahead": "Look-ahead simulation", RL: "Learning agent", "Index rule": "Best tuned simple rule", "Points card": "Points card, 3 lines", "Protect on-time trains": "French rule: protect on-time trains", "Co-pilot": "Co-pilot (agent + check)", "Tamil Nadu agent": "Agent trained only on Tamil Nadu" };
  const cells = (r.summary || []).filter(x => x.weather !== "all" && x.method === "RL"), wx = { clear: "Clear", rain: "Heavy rain", cyclone: "Cyclone, never trained on" };
  body.innerHTML = `<h1>Which method wins?</h1><p class="lead">${W.region.sample ? "Measured in the full project on five southern states with the public timetable, not on this demo railway." : `All of ${esc(W.region.place)}, unseen days.`} 100 is the old rule (importance, may wait a little), and lower is better.</p>${all.length ? `<p class="note">These days had light delays, our first guess. With delays like those of real trains the agent gains only 3.5% over the old rule, and the points card and the tuned rule do worse than it.</p>` : ""}
    ${all.length ? `<table><tr><th>Method</th><th></th><th class="n">Delay</th></tr>${all.map(x => `<tr><td>${label[x.method] || x.method}${+x.days < +all[0].days ? `<br><span class="soft sm">${x.days} of ${all[0].days} days tested</span>` : ""}</td><td style="width:32%"><div class="bar ${x.method === "RL" ? "me" : ""}"><i style="width:${score(x) / top * 100}%"></i></div></td><td class="n">${score(x).toFixed(1)}</td></tr>`).join("")}</table>
    <h2>Learning agent compared with the old rule</h2><table><tr><th>Weather and freight</th><th class="n">Change</th><th class="n">95% range</th></tr>${cells.map(x => `<tr><td>${wx[x.weather]}, ${x.traffic}</td><td class="n">${x.vs_patient_pct}%</td><td class="n soft">${x.ci_low_pct} to ${x.ci_high_pct}</td></tr>`).join("")}</table>
    <p class="soft sm" style="margin-top:10px">Safety violations in all runs: ${all.reduce((s, x) => s + +x.violations, 0)}.</p>` : "<p>Run scripts/evaluate_network.py to fill this in.</p>"}
    ${c ? `<h2>Is the railway realistic?</h2><p>With no simulated bad luck, ${c.on_time_pct}% of trains arrive within 15 minutes of the real timetable, with every train on the line together.</p>` : ""}
    <h2>What is real here</h2><p>${W.region.sample ? "In this demo the towns are real. The trains, times, running days and small stops are invented. " : "Trains, stations, times and running days come from public 2026 copies of the railway timetable. "} Freight trains, delays and weather are simulated. The number of loop lines at each station is assumed.</p><p class="soft sm">This is a study tool. It is not connected to Indian Railways and must not be used to run trains.</p>`;
}

/* ---------- pop-ups ---------- */
const dlg = $("#dialog");
dlg.onclick = e => { if (e.target === dlg) dlg.close(); };
async function stationBoard(i) {
  let r; try { r = await api("station/" + W.stations[i][0]); } catch (e) { return toast(e.message); }
  dlg.innerHTML = `${boardHTML(i, false)}<p class="soft" style="margin-top:14px">Next 3 hours</p>
    <div class="pick">${r.rows.length ? `<table>${r.rows.map(q => `<tr data-k="${q[0]}" style="cursor:pointer"><td><b>${clock(q[4])}</b></td><td><b>${esc(q[1])}</b> ${q[8] ? "ends here, from " + esc(day.roster[q[0]][5]) : "to " + esc(q[6])}<br><span class="soft sm">${esc(q[3])}${q[7] ? "" : ", passes without stopping"}</span></td><td class="n">${lateTag(q[5])}</td></tr>`).join("")}</table>` : "<p>No trains in the next 3 hours.</p>"}</div>
    <div class="row"><button class="primary" id="take">Control this area</button><button class="plain" id="shut">Close</button></div>`;
  dlg.showModal(); $("#shut").onclick = () => dlg.close(); $("#take").onclick = () => { dlg.close(); setArea(W.stations[i][0]); };
  $$("tr[data-k]", dlg).forEach(q => q.onclick = () => { dlg.close(); pickTrain(+q.dataset.k); });
}
function areaDialog() {
  const all = W.stations.map((s, i) => [s, i]).filter(([s]) => s[6]).sort((a, b) => (b[0][5] || W.cityset.has(b[1])) - (a[0][5] || W.cityset.has(a[1])) || a[0][1].localeCompare(b[0][1]));
  dlg.innerHTML = `<h1>Choose your area</h1><p class="soft" style="margin-top:4px">You make the choices within ${W.area_km} km of this station.</p><input type="search" id="aq" aria-label="Search stations" placeholder="Madurai, மதுரை" autocomplete="off" style="margin-top:14px"><div class="pick" id="al"></div>`;
  const list = () => { const q = $("#aq").value.toLowerCase(); $("#al").innerHTML = all.filter(([s]) => `${s[0]} ${s[1]} ${s[2]}`.toLowerCase().includes(q)).slice(0, 60).map(([s]) => `<button data-c="${s[0]}"><b>${esc(s[1])}</b><span class="soft">${s[2]}</span></button>`).join("") || "<p>No station with that name.</p>"; };
  dlg.showModal(); list(); $("#aq").oninput = list; $("#al").onclick = e => { const b = e.target.closest("button"); if (b) { dlg.close(); setArea(b.dataset.c); } };
}
async function setArea(c) { try { epoch++; const r = await api("settings", { area: c }); C.a = null; begin(r, false); lookArea(); if (tab === "chart") chart(); } catch (e) { toast(e.message); } }
function newDay() {
  dlg.innerHTML = `<h1>Start a new day</h1><form id="nf"><label for="nd">Day of the week</label><select id="nd">${DAYS.map((d, i) => `<option value="${i}" ${i === day.weekday ? "selected" : ""}>${d}</option>`).join("")}</select>
    <label for="nw">Weather</label><select id="nw"><option value="clear">Clear</option><option value="rain">Heavy rain in one area</option><option value="cyclone">Cyclone near the coast</option></select>
    <label for="nt">Freight</label><select id="nt"><option value="normal">Normal, ${W.region.freight[0]} trains</option><option value="heavy">Heavy, ${W.region.freight[1]} trains</option></select>
    <label for="ns">Start at</label><select id="ns">${[0, 5, 7, 9, 12, 16, 18, 21].map(h => `<option value="${h * 60}" ${h === 7 ? "selected" : ""}>${clock(h * 60)}</option>`).join("")}</select>
    <label for="nn">Luck number (the same number repeats the same day)</label><input type="number" id="nn" min="0" max="999" value="${(day.day + 1) % 1000}"><div class="row"><button class="primary">Start the day</button><button type="button" class="plain" id="shut">Cancel</button></div></form>`;
  $("#nw").value = day.weather; $("#nt").value = day.traffic; dlg.showModal(); $("#shut").onclick = () => dlg.close();
  $("#nf").onsubmit = async e => { e.preventDefault(); const b = $(".primary", dlg); b.disabled = true; b.textContent = "Setting up the day"; setPlaying(false); epoch++;
    try { const r = await api("start", { area: day.area, day: Math.max(0, Math.min(999, +$("#nn").value || 0)), weekday: +$("#nd").value, weather: $("#nw").value, traffic: $("#nt").value, start: +$("#ns").value }); selected = null; route = null; begin(r, true); lookState(); setPlaying(true); } catch (x) { toast(x.message); } dlg.close(); };
}
function begin(r, fresh) {
  day = r; day.areaset = new Set(r.area_stations); const s = W.stations[code(r.area)];
  $("#board-ta").textContent = s[2]; $("#board-ta").hidden = !s[2]; $("#board-en").textContent = s[1]; $("#weekday").textContent = DAYS[r.weekday];
  $("#area-note").innerHTML = `You control ${r.area_stations.length} stations here.<br>The agent runs the rest.`;
  frame = null; take(r, fresh); panel(); strip();
}

/* ---------- hands on the map ---------- */
let press = null, touches = new Map();
function pickAt(x, y) {
  let best = null, d = 15; for (const t of trains.values()) if (t.x != null) { const q = Math.hypot(t.x - x, t.y - y); if (q < d) { d = q; best = { train: t }; } }
  if (best) return best; d = 13; if (view.k > 2.6 || true) for (let i = 0; i < S.length; i++) { if (view.k <= 2.6 && !W.cityset.has(i)) continue; const q = Math.hypot(sx(S[i][0]) - x, sy(S[i][1]) - y); if (q < d) { d = q; best = { station: i }; } } return best;
}
const zoomAt = (x, y, f) => { const k = Math.max(.4, Math.min(60, view.k * f)), wx = (x - vw / 2) / view.k + view.x, wy = (y - vh / 2) / view.k + view.y; view = { k, x: wx - (x - vw / 2) / k, y: wy - (y - vh / 2) / k }; anim = null; };
map.onpointerdown = e => { map.setPointerCapture(e.pointerId); touches.set(e.pointerId, [e.clientX, e.clientY]); press = { x: e.clientX, y: e.clientY, moved: false }; map.classList.add("drag"); };
map.onpointermove = e => {
  if (touches.has(e.pointerId)) {
    const [ox, oy] = touches.get(e.pointerId);
    if (touches.size === 2) { const [p, q] = [...touches.values()], a = Math.hypot(p[0] - q[0], p[1] - q[1]); touches.set(e.pointerId, [e.clientX, e.clientY]); const [r, s] = [...touches.values()]; zoomAt((r[0] + s[0]) / 2, (r[1] + s[1]) / 2, Math.hypot(r[0] - s[0], r[1] - s[1]) / Math.max(1, a)); press.moved = true; return; }
    if (press && Math.hypot(e.clientX - press.x, e.clientY - press.y) > 4) press.moved = true;
    if (press?.moved) { view.x -= (e.clientX - ox) / view.k; view.y -= (e.clientY - oy) / view.k; anim = null; } touches.set(e.pointerId, [e.clientX, e.clientY]); return;
  }
  const h = pickAt(e.clientX, e.clientY), tip = $("#tip"); map.classList.toggle("hit", !!h); tip.classList.toggle("on", !!h);
  if (h) { tip.innerHTML = h.train ? `<b>${esc(h.train.id)}</b> ${esc(h.train.name)}<br>${esc(h.train.kind)}, ${lateText(h.train.late)}` : `${esc(W.stations[h.station][1])}${W.stations[h.station][2] ? `<br><span>${W.stations[h.station][2]}</span>` : ""}`; tip.style.left = Math.max(150, Math.min(vw - 150, e.clientX)) + "px"; tip.style.top = Math.max(70, e.clientY) + "px"; }
};
map.onpointerup = map.onpointercancel = e => { touches.delete(e.pointerId); map.classList.remove("drag"); if (press && !press.moved && e.type === "pointerup") { const h = pickAt(e.clientX, e.clientY); $("#tip").classList.remove("on"); if (h?.train) pickTrain(h.train.k); else if (h) stationBoard(h.station); } if (!touches.size) press = null; };
map.onpointerleave = () => $("#tip").classList.remove("on");
map.addEventListener("wheel", e => { e.preventDefault(); zoomAt(e.clientX, e.clientY, Math.exp(-e.deltaY * (e.ctrlKey ? .01 : .0016))); }, { passive: false });
const middle = f => { const p = room(); zoomAt((p.l + vw - p.r) / 2, (p.t + vh - p.b) / 2, f); };
$("#z-in").onclick = () => middle(1.6); $("#z-out").onclick = () => middle(1 / 1.6); $("#z-state").onclick = () => lookState(); $("#z-area").onclick = lookArea;
$("#board").onclick = areaDialog; $("#newday").onclick = newDay;
$("#play").onclick = () => { if (frame?.decision) { selected = null; route = null; return open("control"); } setPlaying(!playing); if (tab === "control" && selected === null) panel(); };
$$("[data-speed]").forEach(b => b.onclick = () => { speed = +b.dataset.speed; $$("[data-speed]").forEach(x => x.setAttribute("aria-pressed", x === b)); });
$$("[data-late]").forEach(b => b.onclick = () => { const i = +b.dataset.late; show[i] = !show[i]; b.setAttribute("aria-pressed", show[i]); });
$$("[role=tab]").forEach(b => b.onclick = () => { if (b.dataset.tab === "control" && tab === "control") { selected = null; route = null; } open(b.dataset.tab); });
body.addEventListener("click", e => { const b = e.target.closest(".list button[data-k]"); if (b) pickTrain(+b.dataset.k); });
$("#load").onclick = e => { const r = e.target.getBoundingClientRect(), to = Math.round((e.clientX - r.left) / r.width * 1440); to > now ? jump(to) : toast("Time only runs forward. Use New day to start again."); };
addEventListener("keydown", e => { if (e.code === "Space" && !/INPUT|SELECT|BUTTON|SUMMARY/.test(e.target.tagName) && !dlg.open) { e.preventDefault(); $("#play").click(); } });
function resize() { dpr = Math.min(2, devicePixelRatio || 1); vw = innerWidth; vh = innerHeight; map.width = vw * dpr; map.height = vh * dpr; }
addEventListener("resize", () => { resize(); strip(); });
setInterval(() => { if (day && tab === "control" && !frame?.decision && !body.contains(document.activeElement)) { const y = body.scrollTop; panel(); if (selected === null) body.scrollTop = y; } }, 4000);

(async () => {
  try {
    resize(); [W] = await Promise.all([api("world"), document.fonts.load("600 15px Anek").catch(() => 0), document.fonts.load("600 15px Anek", "ம").catch(() => 0)]);
    W.index = new Map(W.stations.map((s, i) => [s[0], i])); W.cityset = new Set(W.cities); S = W.stations.map(s => P(s[3], s[4])); shapes(); document.title = `${W.region.title} control room`; sheet(() => lookState()); $("#z-state").textContent = W.region.key !== "tamilnadu" ? "All states" : "Whole state";
    const d = await api("day"); lookState.ready = true; day = d; begin(d, true); lookState(true); setPlaying(seen("welcome") && !matchMedia("(prefers-reduced-motion: reduce)").matches && !d.decision && !d.over); requestAnimationFrame(loop);
    const want = new URLSearchParams(location.search).get("train"), found = want ? day.roster.findIndex((r, k) => r[0] === want && trains.has(k)) : -1; if (found >= 0) pickTrain(found);
  } catch (e) { body.innerHTML = `<h1>The control room did not open</h1><p class="lead">${esc(e.message)}. Check the terminal window, then reload this page.</p>`; }
})();
