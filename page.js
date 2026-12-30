// Inside each page: questions for the server go to the Python worker in the outer page.
{
  const real = window.fetch;
  window.fetch = async (url, o = {}) => {
    if (!String(url).startsWith("/api/")) return real(url, o);
    const u = new URL(url, "http://demo"), r = await parent.ask(o.method || "GET", decodeURIComponent(u.pathname), JSON.stringify(Object.fromEntries(u.searchParams)), o.body);
    return new Response(r.text, { status: r.status, headers: { "Content-Type": "application/json" } });
  };
  addEventListener("click", e => {
    const a = e.target.closest?.("a[href^='/']");
    if (a) { e.preventDefault(); parent.go(a.getAttribute("href")); }
  }, true);
}
