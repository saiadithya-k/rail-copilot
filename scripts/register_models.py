"""Write models/MODELS.json: which file is which, its fingerprint, and what it scored. Run after training."""
import hashlib
import json
from pathlib import Path

MODELS = Path(__file__).resolve().parents[1] / "models"
ABOUT = {"south_agent.npz": "The agent for five states. Started from the Tamil Nadu agent, one more round (results/south_training.log)",
         "south_agent_more.npz": "The same agent with the team's extra lessons. Used only as a comparison", "south_team.npz": "Master and four zone agents (scripts/train_team.py, pick_team.py)",
         "tamilnadu_agent.npz": "Trained only on Tamil Nadu (results/tamilnadu_training.log)", "south_index_rule.json": "Settings of the tuned index rule (results/index_rule_tuning.log)"}

if __name__ == "__main__":
    out = {n: {"sha256": hashlib.sha256((MODELS / n).read_bytes()).hexdigest(), "about": a} for n, a in ABOUT.items() if (MODELS / n).exists()}
    (MODELS / "MODELS.json").write_text(json.dumps(out, indent=1))
    print(len(out), "models listed")
