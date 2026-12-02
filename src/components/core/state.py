import numpy as np
from typing import List, Optional
from pathlib import Path
import logging
import json

from src.components.files import load_local_singers, load_local_stage
from src.objects import *
from src.components.stage_edit import (
    get_default_voice_parts
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class AppState:
    stage_w, stage_h = (800, 400)
    place_positions = {}

    stage_parts = load_local_stage()
    singers = load_local_singers()

    selected_singer: Singer = None
    dragging_singer: Optional[Singer] = None
    drag_position = (0.0, 0.0)