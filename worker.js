// Runs the whole railway, in Python, away from the page so the map stays smooth.
import { loadPyodide } from "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/pyodide.mjs";
const say = text => postMessage({ say: text });
let call;
const ready = (async () => {
  say("Loading Python into your browser");
  const [py, files] = await Promise.all([loadPyodide({ indexURL: "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/" }), fetch("app.zip").then(r => r.arrayBuffer())]);
  await py.loadPackage("numpy", { messageCallback: () => {} });
  say("Building the railway");
  py.unpackArchive(files, "zip", { extractDir: "/app" });
  py.runPython(`
import os, sys
os.environ["RAIL_REGION"] = "sample"
sys.path[:0] = ["/app", "/app/src"]
import shim
from railcopilot.web import server
def answer(method, path, query, body):
    return list(shim.call(server.app, method, path, query, body))
`);
  call = py.globals.get("answer");
  const r = call("GET", "/api/day", "", ""); r.destroy();
  postMessage({ ready: true });
})().catch(e => { postMessage({ failed: String(e.message || e).slice(-300) }); throw e; });
onmessage = async ({ data: { id, method, path, query, body } }) => {
  try { await ready; const r = call(method, path, query, body || ""), [status, text] = r.toJs(); r.destroy(); postMessage({ id, status, text }); }
  catch (e) { postMessage({ id, status: 500, text: JSON.stringify({ detail: "The demo stopped. Reload the page." }) }); }
};
