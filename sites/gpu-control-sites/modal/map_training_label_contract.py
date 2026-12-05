# Generated from contracts/map-training-label.json.
import re

_MAP_TRAINING_LABEL = re.compile("[A-Za-z0-9][A-Za-z0-9_-]{0,63}")

def is_map_training_label(value: object) -> bool:
    return isinstance(value, str) and _MAP_TRAINING_LABEL.fullmatch(value) is not None
