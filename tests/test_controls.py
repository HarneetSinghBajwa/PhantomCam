import pytest
from app.control import Session,EFFECTS,DURATION
from app.desktop import Hotkeys,DEFAULTS

@pytest.mark.parametrize("effect",EFFECTS)
def test_opt_in(effect):
    s=Session(panel=False)
    assert not s.begin(effect,"gesture",0)
    assert not s.begin(effect,"manual",0)
    s.arm("Manual",{effect},1)
    assert not s.begin(effect,"gesture",2)
    assert s.begin(effect,"manual",3)
    assert not s.begin(effect,"manual",4)
    s.tick(10)
    assert s.hidden
    assert s.begin(effect,"return",11)
    assert s.progress(11)==1
    s.tick(18)
    assert s.phase=="Live" and not s.active

def test_quiet_on_launch_and_open_menu():
    s=Session()
    assert s.mode=="Normal" and not s.listening()
    s.arm("Gesture",{"Portal"},0)
    assert s.listening()=={"Portal"}
    s.panel=False
    assert s.listening()=={"Portal"}
    assert not s.begin("Crow","gesture",0)
    assert not s.begin("Portal","manual",0)
    assert s.begin("Portal","gesture",0)
    assert not s.listening()
    s.tick(4)
    assert s.hidden and s.listening()=={"Portal", "Particles"}
    assert not s.begin("Crow","gesture",5)

@pytest.mark.parametrize("name", EFFECTS)
def test_snap_return_uses_original_effect_and_obeys_pause(name):
    s = Session(panel=False)
    s.arm("Gesture", {name}, 0)
    assert ("Particles" in s.listening()) == (name=="Particles")
    assert s.begin(name, "gesture", 1)
    assert not s.begin("Particles", "gesture", 2)
    s.tick(6)
    s.panel=True
    assert s.listening()
    s.paused=True
    assert not s.begin("Particles", "gesture", 7)
    s.panel=False
    assert not s.listening()
    s.paused=False
    s.snap_return=False
    assert s.listening()=={name}
    s.snap_return=True
    assert s.begin("Particles","gesture",8)
    assert s.phase=="Returning" and s.active==name

def test_session():
    s=Session(panel=False)
    s.arm("Gesture",EFFECTS,11)
    assert s.deadline==3611
    assert not s.tick(3310.999)
    assert s.tick(3311)=="Reminder"
    assert not s.tick(3312)
    assert s.extend(3313)
    assert s.deadline==7211
    s.arm("Gesture",{"Portal"},3500)
    assert s.deadline==7211
    assert s.tick(6911)=="Reminder"
    assert s.tick(7211)=="Expired"
    assert not s.extend(7212)
    assert s.mode=="Normal" and s.phase=="Live"

@pytest.mark.parametrize("when",["hidden","exit","return"])
def test_expiry(when):
    s=Session(panel=False)
    s.arm("Gesture",EFFECTS,0)
    s.begin("Dove","gesture",3599 if when=="exit" else 3590)
    s.tick(3599)
    if when=="return":
        s.begin("Dove","gesture",3599.5)
    assert s.tick(3600)=="Expired"
    assert not s.listening() and not s.begin("Dove","gesture",3600)
    s.tick(3606)
    if when!="return":
        assert s.hidden
        if when=="exit":
            s.arm("Gesture",EFFECTS,3610)
            assert s.listening()=={"Dove", "Particles"}
            assert s.begin("Dove","gesture",3611)
        else:
            assert s.begin("Dove","return",3611)
        s.tick(3620)
    assert s.phase=="Live"

@pytest.mark.parametrize("at",[0,2,6,9])
def test_emergency(at):
    s=Session(panel=False)
    s.arm("Gesture",EFFECTS,10)
    s.begin("Crow","gesture",10)
    s.tick(10+at)
    if at>7:
        s.begin("Crow","return",10+at)
    s.reset()
    assert not s.deadline and s.phase=="Live" and not s.listening()

def test_shortcuts():
    assert len(set(Hotkeys.parse(k) for k in DEFAULTS.values()))==8
    for bad in ("Z","Shift+1","Ctrl+Alt+Shift+F1","Ctrl+Alt+4, Ctrl+Alt+2"):
        with pytest.raises(ValueError):
            Hotkeys.parse(bad)

def test_watch_is_explicit_and_expires():
    s = Session()
    s.arm("Gesture", {"Portal"}, 10, watch=True)
    assert s.panel and s.listening() == {"Portal"}
    assert s.tick(3611) == "Expired"
    assert not s.listening() and not s.watching
    s.arm("Gesture", {"Portal"}, 4000)
    assert not s.watching and s.listening()=={"Portal"}
    s.arm("Gesture", {"Portal"}, 4100, watch=True)
    s.reset()
    assert not s.watching and not s.listening()
