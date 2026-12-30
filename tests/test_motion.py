# SPDX-License-Identifier: GPL-3.0-or-later

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/startup/bl_app_templates_system"))
from Andromeda_Prisma.performance.motion import FACE, SPEC, MotionError, decode, live_link


def frame(t=0):
    return dict(t=t, f=[0] * 52, h=[0] * 3, b={"Hand.L": [0, 1, 0]})


def payload(first, second=None):
    return json.dumps(
        dict(format=SPEC["format"], fps=24, duration=2, frames=[first, second or frame(2)])
    ).encode()


def test_roundtrip():
    assert decode(payload(frame()))["frames"][0] == frame()


@pytest.mark.parametrize(
    "update",
    [
        {"t": -1},
        {"t": 2},
        {"t": False},
        {"t": float("nan")},
        {"f": [1.01] * 52},
        {"f": [0] * 51},
        {"f": [False] * 52},
        {"h": [float("inf")] * 3},
        {"h": None},
        {"b": {"Hand.R": [0, 2, 0]}},
        {"b": {"foo": [1, 0, 0]}},
        {"b": {"Spine": [0, 0, 0]}},
        {"b": []},
        {"other": 0},
    ],
)
def test_reject_update(update):
    with pytest.raises(MotionError):
        decode(payload(frame() | update))


@pytest.mark.parametrize(
    "text",
    [
        b"",
        b'{"x":"a","x":true}',
        b"\x99",
        b"Timecode,JawOpen\n00:00:00:00,0\n00:00:02:00,nan",
        b"Timecode,JawOpen\n00:00:00:00,0\n00:00:00:00,0",
        b"Timecode,Unknown\n00:00:00:00,0",
        b"Timecode,JawOpen\n00:00:00:00,0\n00:02:01:00,1",
    ],
)
def test_bad_text(text):
    with pytest.raises(MotionError):
        decode(text)


def test_wall_clock_midnight():
    csv = "Timecode,JawOpen,HeadYaw,EyeBlinkLeft\n23:59:59:29.000,0,0,0\n00:00:00:00.000,0.3,-.5,.9"
    take = live_link(csv, 30)
    assert take["duration"] == pytest.approx(1 / 30, abs=1e-6)
    second = take["frames"][1]
    assert second["h"] == [-0.5, 0, 0]
    assert second["f"][FACE.index("EyeBlinkLeft")] == 0.9
    assert second["f"][FACE.index("EyeBlinkRight")] == 0
