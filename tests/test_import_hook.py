"""Integration tests for the optional import hook (unsuffix.auto).

These instantiate the plugin the way beets does when a plugin is loaded,
fire the real ``album_imported`` event against a real temporary library and
real audio files, then assert the titles changed both in the database and in
the file's tags (read back with mediafile). This exercises the same
item.write()/item.store() path as the standalone command.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from mediafile import MediaFile

import beets
from beets import plugins
from beets.library import Item, Library

from beetsplug.unsuffix import UnsuffixPlugin

FIXTURE = Path(__file__).parent / "rsrc" / "silence.mp3"

ALBUM = "Abbey Road (2019 mix)"
PLAIN_ALBUM = "Let It Be"
ALBUMARTIST = "The Beatles"
YEAR = 2019

TRACKS = [
    ("come_together", "Come Together (2019 mix)", "Come Together", 1),
    ("something", "Something (2019 mix)", "Something", 2),
    ("hey_jude", "Hey Jude", "Hey Jude", 3),
]


@pytest.fixture
def beets_env(tmp_path, monkeypatch):
    monkeypatch.setenv("BEETSDIR", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    config = beets.config
    config.sources = []
    config.read(user=False, defaults=True)
    media = tmp_path / "media"
    media.mkdir()
    config["directory"] = str(media)
    config["library"] = str(tmp_path / "library.db")
    lib = Library(config["library"].as_path(), config["directory"].as_path())
    yield lib, media
    lib._close()
    config.clear()


def _seed_track(media, slug, title, track, album=ALBUM):
    path = media / f"{slug}.mp3"
    shutil.copy(FIXTURE, path)
    mf = MediaFile(str(path))
    mf.title = title
    mf.album = album
    mf.albumartist = ALBUMARTIST
    mf.artist = ALBUMARTIST
    mf.year = YEAR
    mf.track = track
    mf.save()
    return Item.from_path(str(path))


def _build_album(lib, media, album=ALBUM, tracks=TRACKS):
    seeded = [
        _seed_track(media, slug, title, track, album)
        for slug, title, _expected, track in tracks
    ]
    return lib.add_album(seeded)


def _reopen():
    config = beets.config
    return Library(config["library"].as_path(), config["directory"].as_path())


@pytest.fixture
def import_hook(beets_env):
    lib, media = beets_env
    beets.config["unsuffix"]["auto"] = True
    beets.config["import"]["write"] = True
    before = list(UnsuffixPlugin.listeners["album_imported"])
    plugin = UnsuffixPlugin()
    try:
        yield lib, media, plugin
    finally:
        UnsuffixPlugin.listeners["album_imported"][:] = before


def test_auto_defaults_to_off(beets_env):
    before = len(UnsuffixPlugin.listeners["album_imported"])
    plugin = UnsuffixPlugin()
    assert plugin.config["auto"].get(bool) is False
    assert len(UnsuffixPlugin.listeners["album_imported"]) == before


def test_auto_on_registers_the_listener(beets_env):
    beets.config["unsuffix"]["auto"] = True
    before = list(UnsuffixPlugin.listeners["album_imported"])
    try:
        UnsuffixPlugin()
        assert (
            len(UnsuffixPlugin.listeners["album_imported"]) == len(before) + 1
        )
    finally:
        UnsuffixPlugin.listeners["album_imported"][:] = before


def test_import_event_strips_duplicated_titles(import_hook):
    lib, media, plugin = import_hook
    album = _build_album(lib, media)

    plugins.send("album_imported", lib=lib, album=album)

    assert MediaFile(str(media / "come_together.mp3")).title == "Come Together"
    assert MediaFile(str(media / "something.mp3")).title == "Something"
    assert MediaFile(str(media / "hey_jude.mp3")).title == "Hey Jude"

    fresh = _reopen()
    try:
        assert {item.title for item in fresh.items()} == {
            "Come Together",
            "Something",
            "Hey Jude",
        }
    finally:
        fresh._close()


def test_import_event_is_idempotent(import_hook):
    lib, media, plugin = import_hook
    album = _build_album(lib, media)

    plugins.send("album_imported", lib=lib, album=album)
    plugins.send("album_imported", lib=lib, album=album)

    fresh = _reopen()
    try:
        assert {item.title for item in fresh.items()} == {
            "Come Together",
            "Something",
            "Hey Jude",
        }
        assert MediaFile(str(media / "come_together.mp3")).title == "Come Together"
    finally:
        fresh._close()


def test_import_event_respects_nowrite(import_hook):
    lib, media, plugin = import_hook
    beets.config["import"]["write"] = False
    album = _build_album(lib, media)

    plugins.send("album_imported", lib=lib, album=album)

    fresh = _reopen()
    try:
        assert {item.title for item in fresh.items()} == {
            "Come Together (2019 mix)",
            "Something (2019 mix)",
            "Hey Jude",
        }
        assert MediaFile(str(media / "come_together.mp3")).title == (
            "Come Together (2019 mix)"
        )
    finally:
        fresh._close()


def test_import_event_leaves_other_albums_alone(import_hook):
    lib, media, plugin = import_hook
    plain = _build_album(
        lib,
        media,
        album=PLAIN_ALBUM,
        tracks=[("get_back", "Get Back", "Get Back", 1)],
    )

    plugins.send("album_imported", lib=lib, album=plain)

    assert MediaFile(str(media / "get_back.mp3")).title == "Get Back"
    fresh = _reopen()
    try:
        assert [item.title for item in plain.items()] == ["Get Back"]
    finally:
        fresh._close()