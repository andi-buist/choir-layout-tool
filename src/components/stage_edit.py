from nicegui import ui
import numpy as np
import pandas as pd
from functools import partial
from io import StringIO
from typing import List, Optional, Tuple
from copy import deepcopy
import zlib, struct, base64

from src.objects import *

VOICE_PARTS: Tuple[Optional[str], ...] = ("a1", "a2", "b", "s2", "s1", None)
VOICE_PART_WEIGHTS = {"a1": 1,
                      "a2": 1,
                      "b": 1,
                      "s2": 1,
                      "s1": 1}

MAX_ROWS = 26

def make_blank_png(width=800, height=550, colour=(0, 0, 0, 0)) -> str:
    raw_row = b"\x00" + bytes(colour) * width
    raw_data = raw_row * height

    def chunk(tag, data):
        return (
            struct.pack("!I", len(data))
            + tag
            + data
            + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack("!IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw_data))
        + chunk(b"IEND", b"")
    )
    return "data:image/png;base64," + base64.b64encode(png).decode()

def get_default_voice_parts(columns: int) -> List[str]:
    total_weight = sum(VOICE_PART_WEIGHTS.values())
    voice_parts = []

    for column in range(columns):
        position = column * total_weight / columns
        cumulative_weight = 0
        for voice_part, weight in VOICE_PART_WEIGHTS.items():
            cumulative_weight += weight
            if position < cumulative_weight:
                voice_parts.append(voice_part)
                break

    return voice_parts

def stage_layout_to_json(assignments: np.ndarray) -> str:
    return pd.DataFrame(assignments[::-1, :]).to_csv(
        index=False,
        header=False,
        na_rep="None",
        lineterminator="\n",
    )

class StageEditor:
    def __init__(self, stage: Stage):
        self.stage = deepcopy(stage)
        self.stage_part_idx: int = 0

        self.dialog = None
        self.result: Optional[Stage] = None
        self._refresh_content: list[ui.refreshable] = []
        self.auto_reweight = True

    @property
    def current_stage_part(self) -> StagePart:
        return self.stage.parts[self.stage_part_idx]

    @property
    def rows(self) -> int:
        return self.current_stage_part.places.shape[0]

    @property
    def columns(self) -> int:
        return self.current_stage_part.places.shape[1]

    def _refresh(self) -> None:
        if len(self._refresh_content) > 0:
           for content in self._refresh_content:
               content.refresh()

    def _add_row(self) -> None:
        if self.rows < MAX_ROWS:
            if self.auto_reweight:
                new_row = np.array(get_default_voice_parts(self.columns), dtype=object)
            else:
                new_row = self.current_stage_part.places[-1, :].copy()
            self.current_stage_part.places = np.vstack((self.current_stage_part.places, new_row))
            self._refresh()

    def _remove_row(self) -> None:
        if self.rows > 1:
            self.current_stage_part.places = np.delete(self.current_stage_part.places, -1, axis=0)
            self._refresh()

    def _resize_columns(self, columns: int) -> None:
        if self.auto_reweight:
            preserved_columns = min(self.columns, columns)
            missing_rows, missing_columns = np.where(
                np.equal(self.current_stage_part.places[:, :preserved_columns], None)
            )
            rebalanced_row = np.array(get_default_voice_parts(columns), dtype=object)
            self.current_stage_part.places = np.tile(rebalanced_row, (self.rows, 1))
            self.current_stage_part.places[missing_rows, missing_columns] = None
        elif columns == (self.columns + 1):
            new_column = self.current_stage_part.places[:, -1:].copy()
            self.current_stage_part.places = np.hstack((self.current_stage_part.places, new_column))
        else:
            self.current_stage_part.places = np.delete(self.current_stage_part.places, -1, axis=1)

        self._refresh()

    def _reset_weighting(self) -> None:
        default_row = np.array(get_default_voice_parts(self.columns), dtype=object)
        self.current_stage_part.places = np.tile(default_row, (self.rows, 1))
        self._refresh()

    def _add_column(self) -> None:
        self._resize_columns(self.columns + 1)

    def _remove_column(self) -> None:
        if self.columns > 1:
            self._resize_columns(self.columns - 1)

    def _cycle_assignment(self, row: int, column: int) -> None:
        current = self.current_stage_part.places[row][column]
        self.current_stage_part.places[row][column] = VOICE_PARTS[
            (VOICE_PARTS.index(current) + 1) % len(VOICE_PARTS)
        ]
        self._refresh()

    def _none_rc(
        self,
        row: Optional[int] = None,
        column: Optional[int] = None,
    ) -> None:
        if (row is None) == (column is None):
            raise ValueError("Specify exactly one row or column")
        if row is not None:
            self.current_stage_part.places[row, :] = None
        else:
            self.current_stage_part.places[:, column] = None
        self._refresh()

    async def open_dialog(self) -> None:
        self._refresh_content = []

        with ui.dialog() as self.dialog, ui.card().classes("w-4/5 h-[90vh] max-w-none"):
            @ui.refreshable
            def stage_layout_content():
                def build_svg():
                    return f'<text x="400" y="200" fill="#fff" font-size="11" text-anchor="middle">Hi</text>'
                self.stage_layout_view = (
                    ui.interactive_image(
                        source=make_blank_png(800, 400),
                        events=["pointerdown", "pointermove", "pointerup"],
                        cross=False,
                    )
                    .props('draggable="false" ondragstart="return false;" style="width: full; height: auto;"')
                    .classes("w-4/5 mx-auto bg-dark border border-gray-700 rounded-lg select-none")
                    .on(type="pointer_move", throttle=0.2)
                )
                self.stage_layout_view.content = build_svg()

            @ui.refreshable
            def stage_part_editor_content():
                with ui.row().classes("w-full items-center"):
                    ui.button("Add row", on_click=self._add_row).props(
                        "disable" if self.rows >= MAX_ROWS else ""
                    )
                    ui.button(
                        "Remove row",
                        on_click=self._remove_row,
                    ).props("disable" if self.rows <= 1 else "")
                    ui.button("Add column", on_click=self._add_column)
                    ui.button(
                        "Remove column",
                        on_click=self._remove_column,
                    ).props("disable" if self.columns <= 1 else "")
                    ui.select(
                        label="Stage part to edit",
                        options=dict(zip(range(len(self.stage.parts)), [p.name for p in self.stage.parts])),
                        value=self.stage_part_idx,
                        on_change=lambda e: (
                            setattr(self, "stage_part_idx", e.value),
                            self._refresh()
                        )
                        ).classes("w-1/5")
                    ui.checkbox(
                        "Reweight voice parts automatically?",
                        value=self.auto_reweight,
                        on_change=lambda e: setattr(self, "auto_reweight", e.value)
                        ).classes("ml-auto")

                with ui.element("div").style(
                    "width: 100%; "
                    "height: calc(90vh - 10rem); "
                    "overflow: hidden; "
                    "display: grid; "
                    f"grid-template-columns: 2rem repeat({self.columns}, minmax(0, 1fr)); "
                    f"grid-template-rows: 2.25rem repeat({self.rows}, minmax(0, 1fr)); "
                    "gap: clamp(1px, 0.25vw, 4px); align-items: stretch;"
                ):
                    gradient = ", ".join(
                        VOICE_COLOURS.values()
                    )
                    ui.button(
                        icon="refresh",
                        color="transparent",
                        on_click=self._reset_weighting,
                    ).style(
                        "width: 1.75rem; height: 1.75rem; min-width: 0; "
                        "padding: 0; margin: auto; "
                        "background-color: transparent !important; "
                        f"background-image: linear-gradient(90deg, {gradient}) !important; "
                        "color: white !important;"
                    )
                    for column in range(self.columns):
                        ui.button(
                            str(column + 1),
                            color=NONE_COLOUR,
                            on_click=partial(self._none_rc, column=column)
                        ).classes("w-full text-center")

                    for display_row in range(self.rows):
                        row = self.rows - display_row - 1
                        assignments = self.current_stage_part.places[row]
                        row_name = chr(ord("A") + display_row)
                        ui.button(
                            row_name,
                            color=NONE_COLOUR,
                            on_click=partial(self._none_rc, row=row),
                        ).props("dense").classes("w-full h-full text-center")
                        for column, assignment in enumerate(assignments):
                            text = VOICE_PRETTY_NAMES.get(assignment, "None")
                            colour = VOICE_COLOURS.get(assignment, NONE_COLOUR)
                            ui.button(
                                text,
                                color=colour,
                                on_click=partial(self._cycle_assignment, row, column),
                            ).props("dense").style(
                                "color: white; width: 100%; height: 100%; "
                                "min-width: 0; min-height: 0; padding: 0; "
                                "font-size: clamp(0.45rem, min(0.9vw, 1.5vh), 0.85rem); "
                                "line-height: 1; white-space: normal;"
                            )

                with ui.row().classes("justify-end w-full"):
                    ui.button("Cancel", on_click=self.dialog.close)

                    def apply_changes():
                        self.result = self.stage.parts
                        self.dialog.close()

                    ui.button("Apply", on_click=apply_changes)

            # add refreshable content to the refresh method
            self._refresh_content.append(stage_layout_content)
            self._refresh_content.append(stage_part_editor_content)

            with ui.tabs().classes("w-full") as tabs:
                stage_layout_tab = ui.tab("Stage Layout", icon="open_with").classes("w-full")
                stage_part_editor_tab = ui.tab("Stage Part Edit", icon="calendar_view_month").classes("w-full")

            with ui.tab_panels(tabs, value=stage_layout_tab).classes("w-full"):
                with ui.tab_panel(stage_layout_tab):
                    stage_layout_content()
                with ui.tab_panel(stage_part_editor_tab):
                    stage_part_editor_content()

        self.dialog.open()
