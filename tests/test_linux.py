"""Linux support: where the library is kept, and what the packaged app passes
on to the programs it starts."""
import os
import sys
from pathlib import Path

import pytest

import config
import main


@pytest.fixture
def linux_home(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    return tmp_path


def test_linux_uses_local_share(linux_home):
    assert config.find_data_dir() == linux_home / ".local" / "share" / "LibraryOfYore"


def test_linux_follows_xdg_data_home(linux_home, monkeypatch):
    custom = linux_home / "custom"
    monkeypatch.setenv("XDG_DATA_HOME", str(custom))
    assert config.find_data_dir() == custom / "LibraryOfYore"


def test_linux_ignores_relative_xdg_data_home(linux_home, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", "relative/folder")
    assert config.find_data_dir() == linux_home / ".local" / "share" / "LibraryOfYore"


def test_linux_keeps_using_an_existing_old_library(linux_home):
    old_dir = linux_home / "AppData" / "Local" / "LibraryOfYore"
    old_dir.mkdir(parents=True)
    (old_dir / "library.json").write_text("{}", encoding="utf-8")
    assert config.find_data_dir() == old_dir


def test_windows_folder_is_unchanged(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert config.find_data_dir() == tmp_path / "LibraryOfYore"


def test_packaged_app_drops_its_library_path(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("LD_LIBRARY_PATH", "/tmp/_MEI123")
    monkeypatch.delenv("LD_LIBRARY_PATH_ORIG", raising=False)
    main.restore_library_path()
    assert "LD_LIBRARY_PATH" not in os.environ


def test_packaged_app_restores_the_users_library_path(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("LD_LIBRARY_PATH", "/tmp/_MEI123")
    monkeypatch.setenv("LD_LIBRARY_PATH_ORIG", "/opt/mine")
    main.restore_library_path()
    assert os.environ["LD_LIBRARY_PATH"] == "/opt/mine"


def test_running_from_source_leaves_the_library_path_alone(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.setenv("LD_LIBRARY_PATH", "/opt/mine")
    main.restore_library_path()
    assert os.environ["LD_LIBRARY_PATH"] == "/opt/mine"
