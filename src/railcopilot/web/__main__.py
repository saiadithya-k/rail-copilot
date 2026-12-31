import argparse
import logging
import os
import threading
import webbrowser

import uvicorn

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Open the control room")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--host", default="127.0.0.1", help="0.0.0.0 inside Docker; otherwise keep the default, which only this computer can reach")
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--region", choices=("south", "tamilnadu", "sample"), help="five southern states (default) Tamil Nadu only, or the sample railway")
    ap.add_argument("--live", action="store_true", help="open the live page instead of the simulator")
    ap.add_argument("--monitor", action="store_true", help="open the monitor page")
    args = ap.parse_args()
    # What happened, for finding problems later. Keys are never logged.
    logging.basicConfig(filename="railcopilot.log", level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if args.region:
        os.environ["RAIL_REGION"] = args.region
    page = "/live" if args.live else "/monitor" if args.monitor else "/"
    if not args.no_browser:
        threading.Timer(2.0, webbrowser.open, [f"http://127.0.0.1:{args.port}{page}"]).start()
    print(f"Simulator:   http://127.0.0.1:{args.port}\nLive trains: http://127.0.0.1:{args.port}/live\nMonitor:     http://127.0.0.1:{args.port}/monitor   (press Ctrl+C to stop)")
    uvicorn.run("railcopilot.web.server:app", host=args.host, port=args.port, log_level="warning")
