"""Local packaging and preference checks. All writes stay under pytest's temporary folder."""
from pathlib import Path
import json

import pytest

import package
from app import desktop, preflight


def test_settings_cannot_replace_readable_profile_with_oversized_data(monkeypatch, tmp_path):
    monkeypatch.setattr(desktop, "PROFILE", tmp_path)
    desktop.save({"updates": False, "profile": "Deliberate"})
    with pytest.raises(OSError):
        desktop.save({"formats": {str(i) + "x"*480: "auto" for i in range(300)}})
    assert desktop.preferences(tmp_path) == {"updates": False, "profile": "Deliberate"}


def test_settings_do_not_overwrite_unrelated_temp(monkeypatch, tmp_path):
    monkeypatch.setattr(desktop, "PROFILE", tmp_path)
    other = tmp_path/"settings.tmp"
    other.write_bytes(b"other write")
    desktop.save({"updates": False})
    assert other.read_bytes() == b"other write"
    assert desktop.preferences(tmp_path) == {"updates": False}


def test_interrupted_preference_save_keeps_last_good_copy(monkeypatch, tmp_path):
    monkeypatch.setattr(desktop, "PROFILE", tmp_path)
    desktop.save({"updates": False})
    def fail(*args):
        raise PermissionError
    monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises(OSError):
        desktop.save({"updates": True})
    assert desktop.preferences(tmp_path) == {"updates": False}
    assert {p.name for p in tmp_path.iterdir()} == {"settings.json"}


def test_offline_check_rejects_incomplete_shader(monkeypatch, tmp_path):
    monkeypatch.setattr(preflight, "BASE", tmp_path)
    (tmp_path/"assets").mkdir()
    (tmp_path/"assets"/"composite.glsl").write_bytes(b"")
    assert preflight.verify() == 3


@pytest.mark.parametrize("case", ["unchanged", "added", "missing", "edited", "old", "duplicate", "lock"])
def test_installer_requires_audited_payload(monkeypatch, tmp_path, case):
    # Keep this fixture free of executables. The compiler must never run.
    folder = tmp_path/"payload"
    monkeypatch.setattr(package, "APP", folder)
    monkeypatch.setattr(package, "RELEASE", tmp_path)
    (folder/"_internal"/"licenses").mkdir(parents=True)
    lock = folder/"_internal"/"licenses"/"requirements-lock.txt"
    lock.write_bytes((package.ROOT/"requirements-lock.txt").read_bytes())
    item = folder/"example"
    item.write_bytes(b"reviewed")
    if case == "lock":
        lock.write_bytes(b"older lock")
    records = [dict(path=p.relative_to(folder).as_posix(), size=p.stat().st_size,
                    sha256=package.digest(p)) for p in (item, lock)]
    if case == "duplicate":
        records.append(records[0])
    manifest = dict(version="old" if case=="old" else package.BUILD, windows=package.WIN,
                    payload=records)
    (tmp_path/f"{package.STEM}-inventory.json").write_text(json.dumps(manifest))
    if case == "added":
        (folder/"extra").touch()
    elif case == "missing":
        item.unlink()
    elif case == "edited":
        item.write_bytes(b"modified")
    if case == "unchanged":
        package.verify_payload()
    else:
        with pytest.raises(RuntimeError):
            package.verify_payload()
