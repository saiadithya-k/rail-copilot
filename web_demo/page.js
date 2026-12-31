// Inside each page: questions for the server go to the Python worker in the outer page.
{
  const real = window.fetch;
  window.fetch = async (url, o = {}) => {
    if (!String(url).startsWith("/api/")) return real(url, o);
    const u = new URL(url, "http://demo"), r = await parent.ask(o.method || "GET", decodeURIComponent(u.pathname), JSON.stringify(Object.fromEntries(u.searchParams)), o.body);
    if (r.status === 200 && /^\/api\/(now|team)$/.test(u.pathname)) { const j = JSON.parse(r.text); if (j.has_key) window.noteLeft?.(j.left); }
    return new Response(r.text, { status: r.status, headers: { "Content-Type": "application/json" } });
  };
  addEventListener("click", e => {
    const a = e.target.closest?.("a[href^='/']");
    if (a) { e.preventDefault(); parent.go(a.getAttribute("href")); }
  }, true);
}
// Real delays on the website. The visitor's own RailRadar key stays in this browser and is sent only to RailRadar.
{
  const NAME = "rail-key", month = () => new Date(Date.now() + 330 * 60000).toISOString().slice(0, 7);
  const read = () => { for (const s of [localStorage, sessionStorage]) try { const k = JSON.parse(s.getItem(NAME)); if (k?.key) return [s, k]; } catch { /* storage is off */ } return [null, null]; };
  const send = async body => { const r = await fetch("/api/key", { method: "POST", body: JSON.stringify(body) }), j = await r.json(); if (!r.ok) throw new Error(j.detail || "The key could not be used"); return j; };
  window.forgetKey = async () => { for (const s of [localStorage, sessionStorage]) try { s.removeItem(NAME); } catch { /* storage is off */ } await send({ key: "" }); };
  window.noteLeft = left => { const [s, k] = read(); if (s && typeof left === "number") try { s.setItem(NAME, JSON.stringify({ ...k, month: month(), left: left + 5 })); } catch { /* storage is off */ } };
  window.keyForm = (box, done, open) => {
    if (!open) { box.innerHTML = `<button class="plain sm" id="addkey">Add real delays</button>`; box.firstChild.onclick = () => { if (document.body.classList.contains("bigmap")) document.querySelector("#grab").click(); window.keyForm(box, done, true); box.querySelector("#rk").focus(); }; return; }
    box.innerHTML = `<form class="keyform"><label for="rk">See real delays with your own RailRadar key</label>
      <div class="row"><input id="rk" type="password" autocomplete="off" spellcheck="false" placeholder="Paste your key"><button class="primary">Show real delays</button></div>
      <label class="sm"><input type="checkbox" id="keep"> Remember on this device</label>
      <p class="soft sm">Free keys: <a href="https://railradar.in/docs/quickstart" target="_blank" rel="noopener">railradar.in</a>, 500 requests a month. Your key stays in this browser and is sent only to RailRadar.</p>
      <p class="trouble" role="alert" hidden></p></form>`;
    const f = box.querySelector("form");
    f.onsubmit = async e => {
      e.preventDefault(); const key = f.querySelector("#rk").value.trim(), bad = f.querySelector(".trouble");
      try {
        if (!key) throw new Error("Paste your key first."); await send({ key });
        try { (f.querySelector("#keep").checked ? localStorage : sessionStorage).setItem(NAME, JSON.stringify({ key })); } catch { /* storage is off: the key lasts until the page closes */ }
        done();
      } catch (err) { bad.hidden = false; bad.textContent = err.message; }
    };
  };
}
