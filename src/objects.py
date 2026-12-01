"""
Defintions of Singer and Stage class, as well as some UI helpers for colours and names
"""

from itertools import count
from dataclasses import dataclass, field
from typing import Iterator, Optional, Tuple, Literal
from uuid import uuid4
import colour
import math

import numpy as np

def colour_variants(hex: str) -> tuple[str]:
    hsl_decomp = colour.hex2hsl(hex)
    
    subdued = (min(a*b, 1) for a,b in zip(hsl_decomp, (1,0.3,0.6)))
    deep = (min(a*b, 1) for a,b in zip(hsl_decomp, (1,2,0.4)))

    return (colour.hsl2hex(subdued), colour.hsl2hex(deep))

MARKER_ICONS = {
    "chair": ("#d8d9e2", "event_seat"),
    "hearing_req": ("#d8d9e2", "hearing"),
    "notes": ("#d8d9e2", "notes"),
}

VOICE_PRETTY_NAMES = {
    "a1": "Alto 1",
    "a2": "Alto 2",
    "b": "Bari.",
    "s2": "Sop. 2",
    "s1": "Sop. 1",
}
VOICE_COLOURS = {
    "a1": "#E69F00",
    "a2": "#56B4E9",
    "b": "#F0E442",
    "s2": "#009E73",
    "s1": "#CC79A7"
}
NONE_COLOUR = "#6b7280"
none_colour_subdued, none_colour_deep = colour_variants(NONE_COLOUR)

PLACE_RADIUS = 14

# build alternate colours from main colour register
voice_colours_subdued = {}
voice_colours_deep = {}

for k,v in VOICE_COLOURS.items():
    result = colour_variants(v)
    voice_colours_subdued[k], voice_colours_deep[k] = result

VoicePart = Literal["a1", "a2", "b", "s2", "s1"]

@dataclass
class Singer:
    id: str
    name: str
    voice_part: VoicePart

    notes: str = None

    place_id: Optional[str] = None

    locked: bool = False

    row_pref: int = None
    boundary_req: str = None

    needs_chair: bool = False
    hearing_req: bool = False

class StagePlaceId(str):
    pass

@dataclass
class StagePart:
    name: str
    places: np.ndarray
    size: tuple[float, float]
    location: tuple[float,float] = (0.0, 0.0)
    rotation: float = 0.0
    fill_order: int = 0

    @property
    def type(self) -> str:
        return self.__class__.__name__

    @property
    def rows(self) -> int:
        return self.places.shape[0]

    @property
    def columns(self) -> int:
        return self.places.shape[1]

    def place_id(self, row: int, column: int) -> StagePlaceId:
        row_letter = chr(ord("A") + self.rows - row - 1)
        return f"{self.name}/{row_letter}{str(column + 1).zfill(2)}"

    def iter_places(self) -> Iterator[Tuple[StagePlaceId, int, int, VoicePart]]:
        for r_idx, row in enumerate(self.places):
            for c_idx, voice_part in enumerate(row):
                if voice_part is not None:
                    yield self.place_id(r_idx, c_idx), r_idx, c_idx, voice_part

    def get_geometry(self):
        raise "Base StagePart class has no geometry."

    def scale_geometry(self, geometry: list[tuple[StagePlaceId, float, float, VoicePart]], show_guides: bool = False):
        def rotate(p: tuple[float,float], theta: float, o: tuple[float, float] = (0,0)):
            return(
                round(o[0] + math.cos(math.radians(theta)) * (p[0] - o[0]) - math.sin(math.radians(theta)) * (p[1] - o[1]), 1),
                round(o[1] + math.sin(math.radians(theta)) * (p[0] - o[0])+ math.cos(math.radians(theta)) * (p[1] - o[1]), 1)
                )

        elements = []
        positions = {}

        min_x = min(x for _, x, _, _ in geometry)
        max_x = max(x for _, x, _, _ in geometry)
        min_y = min(y for _, _, y, _ in geometry)
        max_y = max(y for _, _, y, _ in geometry)

        horizontal_span = max(max_x - min_x, 1)
        vertical_span = max(max_y - min_y, 1)
        scale_x = self.size[0] / horizontal_span
        scale_y = self.size[1] / vertical_span

        for place_id, raw_x, raw_y, voice_part in geometry:
            if voice_part is None:
                continue

            cx, cy = self.location

            if self.columns > 1:
                prop_x = raw_x - min_x
            else:
                prop_x = 0.5
            if self.rows > 1:
                prop_y = raw_y - min_y
            else:
                prop_y = 0.5

            scaled_x = prop_x * scale_x
            scaled_y = prop_y * scale_y
            centred_x = scaled_x - (self.size[0] / 2)
            centred_y = scaled_y  - (self.size[1] / 2)
            rotated_x, rotated_y = rotate((centred_x, centred_y), self.rotation)
            qx, qy = (round(cx + rotated_x, 1), round(cy + rotated_y, 1))

            positions[place_id] = (qx, qy)
            colour = voice_colours_subdued.get(
                voice_part, none_colour_subdued
            )
            elements.append(
                f'<circle cx="{qx}" cy="{qy}" r="{PLACE_RADIUS}" fill="{colour}"/>'
            )

        if show_guides:
            a = rotate((self.location[0] - self.size[0] / 2, self.location[1]), self.rotation, self.location)
            b = rotate((self.location[0] + self.size[0] / 2, self.location[1]), self.rotation, self.location)
            c = rotate((self.location[0], self.location[1] - self.size[1] / 2), self.rotation, self.location)
            d = rotate((self.location[0], self.location[1] + self.size[1] / 2), self.rotation, self.location)

            elements.append(f'<line x1="{a[0]}" y1="{a[1]}" x2="{b[0]}" y2="{b[1]}" stroke="white"/>')
            elements.append(f'<line x1="{c[0]}" y1="{c[1]}" x2="{d[0]}" y2="{d[1]}" stroke="white"/>')
            elements.append(f'<text x="{d[0]}" y="{d[1] + 10}" fill="#fff" font-size="11" text-anchor="middle">{self.name}</text>')

        return elements, positions
            
    def render(self, show_guides: bool = False):
        geometry = self.get_geometry()
        elements, positions = self.scale_geometry(geometry, show_guides)

        output = (elements, positions)
        return output

@dataclass
class ArcStagePart(StagePart):
    radius: float = 0.0
    angle: float = 0.0

    def get_geometry(self):
            row_depth = self.size[1] / self.rows
            half_angle = math.radians(self.angle / 2)
            place_geometry = []

            for r_idx, row in enumerate(self.places): # not iter_places, here, as we want all places for scaling logic
                for c_idx, voice_part in enumerate(row):
                    current_place_id = self.place_id(r_idx, c_idx)
                    current_radius = self.radius + r_idx * row_depth

                    if self.columns > 1:
                        current_angle = (
                            -half_angle
                            + (c_idx / (self.columns - 1)) * 2 * half_angle
                        )
                    else:
                        current_angle = 0

                    place_geometry.append(
                        (
                            current_place_id,
                            current_radius * math.sin(current_angle),
                            -current_radius * math.cos(current_angle),
                            voice_part,
                        )
                    )

            return place_geometry

@dataclass
class RectStagePart(StagePart):
    def get_geometry(self):
            col_width = self.size[0] / self.columns
            row_depth = self.size[1] / self.rows
            place_geometry = []

            for r_idx, row in enumerate(self.places): # not iter_places, here, as we want all places for scaling logic
                for c_idx, voice_part in enumerate(row):
                    current_place_id = self.place_id(r_idx, c_idx)

                    current_x = c_idx * col_width
                    current_y = r_idx * row_depth

                    place_geometry.append(
                        (
                            current_place_id,
                            current_x,
                            current_y,
                            voice_part,
                        )
                    )

            return place_geometry

@dataclass
class Stage:
    parts: list[StagePart]

    def iter_places(self) -> Iterator[Tuple[StagePlaceId, int, int, VoicePart]]:
        for part in self.parts:
            for r_idx, row in enumerate(part.places):
                for c_idx, voice_part in enumerate(row):
                    if voice_part is not None:
                        yield part.place_id(r_idx, c_idx), r_idx, c_idx, voice_part