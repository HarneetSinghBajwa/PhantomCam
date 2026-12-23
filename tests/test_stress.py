"""Seeded synthetic probes at the measured camera cadence, not accuracy estimates."""
import math
import numpy as np

from app.control import EFFECTS
from app.gestures import Gestures
from tests.landmarks import point


def replay(rng, case, clockwise):
    g = Gestures()
    for i in range(8):
        g.update([], .1*i-.4, EFFECTS)
    count = int(rng.integers(14, 36))
    radius = rng.uniform(98, 163)
    aspect = rng.uniform(.70, 1.24)
    offset = rng.uniform(0, math.tau)
    drop = int(rng.integers(3, count-2))
    actions = []
    for i in range(count+1):
        phi = math.tau*i/count*(1 if clockwise else -1)
        angle = offset+phi
        if case == "partial":
            angle = offset+phi*.75
        if case == "doubleback":
            angle = offset+abs(abs(phi)-math.pi)
        x, y = np.cos(angle), np.sin(angle)*aspect
        if case == "figure8":
            y = np.sin(2*angle)
        if case == "zigzag":
            x, y = i/count*2-1, np.sin(3*angle)
        if case == "line":
            y = x
        if case == "scratch":
            x, y = rng.normal(0, .50, 2)
        if case == "thin":
            y *= .24
        px, py = np.array([640+radius*x, 330+radius*y])+rng.normal(0, 5, 2)
        result = g.update([] if i==drop else [point(px, py)], .4+i/10, EFFECTS, clockwise)
        if result.name:
            actions.append(result.name)
    return actions


def test_ten_fps_with_jitter_and_dropped_observation():
    rng = np.random.default_rng(20261215)
    cases = ("circle", "partial", "figure8", "zigzag", "line", "scratch", "thin", "doubleback")
    for case in cases:
        for n in range(60):
            actions = replay(rng, case, bool(n%2))
            assert actions == (["Portal"] if case == "circle" else []), (case, n)
