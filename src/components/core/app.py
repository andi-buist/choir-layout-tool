import logging
from nicegui import ui
import numpy as np
import re
from dataclasses import asdict
from typing import List, Optional, Tuple
import json, math
import time
from copy import deepcopy

from src.objects import *
from src.components.core.state import AppState
from src.components.files import FileUploader
from src.components.stage_edit import make_blank_png
from src.components.placement import randomise_singer_places
from src.components.stage_edit import (
    StageEditor
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class ChoirApp:
    def __init__(self, appstate: AppState):
        self.appstate = appstate

        self.show_icons = True
        self.show_locks = True
        self.show_guides = False

    @property
    def stage(self) -> Stage:
        return Stage(self.appstate.stage_parts)

    def refresh(self):
        self.stage_view.content = self.build_svg()
        self.inspector.refresh()

    def randomise_callback(self):
        ui.notification("I think I broke this, soz. Will fix soooon 💖")
        #TODO: Fix this to:
        # 1. get singers_to_randomise (not locked)
        # 2. shuffle their order
        # 3. for that voice_part, build a weighted map over the stage parts, factoring in fill_order, place voice_part, row/col shift from ideal
        # 4. assign, onto next
        # randomise_singer_places(
        #     self.appstate.singers,
        #     self.stage
        # )
        #self.refresh()

    def get_singer_xy(self, s: Singer, idx: int):
        if self.appstate.dragging_singer and self.appstate.dragging_singer.id == s.id:
            return self.appstate.drag_position # mouse cursor location
        if s.place_id is not None and s.place_id in self.appstate.place_positions:
            return self.appstate.place_positions[s.place_id] # assigned place
        return (50 + idx * 45, 40) # default place if not assigned

    def nearest_place(self, x: float, y: float) -> Tuple[Optional[str], float]:
        closest = None
        closest_distance = math.inf

        for place_id, _, _, _ in self.stage.iter_places():
            position = self.appstate.place_positions.get(place_id)
            if position is None:
                continue
            distance = math.hypot(x - position[0], y - position[1])
            if distance < closest_distance:
                closest = place_id
                closest_distance = distance

        return closest, closest_distance

    def build_svg(self) -> str:
        def render_singers():
            def marker_icon(name: str, center_x: float, center_y: float):
                colour, icon_name = MARKER_ICONS[name]
                return (
                    f'<text x="{center_x}" y="{center_y}" class="material-icons" '
                    f'font-family="Material Icons" font-size="6" fill="{colour}" '
                    'text-anchor="middle" dominant-baseline="central" '
                    'style="font-feature-settings:\'liga\';-webkit-font-feature-settings:\'liga\';">'
                    f'{icon_name}</text>'
                )

            _elements = []

            for idx, singer in enumerate(self.appstate.singers):
                x, y = self.get_singer_xy(singer, idx)
                colour = VOICE_COLOURS.get(singer.voice_part, "#9ca3af")
                stroke_colour = voice_colours_deep.get(singer.voice_part, "#131416")

                initials_text = "".join([s[:1] for s in re.sub('[(){}<>]', '', singer.name).split(" ")])

                stroke = (
                    "#ffffff"
                    if singer == self.appstate.selected_singer
                    else ("#ef4444" if singer.locked and self.show_locks else stroke_colour)
                )
                stroke_width = 3 if (singer == self.appstate.selected_singer or singer.locked and self.show_locks) else 1.5

                _elements.append(
                    f'<circle cx="{x}" cy="{y}" r="{PLACE_RADIUS + 2}" fill="{colour}" stroke="{stroke}" stroke-width="{stroke_width}"/>'
                )
                _elements.append(
                    f'<text x="{x}" y="{y+4}" fill="#111" font-size="11" font-weight="bold" text-anchor="middle">{initials_text}</text>' #to change to inits
                )
                if self.show_icons:
                    if singer.needs_chair:
                        _elements.append(marker_icon("chair", x + 13, y - 13))
                    if singer.hearing_req:
                        _elements.append(marker_icon("hearing_req", x + 15, y))
                    if singer.notes is not None and singer.notes != "":
                        _elements.append(marker_icon("notes", x + 13, y + 13))

            return _elements

        elements = []

        for idx, stage_part in enumerate(self.appstate.stage_parts):
            _elements, _positions = stage_part.render(show_guides = self.show_guides)
            elements += _elements
            if idx == 0:
                self.appstate.place_positions = _positions
            else:
                self.appstate.place_positions = dict(self.appstate.place_positions, **_positions)
        elements += render_singers()

        return "".join(elements)

    def handle_pointer(self, e):
        mx, my = e.image_x, e.image_y

        # Check pointer_type safely, or fall back to mobile User-Agent detection
        pointer_type = getattr(e, "pointer_type", None)
        if pointer_type is not None:
            is_touch = pointer_type in ("touch", "pen")
        else:
            ua = e.client.request.headers.get("user-agent", "") if e.client and e.client.request else ""
            is_touch = any(k in ua for k in ("Mobile", "Android", "iPhone", "iPad"))

        # Mobile
        if is_touch:
            if e.type != "pointerdown":
                return

            # 1. Select a Singer
            for idx, s in reversed(list(enumerate(self.appstate.singers))):
                sx, sy = self.get_singer_xy(s, idx)
                if math.hypot(mx - sx, my - sy) <= 28:
                    # Swap two singers
                    if self.appstate.selected_singer and self.appstate.selected_singer != s and not self.appstate.selected_singer.locked and not s.locked:
                        self.appstate.selected_singer.place_id, s.place_id = s.place_id, self.appstate.selected_singer.place_id
                        self.appstate.selected_singer = None  # Done, deselect
                    else:
                        self.appstate.selected_singer = s  # Pick up / inspect
                    self.refresh()
                    return

            # 2. Moving a Singer to an empty Place
            if self.appstate.selected_singer and not self.appstate.selected_singer.locked:
                closest, distance = self.nearest_place(mx, my)
                if closest and distance <= 32:
                    self.appstate.selected_singer.place_id = closest
                    self.appstate.selected_singer = None
                    self.refresh()
                    return

            # 3. Didn't click a Place, deselect
            self.appstate.selected_singer = None
            self.refresh()
            return

        # Desktop
        if e.type == "pointerdown":
            for idx, s in reversed(list(enumerate(self.appstate.singers))):
                sx, sy = self.get_singer_xy(s, idx)
                if math.hypot(mx - sx, my - sy) <= 20:
                    self.appstate.selected_singer = s
                    if not s.locked:
                        self.appstate.dragging_singer = s
                        self.appstate.drag_position = (sx, sy)
                        self.last_move_time = 0.0
                    self.refresh()
                    return

            # Clicked empty background
            self.appstate.selected_singer = None
            self.refresh()

        elif e.type == "pointermove" and self.appstate.dragging_singer:
            # Throttle WebSocket redraws to max ~12 FPS (every 0.08s) so Render never lags
            now = time.monotonic()
            if now - self.last_move_time < 0.08:
                return
            self.last_move_time = now
            self.appstate.drag_position = (mx, my)
            self.stage_view.content = self.build_svg()

        elif e.type == "pointerup" and self.appstate.dragging_singer:
            closest, distance = self.nearest_place(mx, my)
            if closest and distance < 45:
                occupant = next((s for s in self.appstate.singers if s.place_id == closest and s != self.appstate.dragging_singer), None)
                if not occupant:
                    self.appstate.dragging_singer.place_id = closest
                elif not occupant.locked:
                    occupant.place_id, self.appstate.dragging_singer.place_id = self.appstate.dragging_singer.place_id, closest
            else:
                self.appstate.dragging_singer.place_id = None
            self.appstate.dragging_singer = None
            self.refresh()

    async def upload_callback(self):
        uploader = FileUploader()
        await uploader.open_dialog()
        await uploader.dialog

        if not uploader.confirmed:
            return

        if uploader.singers is not None:
            self.appstate.singers = [Singer(**singer) for singer in uploader.singers]
            _temp_places_empty = [s.place_id == None for s in self.appstate.singers]
            if all(_temp_places_empty):
                self.randomise_callback()
            else:
                logger.info("Found places assigned in import, skipping randomisation")

        if uploader.stage_parts is not None:
            stage_parts = []
            for part in uploader.stage_parts:
                clean_dict = part.copy()
                clean_dict["places"] = np.array(clean_dict.get("places"))
                clean_dict.pop("subclass_type")

                match part.get("subclass_type"):
                    case 'ArcStagePart':
                        stage_parts.append(ArcStagePart(**clean_dict))
                    case 'RectStagePart':
                        stage_parts.append(RectStagePart(**clean_dict))
                    case _:
                        pass
            self.appstate.stage_parts = stage_parts

        self.refresh()

    async def stage_editor_callback(self):
        editor = StageEditor(deepcopy(self.stage))
        await editor.open_dialog()
        await editor.dialog

        if editor.result is None:
            return

        self.appstate.stage_parts = deepcopy(editor.result)
        self.refresh()

    def download_singers_callback(self):
        singers = [asdict(s) for s in self.appstate.singers]

        ui.download(json.dumps(singers, indent=2).encode(), "singers.json")

    def download_stage_callback(self):
        stage_parts_flat = deepcopy(self.appstate.stage_parts)
        stage_parts = []
        for part in stage_parts_flat:
            part.places = part.places.tolist()
            stage_part_dict = asdict(part)
            stage_part_dict["subclass_type"] = part.type
            stage_parts.append(stage_part_dict)

        ui.download(json.dumps(stage_parts, indent=2).encode(), "stage.json")

    def select_save_action(self, action: str) -> None:
        self.save_action = action
        self.save_button.set_text(
            "Save singers" if action == "singers" else "Save stage layout"
        )

    def save_selected_callback(self) -> None:
        if self.save_action == "singers":
            self.download_singers_callback()
        else:
            self.download_stage_callback()

    def build_ui(self):
        ui.dark_mode().enable()

        # 1. Header row with download/upload buttons
        with ui.row().classes("w-full items-center justify-center"):
            ui.label("🎶 Choir Stage Planner").classes("text-2xl font-bold")
        with ui.row().classes("w-full items-center justify-center p-2"):
            ui.button("Randomise", color="secondary", on_click=self.randomise_callback)
            ui.button("Edit stage", color="#674079", on_click=self.stage_editor_callback)
            self.save_action = "singers"
            self.save_button = ui.dropdown_button(
                "Save singers",
                split=True,
                auto_close=True,
                on_click=self.save_selected_callback,
            )
            with self.save_button:
                ui.item(
                    "Save singers",
                    on_click=lambda: self.select_save_action("singers"),
                )
                ui.item(
                    "Save stage layout",
                    on_click=lambda: self.select_save_action("stage"),
                )
            ui.button("Load", on_click=self.upload_callback)

        # 2. Stage editor
        self.stage_view = (
            ui.interactive_image(
                source=make_blank_png(self.appstate.stage_w, self.appstate.stage_h),
                on_mouse=self.handle_pointer,
                events=["pointerdown", "pointermove", "pointerup"],
                cross=False,
            )
            .props('draggable="false" ondragstart="return false;" style="width: full; height: auto;"')
            .classes("w-4/5 mx-auto bg-dark border border-gray-700 rounded-lg select-none")
            .on(type="pointer_move", throttle=0.2)
        )
        self.stage_view.content = self.build_svg()

        # 3. Singer settings panel
        @ui.refreshable
        def inspector_panel():

            with ui.card().classes("w-4/5 mx-auto p-4"):
                ui.markdown("## Singer").classes("w-full text-center")
                s = self.appstate.selected_singer

                if s is not None:
                    with ui.row().classes("w-4/5 mx-auto justify-center items-stretch"):
                        ui.markdown(
                            f"#### {VOICE_PRETTY_NAMES.get(s.voice_part)}"
                        ).classes("text-center border border-gray-700 rounded-lg px-4")
                        ui.markdown(
                            f"#### {s.name}"
                        ).classes("text-center border border-gray-700 rounded-lg px-4")
                        ui.button(
                            icon="lock_open" if not s.locked else "lock",
                            color="#a9ddac" if not s.locked else "#e08a6f",
                            on_click=lambda e: (
                                setattr(s, "locked", not s.locked),
                                self.refresh())
                            ).classes("self-stretch text-center border border-gray-700 rounded-lg px-4")
                    ui.checkbox(
                        "Chair",
                        value=s.needs_chair,
                        on_change=lambda e: (
                            setattr(s, "needs_chair", e.value),
                            self.refresh(),
                        ),
                    ).classes("w-full")
                    ui.checkbox(
                        "Hearing Req.",
                        value=s.hearing_req,
                        on_change=lambda e: (
                            setattr(s, "hearing_req", e.value),
                            self.refresh(),
                        ),
                    ).classes("w-full")
                    ui.select(
                        [
                            "None",
                            "Sop1 : Sop2",
                            "Sop2 : Baritone",
                            "Alto1 : Alto2",
                            "Alto1 : Baritone",
                        ],
                        label="Boundary Req.",
                        value=s.boundary_req,
                        on_change=lambda e: setattr(s, "boundary_req", e.value),
                    ).classes("w-full")
                    notes_input = ui.textarea(
                        "Notes",
                        value=s.notes,
                    ).classes("w-full")

                    def commit_notes_on_blur(e):
                        notes = e.args["value"]
                        if notes != s.notes:
                            s.notes = notes
                            self.refresh()

                    notes_input.on(
                        "blur",
                        commit_notes_on_blur,
                        js_handler="(event) => emit({value: event.target.value})",
                    )
                    ui.label(f"Place: {s.place_id or 'Pending'}").classes(
                        "text-sm text-gray-500 mt-2"
                    )
                else:
                    ui.label("Nobody selected").classes(
                        "text-sm text-gray-500 mt-2"
                    )

        self.inspector = inspector_panel
        self.inspector()

        with ui.row().classes("w-4/5 mx-auto justify-center"):
            ui.button(
                "Show icons",
                on_click=lambda e: (
                    setattr(self, "show_icons", not self.show_icons),
                    self.refresh()
                    )
                    )
            ui.button(
                "Show locks",
                on_click=lambda e: (
                    setattr(self, "show_locks", not self.show_locks),
                    self.refresh()
                    )
                    )
            ui.button(
                "Show guides",
                on_click=lambda e: (
                    setattr(self, "show_guides", not self.show_guides),
                    self.refresh()
                    )
                    )