"""Short rolling measurements. No frames or hand data."""
from collections import deque, Counter
import math


class Rate:
    def __init__(self):
        self.stamps = deque(maxlen=120)

    def tick(self, stamp):
        self.stamps.append(stamp)

    def fps(self, now):
        samples = self.stamps
        while samples and samples[0] < now-2:
            samples.popleft()
        if len(samples) < 2 or now-samples[-1] > .5:
            return 0.
        return round((len(samples)-1)/max(.001, samples[-1]-samples[0]), 1)


class Health:
    def __init__(self):
        self.inference, self.animation, self.output = Rate(), Rate(), Rate()
        self.age_ms = self.inference_ms = self.draw_ms = 0
        self.latencies = deque(maxlen=500)
        self.started = None
        self.render_times = deque(maxlen=60)
        self.remote = False
        self.sent = 0
        self.failures = 0
        self.recognized = 0
        self.stale = 0
        self.peak_gap = 0
        self.last_sent = None
        self.counts = Counter()
        self.first_sent = None
        self.animation_time = 0.
        self.frames = 0
        self.last_render = None

    def rendered(self, now, elapsed, renderer):
        self.draw_ms = round(elapsed*1000, 1)
        self.animation.tick(now)
        if self.last_render is not None:
            self.frames += 1
            self.animation_time += max(0.,now-self.last_render)
        self.last_render=now
        if self.started is not None:
            self.latencies.append(round(1000*(now-self.started), 1))
            self.started = None
        self.render_times.append(elapsed)
        if sum(x > .028 for x in self.render_times) >= 6:
            renderer.light = True
        elif len(self.render_times) >= 45 and max(list(self.render_times)[-45:]) < .024:
            renderer.light = False

    def delivered(self, now):
        if self.first_sent is None:
            self.first_sent=now
        if self.last_sent is not None:
            self.peak_gap = max(self.peak_gap, round(1000*(now-self.last_sent)))
        self.last_sent = now
        self.sent += 1
        self.output.tick(now)

    def snapshot(self, now):
        return dict(hand_fps=self.inference.fps(now), animation_fps=self.animation.fps(now),
                    output_fps=self.output.fps(now), age_ms=self.age_ms, hand_ms=self.inference_ms,
                    render_ms=self.draw_ms, latency_ms=self.latencies[-1] if self.latencies else None,
                    p95_ms=sorted(self.latencies)[math.ceil(len(self.latencies)*.95)-1] if self.latencies else None,
                    sent=self.sent, failures=self.failures, remote=self.remote, peak_gap_ms=self.peak_gap,
                    effects=dict(self.counts),duration_s=round(now-self.first_sent,1) if self.first_sent else 0,
                    average_animation_fps=round(self.frames/self.animation_time,2) if self.animation_time else 0,
                    recognized=self.recognized,stale_hand_results=self.stale)
