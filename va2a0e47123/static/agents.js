"use strict";
const $ = s => document.querySelector(s), $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const hm = m => { m = ((Math.round(m) % 1440) + 1440) % 1440; return String(m / 60 | 0).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0"); };
const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"], num = n => n.toLocaleString("en-IN");
const many = (n, one, more) => `${num(n)} ${n === 1 ? one : more}`;
const COLOR = ["#e0a100", "#7a5cc9", "#1f9e8f", "#d0608f"];                     // always shown together with the zone's name
let W, Z, D, zone = -1, all = false, busy = false, dead = 0;

async function api(path, data) {
  const r = await fetch("/api/" + path, data ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) } : {});
  const j = await r.json().catch(() => ({})); if (!r.ok) throw new Error(j.detail || "The server did not answer"); return j;
}
async function pull(path = "team", data) {
  if (busy && !data) return; busy = true;
  try { D = await api(path, data); dead = 0; draw(); } catch (e) { if (data || ++dead > 1) { $("#sub").textContent = e.message; if (!data) $("#head").textContent = "The team does not answer"; } }
  busy = false;
}
const st = i => W.stations[i][1], short = z => Z.zones[z].title.replace(" Railway", "");

function draw() {
  $("#time").textContent = hm(D.minute); $("#date").textContent = `${DAYS[D.weekday]}, Indian time`;
  $$("#source button").forEach(b => b.setAttribute("aria-pressed", String((b.dataset.p === "1") === D.practice)));
  const n = D.zones.reduce((s, z) => s + z.trains, 0), known = D.zones.reduce((s, z) => s + z.known, 0), c = D.count;
  $("#head").textContent = D.patrol < 100 && !D.plan.length ? "The agents are looking at the next hour" : `The master is watching ${num(n)} trains in four zones`;
  $("#sub").textContent = D.practice ? "Practice: the clock and the timetable are real, the delays are invented, so the agents always have work." :
    known ? `Real delays are known for ${many(known, "train", "trains")}. All others are shown on time. ${D.note}` : D.note || (D.has_key ? "No real delays are known yet. Let the master ask for some." : window.keyForm ? "Every train is shown on time until you add a key." : "No RailRadar key is set, so every train is shown on time.");
  const steps = (c.SR || 0) + (c.SWR || 0) + (c.SCR || 0) + (c.SCOR || 0);
  $("#facts").innerHTML = [[num(steps), "choices made for this hour"], [num(c.master || 0), "looked at by the master"], [num(c.changed || 0), "changed by the master"]].map(([a, b]) => `<div><b>${a}</b>${b}</div>`).join("");
  $("#bar i").style.width = D.patrol + "%"; $("#bar").setAttribute("aria-valuenow", D.patrol);
  if (!D.practice && !D.has_key && window.keyForm) { if (!$("#keybox")) { $("#ask").innerHTML = `<div id="keybox"></div>`; window.keyForm($("#keybox"), () => { $("#keybox").remove(); pull("team/mode", { ask: true }); }, true); } }
  else if (D.practice || !D.has_key) $("#ask").innerHTML = "";
  else {
    $("#ask").innerHTML = `<button id="watch" class="${D.watch ? "off" : ""}">${D.watch ? "Stop asking" : "Let the master ask"}</button><button id="once" class="off">Ask now${D.next ? ": " + esc(D.next) : ""}</button><small>${D.today} asked today, ${Math.max(0, D.allowance)} left for today, ${num(D.left)} this month</small>`;
    $("#watch").onclick = () => pull("team/mode", { watch: !D.watch }); $("#once").onclick = e => { e.target.disabled = true; e.target.textContent = "Asking"; pull("team/mode", { ask: true }); };
  }
  const plan = [...D.plan].sort((a, b) => b.unsure - a.unsure || stake(b) - stake(a)), open = plan.filter(a => a.unsure).length;
  if (D.patrol === 100 && open) $("#head").textContent = `${many(open, "choice needs", "choices need")} you. The agents handle the rest.`;
  $("#zones").innerHTML = D.zones.map((z, i) => `<button class="zone" style="--z:${COLOR[i]}" data-z="${i}" aria-pressed="${zone === i}"><b class="t">${esc(short(i))} agent</b><small>${esc(Z.zones[i].base)}</small>
    <span class="n"><span><b>${num(z.trains)}</b> trains</span><span><b>${plan.filter(a => a.zone === i).length}</b> decisions</span></span>
    <span class="stack" role="img" aria-label="${z.trains - z.late} not known to be late, ${z.late - z.very} 5 to 29 minutes late, ${z.very} 30 or more">${[[z.trains - z.late, "s0"], [z.late - z.very, "s1"], [z.very, "s2"]].map(([v, k]) => v ? `<i class="${k}" style="flex:${v}"></i>` : "").join("")}</span>
    <ul>${D.divisions.filter(d => d[1] === i).map(d => `<li>${esc(d[2])}<span>${d[3]} trains${d[4] ? `, ${d[4]} late` : ""}</span></li>`).join("")}</ul></button>`).join("");
  $$(".zone").forEach(b => b.onclick = () => { zone = zone === +b.dataset.z ? -1 : +b.dataset.z; all = false; draw(); });
  const mine = plan.filter(a => zone < 0 || a.zone === zone), show = all ? mine : mine.slice(0, 8);
  $("#planname").textContent = zone < 0 ? "Decisions for the next hour" : `${short(zone)} agent, next hour`;
  $("#more").hidden = mine.length <= 8; $("#more").textContent = all ? "Show fewer" : `Show all ${mine.length}`; $("#more").onclick = () => { all = !all; draw(); };
  $("#choices").innerHTML = show.map(card).join("") || `<p class="empty">${D.patrol < 100 ? "Working on it." : `No difficult choice ${zone < 0 ? "" : "in this zone "}before ${hm(D.from + 60)}.${D.practice ? "" : " Trains that run to the timetable rarely get in each other's way."}`}</p>`;
  $$("#choices [data-t]").forEach(b => b.onclick = () => { b.disabled = true; pull("team/order", { key: b.dataset.k, train: b.dataset.t }); });
  $("#cross").innerHTML = D.crossing.filter(x => zone < 0 || x[3] === zone || x[4] === zone).slice(0, 6).map(([t, id, name, a, b, s, late]) => `<div class="line"><time>${hm(t)}</time><div>${esc(id)} ${esc(name)}<small>${esc(short(a))} to ${esc(short(b))}, after ${esc(st(s))}${late >= 5 ? `, ${late} min late` : ""}</small></div></div>`).join("") || `<p class="soft" style="padding:8px 0">No train in the next hour.</p>`;
  $("#log").innerHTML = D.log.filter(x => zone < 0 || x.zone === zone).slice(0, 12).map(x => `<div class="line"><time>${hm(x.at)}</time><div>${x.wait ? "Wait for" : "Send"} ${esc(x.send)} before ${esc(x.over.join(" and "))}<small>${esc(short(x.zone))}, ${esc(st(x.link[0]))} to ${esc(st(x.link[1]))}${x.master ? `, master ${x.master}` : ""}${x.unsure ? ", handed to you" : ""}</small></div></div>`).join("");
  $("#foot").textContent = "Advice for study only. The team is not connected to Indian Railways, and freight trains, signals and repairs are not known here.";
  paint();
}
const stake = a => Math.max(...a.options.map(o => o.extra));
function card(a) {
  const me = a.options[a.choice], worst = stake(a) - me.extra, best = a.options.find(o => !o.extra);
  const why = a.unsure ? `The team would ${me.goes_now ? "send" : "wait for"} ${me.train}, but the what-if check says ${best.train} first saves ${me.extra} weighted late minutes.` : me.extra ? `The what-if check favours ${best.train} by ${me.extra} weighted late minutes, too little to stop the team.` : `${worst} fewer weighted late minutes than the worst option.`;
  const master = !a.master ? "" : `<p class="m"><i>Master</i>${a.master === "changed" ? `Overruled the zone agent, which wanted ${esc(a.zone_pick)}.` : "Agreed with the zone agent."} ${a.crossing.slice(0, 2).map(([t, z]) => `${esc(t)} goes on to ${esc(z.replace(" Railway", ""))}.`).join(" ")}</p>`;
  return `<article class="pick${a.unsure ? " unsure" : ""}" style="--z:${COLOR[a.zone]}"><div class="h"><b>${a.unsure ? "You decide: " + a.options.map(o => esc(o.train)).join(" or ") : `${me.goes_now ? "Send" : "Wait for"} ${esc(me.train)}`}</b><span>${hm(a.at)}, ${esc(a.division)}</span></div>
    <p>${esc(st(a.link[0]))} to ${esc(st(a.link[1]))}, ${a.facts.single_line ? "single line" : "double line"}. ${a.ordered ? "You decided this." : why}</p>${master}
    <div class="o">${a.options.map((o, i) => `<button data-k="${esc(a.key)}" data-t="${esc(o.train)}" aria-pressed="${i === a.choice && !a.unsure}" title="${esc(o.name)}">${esc(o.train)} first <small>${a.unsure ? (i === a.choice ? "the team's choice, " : !o.extra ? "the check's choice, " : "") : ""}${o.late_now >= 5 ? o.late_now + " min late" : esc(o.kind)}</small></button>`).join("")}</div></article>`;
}

/* The map: zones as wide soft bands with their names, trains as dots coloured by lateness. */
const cv = $("#map2"), ctx = cv.getContext("2d");
function paint() {
  const w = cv.clientWidth, h = cv.clientHeight, r = Math.min(2, devicePixelRatio || 1); if (!w) return; cv.width = w * r; cv.height = h * r; ctx.setTransform(r, 0, 0, r, 0, 0);
  const lo = W.stations.map(s => s[3]), la = W.stations.map(s => Math.log(Math.tan(Math.PI / 4 + s[4] * Math.PI / 360)) * 180 / Math.PI), x0 = Math.min(...lo), x1 = Math.max(...lo), y0 = Math.min(...la), y1 = Math.max(...la);
  const k = Math.min((w - 40) / (x1 - x0), (h - 36) / (y1 - y0)), X = i => w / 2 + (lo[i] - (x0 + x1) / 2) * k, Y = i => h / 2 - (la[i] - (y0 + y1) / 2) * k, ink = getComputedStyle(document.body).getPropertyValue("--ink");
  ctx.lineCap = "round"; ctx.lineJoin = "round";
  for (let z = 0; z < 4; z++) { ctx.beginPath(); for (const [a, b] of W.links) if (Z.zone[a] === z) { ctx.moveTo(X(a), Y(a)); ctx.lineTo(X(b), Y(b)); } ctx.strokeStyle = COLOR[z]; ctx.globalAlpha = zone < 0 || zone === z ? .38 : .12; ctx.lineWidth = 11; ctx.stroke(); }
  ctx.globalAlpha = .55; ctx.lineWidth = 1; ctx.strokeStyle = ink; ctx.beginPath(); for (const [a, b] of W.links) { ctx.moveTo(X(a), Y(a)); ctx.lineTo(X(b), Y(b)); } ctx.stroke(); ctx.globalAlpha = 1;
  for (const [a, b] of Z.borders) { ctx.beginPath(); ctx.arc((X(a) + X(b)) / 2, (Y(a) + Y(b)) / 2, 5, 0, 7); ctx.fillStyle = "#fff"; ctx.fill(); ctx.lineWidth = 2; ctx.strokeStyle = "#121619"; ctx.stroke(); }
  for (const lv of [0, 1, 2]) for (const [, a, b, leave, arr, late] of D.trains) { if ((late >= 30 ? 2 : late >= 5 ? 1 : 0) !== lv) continue; const f = b < 0 ? 0 : Math.max(0, Math.min(1, (D.from - leave) / Math.max(1, arr - leave))), q = b < 0 ? a : b; ctx.globalAlpha = zone < 0 || Z.zone[a] === zone ? 1 : .25; ctx.beginPath(); ctx.arc(X(a) + (X(q) - X(a)) * f, Y(a) + (Y(q) - Y(a)) * f, lv ? 3.2 : 2.2, 0, 7); ctx.fillStyle = ["#1a5fa8", "#d98f00", "#c42b36"][lv]; ctx.fill(); }
  ctx.globalAlpha = 1; ctx.font = "700 15px Anek"; ctx.textAlign = "center"; ctx.lineWidth = 5; ctx.strokeStyle = "rgba(255,255,255,.88)"; ctx.fillStyle = "#16242b";
  for (let z = 0; z < 4; z++) { const m = Z.zone.map((v, i) => v === z ? i : -1).filter(i => i >= 0), x = m.reduce((s, i) => s + X(i), 0) / m.length, y = m.reduce((s, i) => s + Y(i), 0) / m.length; ctx.strokeText(short(z), x, y); ctx.fillText(short(z), x, y); }
}
addEventListener("resize", () => D && paint());
$$("#source button").forEach(b => b.onclick = () => pull("team/mode", { practice: b.dataset.p === "1" }));

(async () => {
  try { [W, Z] = await Promise.all([api("world"), api("team/map")]); await document.fonts.load("700 15px Anek"); } catch (e) { $("#head").textContent = "The agents page did not open"; $("#sub").textContent = e.message; return; }
  await pull(); let n = 0;
  setInterval(() => { if (!document.hidden && (D?.patrol < 100 || ++n % 8 === 0)) pull(); }, 1300);
})();
