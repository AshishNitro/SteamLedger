"""Real data from the TUM continuous distillation mini-plant, for a second demo column.

Source: https://doi.org/10.5281/zenodo.17628963, CC BY 4.0. Show this source wherever the data is shown.
The plant is in Munich, distils water at laboratory scale, and has no steam flow.
"""

import hashlib
import urllib.request
import zipfile
from pathlib import Path

import pandas as pd

from .types import ImportProblem

URL = "https://zenodo.org/api/records/17628963/files/ContinuousDistillationData.zip/content"
SIZE = 3_563_071
SHA256 = "8076e5cec0c1137ab0902c305a2603a4c4ec672308db563ff9749a9b9a7a34ec"

WATER = "ContinuousDistillationData/ScenarioA_SingleComponent_Water/"
EXPERIMENT = WATER + "operating_point_004/train_normal_experiment_002.csv"
WATER_OVERVIEW = WATER + "FeaturesOverview_Water.csv"
BUTANOL_OVERVIEW = (
    "ContinuousDistillationData/ScenarioB_BinaryComponent_n-butanolwater/FeaturesOverview_ButanolWater.csv"
)

# The overview files give no units. The experiment's metadata states mbar and kg/hr. The tank weights change
# at the rate of the flows only if they are in kg. No source states the unit of the PDIC tags.
COLUMN_TEMPERATURES = ("T101", "T102", "T104", "T106", "T108", "T110", "T112", "T114")
UNITS = {
    **dict.fromkeys(COLUMN_TEMPERATURES, "degC"),
    "T116": "degC",
    "TH101_Temperature": "degC",
    "PIC101": "mbar",
    **dict.fromkeys(["PDIC101", "PDIC102", "PDIC103"], ""),
    **dict.fromkeys(["M101", "M102", "M103"], "kg/h"),
    **dict.fromkeys(["A101", "A102", "A103"], "kg"),
    "R": "",
}


def download(folder: Path) -> Path:
    with urllib.request.urlopen(URL, timeout=60) as response:
        content = response.read(SIZE + 1)
    if hashlib.sha256(content).hexdigest() != SHA256:
        raise ImportProblem("The downloaded mini-plant file does not match the published file.")
    path = folder / "tum_continuous_distillation.zip"
    path.write_bytes(content)
    return path


def convert(zip_path: Path, folder: Path) -> dict[str, Path]:
    """Write a historian file and a tag list. The values stay as published."""
    with zipfile.ZipFile(zip_path) as archive:
        experiment = _read_member(archive, EXPERIMENT)
        water = _read_member(archive, WATER_OVERVIEW).set_index("SensorActuatorName")["Description"]
        butanol = _read_member(archive, BUTANOL_OVERVIEW).set_index("SensorActuatorName")["Description"]

    # The water overview gives every column temperature the same description. The butanol overview is for the
    # same column and says where each sensor is. The data files say PDIC where the water overview says PD.
    descriptions = {tag: water.get(tag.replace("PDIC", "PD"), "") for tag in UNITS}
    descriptions |= {tag: butanol.get(tag, "") for tag in COLUMN_TEMPERATURES}
    files = {"historian": folder / "miniplant_historian.csv", "tag_list": folder / "miniplant_tags.csv"}
    experiment[["Time", *UNITS]].to_csv(files["historian"], index=False)
    pd.DataFrame(
        {
            "tag": list(UNITS),
            "description": list(descriptions.values()),
            "unit": list(UNITS.values()),
        }
    ).to_csv(files["tag_list"], index=False)
    return files


def _read_member(archive: zipfile.ZipFile, name: str) -> pd.DataFrame:
    with archive.open(name) as member:
        return pd.read_csv(member, dtype=str, keep_default_na=False)
