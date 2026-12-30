"use strict";
const WEB = parent !== window || document.body.classList.contains("is-sample"), SAMPLE = document.body.classList.contains("is-sample");
const $ = s => document.querySelector(s), $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const hm = m => { m = ((Math.round(m) % 1440) + 1440) % 1440; return String(m / 60 | 0).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0"); };
const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const many = (n, one, more) => `${n.toLocaleString("en-IN")} ${n === 1 ? one : more}`;
let source = new URLSearchParams(location.search).get("source") === "now" ? "now" : "day", D = null, state = "", seen = new Set(), running = false, showSeen = false, busy = false;

async function get(path, data) {
  const r = await fetch("/api/" + path, data ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) } : {});
  if (!r.ok) throw new Error(); return r.json();
}
async function pull() {
  if (busy) return; busy = true; const s = source;
  try {
    if (running && s === "day" && D && !D.waiting && !D.over) await get("advance", { to: D.minute + 4 });
    const d = await get("monitor/" + s); if (s === source) { D = d; if (d.over || d.waiting) running = false; draw(); }
  } catch { $("#head").textContent = "The server stopped answering"; $("#sub").textContent = "Check that the black window is still open, then reload this page."; running = false; }
  busy = false;
}

function draw() {
  $("#time").textContent = hm(D.minute); $("#date").textContent = `${DAYS[D.weekday]}, ${D.source === "day" ? "simulated" : "Indian time"}`;
  $$("#source button").forEach(b => b.setAttribute("aria-pressed", b.dataset.s === source));
  const run = $("#run"); run.hidden = source !== "day" || D.over; run.textContent = running ? "Pause the day" : "Run the day"; run.disabled = D.waiting;
  // headline
  const pct = n => Math.round(100 * n / Math.max(1, D.known)), unknown = D.total - D.known;
  if (!D.known) { $("#head").textContent = `${many(D.total, "train", "trains")} on the line`; $("#sub").innerHTML = `No real delays are known yet. ${D.has_key ? `<a href="/live">Ask for real delays on the live map</a>, and they appear here.` : WEB ? `Real delays need a private key, so this website cannot show them. Choose Simulated day to see the monitor at work.` : `Add your RailRadar key to the .env file, then ask for real delays on the <a href="/live">live map</a>.`}`; }
  else {
    $("#head").textContent = D.very ? `${many(D.very, "train is", "trains are")} 30 minutes late or more` : "No train is badly late";
    $("#sub").textContent = `${pct(D.good)}% of ${unknown ? `the ${D.known} trains with a real report` : `${D.total} trains on the line`} are under 5 minutes late.` + (D.ended ? ` Of ${D.ended.toLocaleString("en-IN")} passenger trains that finished today, ${Math.round(100 * D.ended_ok / D.ended)}% arrived within 15 minutes.` : "") + (D.source === "now" ? ` Reports are up to ${D.updated < 1 ? "date" : D.updated + " minutes old or newer"}.` : "");
  }
  const part = (n, c, t) => n ? `<div class="${c}" style="flex:${n}" title="${n} ${t}">${n / D.total > .025 ? n : ""}</div>` : "", say = (n, c, t) => n ? `<li><i class="${c}"></i><b>${n}</b> ${t}</li>` : "", parts = [[D.good, "s0", "under 5 min late"], [D.late, "s1", "5 to 29 min late"], [D.very, "s2", "30 min late or more"], [unknown, "s3", "delay not known"]];
  $("#share").innerHTML = parts.map(p => part(...p)).join(""); $("#key").innerHTML = parts.map(p => say(...p)).join("");
  alerts(); states(); chart();
  // spots
  const sp = D.spots.filter(s => !state || s.state === state).slice(0, 6);
  $("#spotlist").innerHTML = sp.map(s => `<div class="spot"><b>${esc(s.name)}</b><small>Worst: ${esc(s.worst[0])}, ${s.worst[1]} min late</small><span class="n">${s.late}<small>late nearby</small></span></div>`).join("") || `<p class="soft" style="padding:10px 0">No late trains ${D.known ? "here" : "known"}.</p>`;
  $("#kindlist").innerHTML = D.kinds.filter(k => k.trains > 1).slice(0, 8).map(k => bar(k)).join("");
  $("#foot").textContent = SAMPLE ? "Demo: invented trains on lines between real towns, simulated delays, weather and freight. Study tool, not connected to Indian Railways." : D.source === "day" ? "Simulated day: real trains and timetable, simulated delays, weather and freight. Study tool, not connected to Indian Railways." : "Real clock and timetable. Delays come from RailRadar, an independent service, and only for trains it reported. Study tool, not connected to Indian Railways.";
}
const about = g => many(g.trains, "train", "trains") + (g.known < g.trains ? `, ${g.known} reported` : "");
const bar = g => { const mid = g.known - g.good - g.very, un = g.trains - g.known; return `<div class="rowbar"><span><b>${esc(g.name)}</b><small>${about(g)}</small></span>${stack(g, mid, un)}<span class="pct">${g.known >= (source === "now" ? 5 : 1) ? Math.round(100 * g.good / g.known) + "%" : ""}</span></div>`; };
const stack = (g, mid, un) => `<span class="stack" role="img" aria-label="${g.good} under 5 minutes late, ${mid} 5 to 29, ${g.very} 30 or more, ${un} not known">${[[g.good, "s0"], [mid, "s1"], [g.very, "s2"], [un, "s3"]].map(([n, c]) => n ? `<i class="${c}" style="flex:${n}"></i>` : "").join("")}</span>`;

function states() {
  $("#statelist").innerHTML = D.states.map(g => bar(g).replace('<div class="rowbar">', `<button class="rowbar" data-n="${esc(g.name)}" aria-pressed="${state === g.name}">`).replace(/<\/div>$/, "</button>").replace(/<small>.*?<\/small>/, `<small>${about(g)}${g.mean !== null && g.known === g.trains ? `, avg ${g.mean} min` : ""}</small>`)).join("") + `<p class="soft sm" style="margin-top:8px">Percentages show the share under 5 minutes late. Choose a state to see only its alerts.</p>`;
  $$("#statelist button").forEach(b => b.onclick = () => { state = state === b.dataset.n ? "" : b.dataset.n; draw(); });
}

function alerts() {
  const mine = D.alerts.filter(a => !state || a.state === state), open = mine.filter(a => !seen.has(a.key)), done = mine.filter(a => seen.has(a.key)), list = showSeen ? done : open;
  const c = $("#clear"); c.hidden = !done.length && !state && !showSeen; c.textContent = showSeen ? "Back to open alerts" : state ? `Show all states` : `Seen (${done.length})`;
  c.onclick = () => { if (showSeen) showSeen = false; else if (state) state = ""; else showSeen = true; draw(); };
  const mark = a => a.type === "late" ? `${a.late}<small>min late</small>` : { choice: "Decide", storm: "Weather", cancelled: "Cancelled" }[a.type];
  const trend = t => t === null || t === undefined ? "" : t >= 3 ? `, <span class="grow">${t} min worse in 30 min</span>` : t <= -3 ? `, <span class="ease">${-t} min better in 30 min</span>` : ", steady";
  $("#alerts").innerHTML = list.slice(0, 14).map(a => `<article class="alert ${a.type}"><div class="big">${mark(a)}</div><div><a href="${esc(a.link)}"><b>${a.id ? esc(a.id) + " " : ""}</b>${a.id ? esc(a.title) : `<b>${esc(a.title)}</b>`}</a><p class="soft">${esc(a.text)}${a.type === "late" ? `, ${esc(a.state)}` : ""}${trend(a.trend)}</p></div>${a.type === "choice" ? `<button class="accept" data-choice="${a.choice}">Accept</button>` : `<button data-k="${esc(a.key)}">${showSeen ? "Reopen" : "Seen"}</button>`}</article>`).join("")
    + (list.length > 14 ? `<p class="none soft">${list.length - 14} more below these</p>` : "") || `<p class="none">${showSeen ? "Nothing marked as seen." : D.known ? `Nothing needs attention${state ? " in " + esc(state) : ""}.` : "Alerts appear when real delays are known."}</p>`;
  $$("#alerts .accept").forEach(b => b.onclick = async () => { b.disabled = true; try { await get("decide", { choice: +b.dataset.choice }); running = true; } catch { } pull(); });
  $$("#alerts [data-k]").forEach(b => b.onclick = () => { seen.has(b.dataset.k) ? seen.delete(b.dataset.k) : seen.add(b.dataset.k); draw(); });
}

function chart() {
  $("#trend").hidden = source !== "day"; const h = D.history; if (source !== "day" || h.length < 2) return;
  const W = 460, H = 190, L = 30, R = 96, T = 10, B = 24, top = Math.max(10, ...h.map(r => r[1])), step = top > 160 ? 100 : top > 60 ? 50 : 20, max = Math.ceil(top / step) * step, t0 = h[0][0], t1 = h.at(-1)[0];
  const x = m => L + (m - t0) / Math.max(1, t1 - t0) * (W - L - R), y = v => T + (1 - v / max) * (H - T - B), line = i => h.map((r, n) => (n ? "L" : "M") + x(r[0]).toFixed(1) + " " + y(r[i]).toFixed(1)).join("");
  let grid = ""; for (let v = 0; v <= max; v += step) grid += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${v}</text>`;
  for (let m = Math.ceil(t0 / 60) * 60; m <= t1; m += 60) grid += `<text x="${x(m)}" y="${H - 5}" text-anchor="middle">${hm(m)}</text>`;
  const last = h.at(-1), ya = y(last[1]), yb = Math.max(y(last[2]), ya + 34);
  $("#chart").innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Late trains: ${h[0][1]} at ${hm(t0)}, ${last[1]} at ${hm(t1)}. 30 minutes or more: ${h[0][2]}, then ${last[2]}.">${grid}<path d="${line(1)}" fill="none" stroke="#c98a00" stroke-width="2.5"/><path d="${line(2)}" fill="none" stroke="#c42b36" stroke-width="2.5"/>
    <circle cx="${x(t1)}" cy="${ya}" r="4.5" fill="#c98a00" stroke="var(--wash)" stroke-width="2"/><circle cx="${x(t1)}" cy="${y(last[2])}" r="4.5" fill="#c42b36" stroke="var(--wash)" stroke-width="2"/>
    <text class="name" x="${W - R + 11}" y="${ya + 1}">${last[1]} late</text><text x="${W - R + 11}" y="${ya + 16}">5 min or more</text><text class="name" x="${W - R + 11}" y="${yb + 1}">${last[2]} very late</text><text x="${W - R + 11}" y="${yb + 16}">30 min or more</text><line id="cross" y1="${T}" y2="${H - B}" stroke="var(--soft)" visibility="hidden"/></svg>`;
  const svg = $("#chart svg"), tip = $("#tip"); svg.onpointermove = e => { const b = svg.getBoundingClientRect(), m = t0 + ((e.clientX - b.left) / b.width * W - L) / (W - L - R) * (t1 - t0), r = h.reduce((a, q) => Math.abs(q[0] - m) < Math.abs(a[0] - m) ? q : a); $("#cross").setAttribute("x1", x(r[0])); $("#cross").setAttribute("x2", x(r[0])); $("#cross").setAttribute("visibility", "visible"); tip.innerHTML = `<b>${hm(r[0])}</b> ${r[3]} trains on the line<br>${r[1]} late, ${r[2]} of them very late`; tip.style.left = e.clientX + "px"; tip.style.top = e.clientY + "px"; tip.classList.add("on"); };
  svg.onpointerleave = () => { tip.classList.remove("on"); $("#cross")?.setAttribute("visibility", "hidden"); };
}

$$("#source button").forEach(b => b.onclick = () => { source = b.dataset.s; state = ""; showSeen = false; running = false; history.replaceState(null, "", "?source=" + source); busy = false; pull(); });
$("#run").onclick = () => { running = !running; if (D) draw(); pull(); };
pull(); setInterval(() => { if (source === "day" ? !document.hidden : Date.now() % 15000 < 1000) pull(); }, 1000);
