"""Deterministic mirrored landmarks. These exercise the classifier, not the ML model."""
import math
import numpy as np


def point(x, y):
    a = np.full((21, 2), [x, y + 90], dtype=np.float32)
    a[0] = [x, y + 160]
    a[5] = [x, y + 80]
    a[8] = [x, y]
    a[4] = [x + 38, y + 130]
    return a


def pair(name):
    if name == "Crow":
        return [point(625, 340), point(658, 340)]
    assert name == "Dove"
    result = []
    for sign in (-1, 1):
        a = point(635, 300)
        a[9, 0] += 50 * sign
        for j in (8, 12, 16, 20):
            a[j] = [635 + sign * (j - 8) * 12, 240]
        result.append(a)
    return result


def snap():
    a = point(620, 330)
    a[4] = a[12] = [580, 355]
    b = a.copy()
    b[12] = [615, 438]
    return [[a], [b]]


def trace(case="clean", clockwise=False):
    count = {"slow": 120, "sparse": 15}.get(case, 45)
    dt = 1 / (10 if case == "sparse" else 30)
    t = .4
    rng = np.random.default_rng(1512)
    if case == "approach":
        for j in range(9):
            yield t, [point(415 + j * 44, 450 - j * 13)]
            t += dt
    for n in range(count + 1):
        angle = n / count * math.tau * (1 if clockwise else -1)
        if case == "partial":
            angle *= .7
        if case == "backtrack":
            angle = abs(abs(angle) - math.pi)
        x = 640 + 138 * math.cos(angle)
        y = 330 + (100 if case == "wobble" else 138) * math.sin(angle)
        if case == "wobble":
            x, y = np.array([x, y]) + rng.normal(0, 4, 2)
        a = point(x, y)
        hands = [a]
        if case == "thumb":
            a[4] = a[12] + [5, 0]
        if case == "open":
            a[12] = a[16] = a[8] + [30, 0]
        if n == count // 2:
            if case == "missing":
                hands = []
            if case == "pose":
                a[12] = a[8] + [20, 0]
            if case == "extra":
                hands.append(point(910, 320))
            if case == "gap":
                t += .27
            if case == "stale":
                t += .65
        if case == "dropout" and 20 <= n <= 23:
            hands = []
        if case == "lost" and 16 <= n <= 30:
            hands = []
        yield t, hands
        t += dt
