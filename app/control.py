"""Pure visibility / control state. Raw frames never participate in transitions here."""
from dataclasses import dataclass, field

EFFECTS = ("Crow", "Dove", "Portal", "Particles")
DURATION = dict(Crow=4.8, Dove=4.4, Portal=3.1, Particles=3.0)
MODES = ("Normal", "Gesture", "Manual")
SESSION = 3600.0

@dataclass
class Session:
    mode: str = "Normal"
    enabled: set = field(default_factory=lambda: set(EFFECTS))
    phase: str = "Live"
    active: str = ""
    start: float = 0.0
    deadline: float = 0.0
    reminder: bool = False
    epoch: int = 0
    panel: bool = True
    watching: bool = False
    paused: bool = False
    snap_return: bool = True

    @property
    def busy(self):
        return self.phase in ("Exiting", "Returning")

    @property
    def hidden(self):
        return self.phase == "Hidden"

    def arm(self, mode, enabled, now, watch=False):
        if mode not in MODES or set(enabled).difference(EFFECTS):
            raise ValueError("Unknown camera mode or effect")
        if mode != "Normal" and not enabled:
            raise ValueError("Select at least one effect")
        keep_pause=self.paused and self.mode==mode=="Gesture" and self.deadline>now
        if mode == "Normal":
            self.reset()
        elif mode == "Gesture" and (self.mode != mode or self.deadline <= now):
            self.deadline = now + SESSION
            self.reminder = False
        elif mode != "Gesture":
            self.deadline = 0.0
        self.mode, self.enabled = mode, set(enabled)
        self.paused = keep_pause
        self.watching = watch and self.panel and mode != "Normal"
        self.epoch += 1

    def reset(self):
        self.mode, self.phase, self.active = "Normal", "Live", ""
        self.deadline = 0
        self.reminder = False
        self.watching = False
        self.paused = False
        self.epoch += 1

    def extend(self, now):
        if self.mode == "Gesture" and self.deadline > now:
            self.deadline += SESSION
            self.reminder = False
            return True
        return False

    def tick(self, now):
        event = ""
        if self.mode == "Gesture":
            if now >= self.deadline:
                # Expiry never reveals a hidden person or cancels a committed exit.
                self.mode = "Normal"
                self.watching = False
                self.paused = False
                self.deadline = 0
                self.epoch += 1
                event = "Expired"
            elif not self.reminder and now >= self.deadline - 300:
                self.reminder = True
                event = "Reminder"
        if self.busy and now - self.start >= DURATION[self.active]:
            if self.phase == "Exiting":
                self.phase = "Hidden"
            else:
                self.phase, self.active = "Live", ""
            self.epoch += 1
        return event

    @property
    def tracking_enabled(self):
        return self.mode == "Gesture" and not self.paused

    def listening(self):
        if not self.tracking_enabled or self.busy:
            return set()
        if not self.hidden:
            return set(self.enabled)
        # The Particles switch controls exits. Snap-to-return is independent.
        return {self.active, "Particles"} if self.snap_return else {self.active}

    def permits(self, name, origin, now):
        if self.busy or name not in EFFECTS:
            return False
        if self.hidden and name != self.active and origin != "gesture":
            return False
        if origin == "return":
            return self.hidden
        if origin == "manual":
            return self.mode == "Manual" and name in self.enabled
        return origin == "gesture" and now < self.deadline and name in self.listening()

    def begin(self, name, origin, now):
        if not self.permits(name, origin, now):
            return False
        if self.hidden:
            self.phase = "Returning"
        else:
            self.phase, self.active = "Exiting", name
        self.start = now
        self.epoch += 1
        return True

    def progress(self, now):
        t = min(1., max(0., (now - self.start) / DURATION[self.active]))
        return 1 - t if self.phase == "Returning" else t
