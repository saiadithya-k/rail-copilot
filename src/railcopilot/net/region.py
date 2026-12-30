"""Which part of India the program works on. Choose with --region or the RAIL_REGION setting."""
import os
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Region:
    key: str
    title: str              # shown on screen
    place: str              # used in sentences: "within <place>"
    states: tuple
    freight: tuple          # SIMULATED freight trains per day: normal, heavy
    patience: int           # minutes the simple rule may wait for a more important train; tuned on validation days
    view: tuple             # map background: west, south, east, north
    labels: tuple           # names written on the map: text, longitude, latitude
    agent: str = ""         # whose trained agent to use, when not its own
    sample: bool = False    # invented trains for the public website: one private day per visitor, no outside services


REGIONS = {
    "tamilnadu": Region("tamilnadu", "Tamil Nadu", "Tamil Nadu", ("Tamil", "Puducherry"), (40, 100), 4, (73.0, 6.8, 84.0, 16.6),
                        (("Kerala", 76.35, 10.0), ("Karnataka", 76.9, 12.6), ("Andhra Pradesh", 79.0, 13.85), ("Bay of Bengal", 80.65, 11.6))),
    "south": Region("south", "South India", "the five states",
                    ("Tamil", "Puducherry", "Kerala", "Karnataka", "Andhra", "Telangana"), (160, 400), 2, (71.5, 6.8, 87.5, 21.5),
                    (("Maharashtra", 75.6, 18.6), ("Chhattisgarh", 81.4, 19.6), ("Odisha", 83.6, 19.6), ("Arabian Sea", 73.6, 12.4), ("Bay of Bengal", 82.6, 14.2))),
}
REGIONS["sample"] = replace(REGIONS["tamilnadu"], key="sample", title="Tamil Nadu, sample trains", freight=(20, 50), agent="tamilnadu", sample=True)
REGION = REGIONS[os.environ.get("RAIL_REGION", "south")]
