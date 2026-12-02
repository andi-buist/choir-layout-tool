import logging

from nicegui import ui
from nicegui.events import UploadEventArguments
import numpy as np
from typing import List
from pathlib import Path
import json

from src.objects import *
from src.components.stage_edit import (
    get_default_voice_parts
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def load_local_stage() -> List[StagePart]:
    arc_matrix = np.tile(get_default_voice_parts(15), (9, 1))
    arc_matrix[1, 0] = None
    arc_matrix[1, -1] = None
    return [
        ArcStagePart("arc1", arc_matrix, (650, 330), (400, 185), radius = 2000, angle = 20),
        RectStagePart("extra1", np.array([["s1", "s1"]]), (40, 40), (745, 367), rotation=15)
    ]
    # path = Path(__file__).resolve().parent / "data" / "stage.json"
    # try:
    #     with open(path, "r") as file:
    #         stage_part_list = [ArcStagePart(**stage_part) for stage_part in json.load(file)]

    #         logger.info(f"Local file loaded successfully, {len(stage_part_list)} stage parts loaded")
    #         return stage_part_list
    # except:
    #     logger.warning("No local file, presuming in deployment")
    #     return []

def load_local_singers() -> List[Singer]:
    path = Path(__file__).resolve().parent.parent.parent / "data" / "singers.json"
    try:
        with open(path, "r") as file:
            singer_list = [Singer(**singer) for singer in json.load(file)]

            logger.info(f"Local file loaded successfully, {len(singer_list)} singers loaded")
            return singer_list
    except:
        logger.warning("No local file, presuming in deployment")
        return []

class FileUploader:
    def __init__(self):
        self.dialog = None
        self.singers = None
        self.stage_parts = None
        self.confirmed = False

    async def open_dialog(self):
        with ui.dialog() as self.dialog, ui.card().classes("w-96"):
            ui.markdown("##### Load singers and/or a stage layout")
            ui.label("Singer list (.json)")
            ui.upload(
                multiple=False,
                max_files=1,
                on_upload=self.handle_singer_upload,
                auto_upload=True,
            ).props('accept=".json"')

            ui.label("Stage layout (.json)")
            ui.upload(
                multiple=False,
                max_files=1,
                on_upload=self.handle_stage_upload,
                auto_upload=True,
            ).props('accept=".json"')

            with ui.row().classes("justify-end w-full"):
                ui.button("Cancel", on_click=self.dialog.close)
                ui.button("Load", on_click=self.confirm_load)

        self.dialog.open()

    def confirm_load(self):
        self.confirmed = True
        self.dialog.close()

    async def handle_singer_upload(self, uploaded: UploadEventArguments):
        self.singers = None
        try:
            singers = await uploaded.file.json()
        except (UnicodeDecodeError, ValueError) as error:
            ui.notify(f"Could not read singer JSON: {error}", type="negative")
            return

        if not isinstance(singers, list) or any(not isinstance(singer, dict) for singer in singers):
            ui.notify("Singer JSON must contain a list of singer objects", type="negative")
            return

        self.singers = singers

    async def handle_stage_upload(self, uploaded: UploadEventArguments):
        self.stage_parts = None
        try:
            stage_parts = await uploaded.file.json()
        except (UnicodeDecodeError, ValueError) as error:
            ui.notify(f"Could not read stage JSON: {error}", type="negative")
            return

        if not isinstance(stage_parts, list) or any(not isinstance(stage_part, dict) for stage_part in stage_parts):
            ui.notify("Singer JSON must contain a list of stage_part objects", type="negative")
            return

        self.stage_parts = stage_parts
