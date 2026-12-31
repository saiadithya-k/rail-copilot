"use strict";
const $ = s => document.querySelector(s), esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const hm = m => String(m / 60 | 0).padStart(2, "0") + ":" + String(Math.floor(m % 60)).padStart(2, "0"), quiet = matchMedia("(prefers-reduced-motion: reduce)").matches;
const mins = m => m > 0 ? `${m} min late` : m < 0 ? `${-m} min early` : "on time";
let S, R, at = 0, begun = 0, spent = 0, playing = !quiet, minute = 0;
const SCENES = [["Problem", 20, problem], ["Prediction", 32, prediction], ["Decision", 28, decision], ["Result", 28, result]];

function problem() {
  $("#scene").innerHTML = `<h1>Two trains want the same track</h1><p class="say">At ${esc(S.from)}, both trains are ready to leave for ${esc(S.to)}. Only one can go first. The other waits, and trains behind it may wait too.</p>
    <div class="pair">${S.trains.map(t => `<div class="train"><h2>${esc(t.name)}</h2><div class="no">${esc(t.id)}, importance ${t.importance} of 5</div><div class="big ${t.behind > 15 ? "bad" : ""}">${Math.abs(t.behind)}<small>${t.behind < 0 ? "minutes early" : "minutes late"}</small></div></div>`).join("")}</div>
    <p class="say">The usual rule looks at importance and who came first. Here the importance is ${S.trains[0].importance === S.trains[1].importance ? "equal" : "different"}, so it sends <b>${esc(S.trains[S.old].name)}</b>. Is that right?</p>`;
}
function prediction() {
  const table = side => `<table>${S.effect.map(e => `<tr><td>${esc(e.name)}</td><td class="n ${e[side] > 15 ? "bad" : e[side] < 5 ? "good" : ""}">${mins(e[side])}</td></tr>`).join("")}</table>`;
  $("#scene").innerHTML = `<h1>So we play both futures</h1><div class="pair">
    <div class="future"><h2>${esc(S.trains[S.old].name)} first</h2><canvas data-side="old"></canvas>${table("old")}</div>
    <div class="future"><h2>${esc(S.trains[S.new].name)} first</h2><canvas data-side="new"></canvas>${table("new")}</div></div>
    <p class="say">A copy of the nearby railway runs ${S.ahead} minutes ahead for each choice. The table shows the expected delay at the end.</p>`;
}
function decision() {
  const why = [["Minutes late now", t => t.points[0]], ["Extra for a long delay", t => t.points[1]], ["Importance for each minute of track", t => t.points[2]]];
  $("#scene").innerHTML = `<h1>Send ${esc(S.trains[S.new].name)} first</h1><div class="pair"><div><table class="card"><tr><th>Points card</th>${S.trains.map(t => `<th class="n">${esc(t.id)}</th>`).join("")}</tr>
    ${why.map(([n, f]) => `<tr><td>${n}</td>${S.trains.map(t => `<td class="n">${Math.round(f(t))}</td>`).join("")}</tr>`).join("")}
    <tr class="sum"><td>Total</td>${S.trains.map((t, i) => `<td class="n ${i === S.new ? "w" : ""}">${Math.round(t.points.reduce((a, b) => a + b))}</td>`).join("")}</tr></table></div>
    <div><p class="say">The learned agent picks this train. The points card has only three lines, so a person can check it by hand. With light delays it keeps most of the agent's gain. With heavy delays it does worse than the usual rule. Here both agree.</p>
    <p class="say" style="margin-top:14px">Plain code then checks the move: the track is free, the next station has room, and no trains can block each other for good. A person has the last word.</p></div></div>`;
}
function result() {
  const { rows, days } = R.real, top = Math.max(...rows.map(r => r.delay)), gain = rows.find(r => r.us), light = R.rows.find(r => r.us);
  $("#scene").innerHTML = `<h1>${Math.abs(gain.change)}% less delay than the usual rule</h1>
    <div class="bars" role="img" aria-label="${esc(rows.map(r => `${r.name} ${r.change}%`).join(", "))}">${rows.map(r => `<div class="${r.us ? "us" : r.name.includes("card") ? "card3" : ""}"><b>${esc(r.name)}</b><span><i style="width:${72 * r.delay / top}%"></i>${r.change ? (r.change > 0 ? "+" : "−") + Math.abs(r.change) + "%" : "compared with this"}</span></div>`).join("")}</div>
    <p class="say">${days} simulated days the agent never saw, with delays set to match 196 real trains. Bars show minutes late, multiplied by importance, so shorter is better. The gain depends on how late trains are: with the lighter delays we first guessed, the agent beat the tuned rule by ${Math.abs(light.change)}%. The agent is not always right: on the day of this example, when it strongly disagreed with the usual rule, the forecast took its side in ${S.agent_right} of ${S.disagreements} cases.</p>
    <p class="say"><a href="/">Try it yourself in the simulator</a></p>`;
}

/* Two small maps that play the same ninety minutes */
function maps(f) {
  const xy = Object.values(S.places), k = Math.cos(16 * Math.PI / 180), xs = xy.map(p => p[0] * k), ys = xy.map(p => p[1]), x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  minute = S.minute + S.ahead * f;
  for (const c of document.querySelectorAll(".future canvas")) {
    const d = devicePixelRatio || 1, w = c.clientWidth, h = c.clientHeight; if (c.width !== Math.round(w * d)) { c.width = w * d; c.height = h * d; }
    const g = c.getContext("2d"), z = Math.min((w - 150) / (x1 - x0 || 1), (h - 60) / (y1 - y0 || 1)), P = s => { const p = S.places[s]; return [(p[0] * k - (x0 + x1) / 2) * z + w / 2, ((y0 + y1) / 2 - p[1]) * z + h / 2]; };
    g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, w, h); g.lineCap = "round"; g.strokeStyle = "#4a565e"; g.lineWidth = 3;
    const legs = S.legs[c.dataset.side], all = [...Object.values(S.legs.old), ...Object.values(S.legs.new)].flat(); g.beginPath(); for (const [a, b] of all) { g.moveTo(...P(a)); g.lineTo(...P(b)); } g.stroke();
    g.strokeStyle = "#ffb52e"; g.lineWidth = 6; g.beginPath(); g.moveTo(...P(S.link[0])); g.lineTo(...P(S.link[1])); g.stroke();
    g.font = "500 14px Anek"; g.fillStyle = "#b3a88d"; { const [x, y] = P(S.link[0]); g.textAlign = "right"; g.fillText(S.from, x - 14, y + 14); g.textAlign = "left"; }
    const boxes = [];
    for (const e of S.effect) {
      const run = legs[e.k] || []; if (!run.length) continue;
      let i = run.findLastIndex(l => l[2] <= minute), p; if (i < 0) p = P(run[0][0]); else { const [a, b, t0, t1] = run[i], q = Math.min(1, (minute - t0) / Math.max(1, t1 - t0)), A = P(a), B = P(b); p = [A[0] + (B[0] - A[0]) * q, A[1] + (B[1] - A[1]) * q]; }
      const mine = S.trains.some(t => t.k === e.k); g.beginPath(); g.arc(...p, mine ? 8 : 6, 0, 7); g.fillStyle = e[c.dataset.side] > 15 ? "#ff8278" : "#7fd08a"; g.fill(); g.strokeStyle = "#0c0f12"; g.lineWidth = 2; g.stroke();
      let y = p[1] - 12; while (boxes.some(b => Math.abs(b[0] - p[0]) < 60 && Math.abs(b[1] - y) < 16)) y -= 16; boxes.push([p[0], y]); g.fillStyle = "#f3ead6"; g.font = `${mine ? 700 : 500} 15px Anek`; g.fillText(e.id, p[0] + 8, y);
    }
  }
}

function show(i) {
  at = (i + SCENES.length) % SCENES.length; begun = performance.now(); spent = 0; SCENES[at][2](); minute = S.minute;
  $("#steps").innerHTML = SCENES.map(([n], j) => `<li><button ${j === at ? "aria-current=step" : ""} class="${j < at ? "done" : ""}">${n}<i></i></button></li>`).join("");
  document.querySelectorAll("#steps button").forEach((b, j) => b.onclick = () => show(j)); $("#next").textContent = at === SCENES.length - 1 ? "Start again" : "Next"; tick();
}
function tick() {
  const now = performance.now(); if (playing) spent += now - begun; begun = now;
  const f = Math.min(1, spent / 1000 / SCENES[at][1]); const bar = $("#steps [aria-current] i"); if (bar) bar.style.width = 100 * f + "%";
  if (at === 1) maps(quiet || !playing && !spent ? .6 : Math.min(1, f * 1.25)); $("#clock").textContent = hm(minute || S.minute);
  if (f === 1 && playing) { if (at < SCENES.length - 1) show(at + 1); else setPlay(false); }
}
const setPlay = p => { playing = p; begun = performance.now(); $("#run").textContent = p ? "Pause" : "Play"; };
$("#run").onclick = () => { if (!playing && spent / 1000 >= SCENES[at][1]) show(0); setPlay(!playing); };
$("#next").onclick = () => show(at + 1); $("#back").onclick = () => show(at - 1);
addEventListener("keydown", e => { if (e.target.closest?.("button, a")) return; if (e.key === "ArrowRight") show(at + 1); if (e.key === "ArrowLeft") show(at - 1); if (e.key === " ") { e.preventDefault(); $("#run").click(); } });
fetch("/api/story").then(r => r.json()).then(j => { ({ story: S, results: R } = j); show(0); if (quiet) setPlay(false); const loop = () => { tick(); requestAnimationFrame(loop); }; loop(); })
  .catch(() => { $("#scene").innerHTML = "<h1>The demo could not load</h1><p class='say'>Reload the page.</p>"; });
