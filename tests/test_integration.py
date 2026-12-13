"""Integration tests for the unsuffix command.

These run the real plugin against a real temporary beets library and real
audio files, then assert the title changed both in the database and in the
file's tags (read back with mediafile). Unlike the pure-function unit tests in
test_unsuffix.py, these exercise item.write()/item.store() for real, so they
catch integration mistakes such as calling write() with the wrong signature.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
from mediafile import MediaFile

import beets
from beets.library import Item, Library

from beetsplug.unsuffix import UnsuffixPlugin

FIXTURE = Path(__file__).parent / "rsrc" / "silence.mp3"

# Each album: (album, albumartist, year, tracks) where a track is
# (slug, initial_title, expected_title_after_unsuffix, track_number).
LIBRARY_SPEC = [
    (
        "Abbey Road (2019 mix)",
        "The Beatles",
        2019,
        [
            ("come_together", "Come Together (2019 mix)", "Come Together", 1),
            ("something", "Something (2019 mix)", "Something", 2),
            (
                "she_heavy",
                "I Want You (She's So Heavy) (2019 mix)",
                "I Want You (She's So Heavy)",
                3,
            ),
            ("sun_king", "Sun King (2019 mix) (2019 mix)", "Sun King", 4),
            (
                "maxwell",
                "Maxwell's Silver Hammer (Live) (2019 mix)",
                "Maxwell's Silver Hammer (Live)",
                5,
            ),
            ("hey_jude", "Hey Jude", "Hey Jude", 6),
        ],
    ),
    (
        "Let It Be",
        "The Beatles",
        2021,
        [
            ("get_back", "Get Back", "Get Back", 1),
            ("let_it_be", "Let It Be (2021 mix)", "Let It Be (2021 mix)", 2),
        ],
    ),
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


def _seed_track(media, slug, title, album, albumartist, year, track):
    path = media / f"{slug}.mp3"
    shutil.copy(FIXTURE, path)
    mf = MediaFile(str(path))
    mf.title = title
    mf.album = album
    mf.albumartist = albumartist
    mf.artist = albumartist
    mf.year = year
    mf.track = track
    mf.save()
    return Item.from_path(str(path))


def _build_library(lib, media):
    records = []
    for album, albumartist, year, tracks in LIBRARY_SPEC:
        seeded = [
            _seed_track(media, slug, title, album, albumartist, year, track)
            for slug, title, _expected, track in tracks
        ]
        lib.add_album(seeded)
        for (slug, title, expected, _track), item in zip(tracks, seeded):
            records.append(
                {
                    "slug": slug,
                    "id": item.id,
                    "path": media / f"{slug}.mp3",
                    "initial": title,
                    "expected": expected,
                }
            )
    return records


def _run(lib, dry_run):
    plugin = UnsuffixPlugin()
    plugin.unsuffix_command(lib, SimpleNamespace(dry_run=dry_run), [])


def _reopen():
    config = beets.config
    return Library(config["library"].as_path(), config["directory"].as_path())


def test_real_run_updates_database_and_file_tags(beets_env, capsys):
    lib, media = beets_env
    records = _build_library(lib, media)

    _run(lib, dry_run=False)

    out = capsys.readouterr().out
    assert "5 track title(s) updated" in out

    fresh = _reopen()
    try:
        for record in records:
            db_title = fresh.get_item(record["id"]).title
            disk_title = MediaFile(str(record["path"])).title
            assert db_title == record["expected"], (
                f"DB title {record['slug']!r}: {db_title!r} != {record['expected']!r}"
            )
            assert disk_title == record["expected"], (
                f"file title {record['slug']!r}: {disk_title!r} != {record['expected']!r}"
            )
    finally:
        fresh._close()


def test_dry_run_leaves_everything_untouched(beets_env):
    lib, media = beets_env
    records = _build_library(lib, media)

    _run(lib, dry_run=True)

    fresh = _reopen()
    try:
        for record in records:
            assert fresh.get_item(record["id"]).title == record["initial"]
            assert MediaFile(str(record["path"])).title == record["initial"]
    finally:
        fresh._close()


def test_second_run_is_idempotent(beets_env):
    lib, media = beets_env
    records = _build_library(lib, media)

    _run(lib, dry_run=False)
    _run(lib, dry_run=False)

    fresh = _reopen()
    try:
        for record in records:
            assert fresh.get_item(record["id"]).title == record["expected"]
            assert MediaFile(str(record["path"])).title == record["expected"]
    finally:
        fresh._close()


def test_failed_write_is_counted_separately(beets_env, capsys):
    lib, media = beets_env
    records = _build_library(lib, media)
    victim = next(record for record in records if record["slug"] == "come_together")
    os.remove(victim["path"])

    _run(lib, dry_run=False)

    out = capsys.readouterr().out
    assert "4 track title(s) updated, 1 failed" in out
    assert "Come Together (2019 mix) ->" not in out

    fresh = _reopen()
    try:
        by_slug = {record["slug"]: record for record in records}
        assert (
            fresh.get_item(by_slug["come_together"]["id"]).title
            == "Come Together (2019 mix)"
        )
        assert fresh.get_item(by_slug["something"]["id"]).title == "Something"
    finally:
        fresh._close()
