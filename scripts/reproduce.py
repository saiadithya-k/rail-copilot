"""One command for every table and chart of version 4:   python scripts/reproduce.py   (about two hours on two cores)

    --quick   fewer days, to see that everything runs (about ten minutes). It writes to the same files, so restore them with git afterwards.
Training is separate (scripts/train_network.py): the trained agents are in models/ and are used as they are.
"""
import argparse
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--quick", action="store_true")
    q = ap.parse_args().quick
    steps = [["evaluate_network.py", "--days", "1" if q else "14", "--slow-days", "0", "--skip", "Look-ahead", "Co-pilot", "--add"], ["compare_policies.py", "--grid", "--grid-days", "1" if q else "14"],
             ["robustness.py", "measured", "--days", "2" if q else "14"], ["robustness.py", "ablation", "--days", "2" if q else "7"], ["robustness.py", "assumptions", "--days", "1" if q else "7"], ["robustness.py", "stress", "--days", "1" if q else "3"],
             ["check_realism.py"], ["make_story.py"], ["measure_speed.py"], ["draw_proof.py"]]
    for s in steps:
        start = time.time()
        print("running", *s, flush=True)
        subprocess.run([sys.executable, str(ROOT / "scripts" / s[0]), *s[1:]], cwd=ROOT, check=True)
        print(f"   done in {(time.time() - start) / 60:.1f} min", flush=True)
