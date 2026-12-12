from types import SimpleNamespace

import pytest

from beetsplug.unsuffix import (
    UnsuffixPlugin,
    album_suffix,
    normalize_for_comparison,
    strip_trailing_matches,
    trailing_group_span,
)


def strip(title, suffix):
    return strip_trailing_matches(title, suffix)


class TestAlbumSuffix:
    def test_extracts_trailing_group(self):
        assert album_suffix("Abbey Road (2019 Mix)") == "2019 Mix"

    def test_no_suffix_returns_none(self):
        assert album_suffix("Abbey Road") is None

    def test_parenthetical_not_at_end_is_not_a_suffix(self):
        assert album_suffix("(Deluxe) Abbey Road") is None

    def test_unbalanced_trailing_paren_returns_none(self):
        assert album_suffix("Abbey Road (2019 Mix") is None

    def test_bracket_group_alone_is_not_a_suffix(self):
        assert album_suffix("Abbey Road [Deluxe Edition]") is None

    def test_nested_group_counts_as_one_suffix(self):
        assert album_suffix("Box Set (The Complete (Deluxe))") == "The Complete (Deluxe)"

    def test_trailing_whitespace_is_ignored(self):
        assert album_suffix("Abbey Road (2019 Mix)  ") == "2019 Mix"


class TestTrailingGroupSpan:
    def test_finds_last_group(self):
        text = "Song (Live) (Remix)"
        span = trailing_group_span(text)
        assert text[span[0] : span[1]] == "(Remix)"
        assert span[1] == len(text)

    def test_no_closing_paren_returns_none(self):
        assert trailing_group_span("Song (Remix") is None

    def test_unbalanced_earlier_close_does_not_break_scan(self):
        text = "Weird) Title (Remix)"
        span = trailing_group_span(text)
        assert text[span[0] : span[1]] == "(Remix)"
        assert span[1] == len(text)


class TestNormalize:
    def test_case_and_whitespace_collapse(self):
        assert normalize_for_comparison("  2019   MIX ") == "2019 mix"


class TestStripTrailingMatches:
    SUFFIX = "2019 mix"

    def test_exact_match_is_stripped(self):
        assert strip("Come Together (2019 Mix)", self.SUFFIX) == "Come Together"

    def test_case_insensitive_match(self):
        assert strip("Come Together (2019 MIX)", self.SUFFIX) == "Come Together"

    def test_internal_whitespace_normalized_in_match(self):
        assert strip("Come Together (2019   Mix)", self.SUFFIX) == "Come Together"

    def test_non_matching_suffix_preserved(self):
        title = "Come Together (Live at the BBC)"
        assert strip(title, self.SUFFIX) == title

    def test_feat_parenthetical_preserved_when_trailing(self):
        title = "Hey Jude (feat. Someone)"
        assert strip(title, self.SUFFIX) == title

    def test_feat_parenthetical_preserved_when_non_trailing(self):
        assert (
            strip("Hey Jude (feat. Someone) (2019 Mix)", self.SUFFIX)
            == "Hey Jude (feat. Someone)"
        )

    def test_doubled_suffix_stripped_entirely(self):
        assert strip("Song (2019 Mix) (2019 Mix)", self.SUFFIX) == "Song"

    def test_tripled_suffix_stripped_entirely(self):
        assert strip("Song (2019 Mix) (2019 Mix) (2019 Mix)", self.SUFFIX) == "Song"

    def test_no_space_between_doubled_groups(self):
        assert strip("Song(2019 Mix)(2019 Mix)", self.SUFFIX) == "Song"

    def test_earlier_parentheticals_untouched(self):
        assert (
            strip("Song (Live) (Bonus Track) (2019 Mix)", self.SUFFIX)
            == "Song (Live) (Bonus Track)"
        )

    def test_nested_suffix_group_stripped(self):
        suffix = "The Complete (Deluxe)"
        assert strip("Song (The Complete (Deluxe))", suffix) == "Song"

    def test_near_miss_of_nested_suffix_preserved(self):
        assert strip("Song (Complete)", "The Complete (Deluxe)") == "Song (Complete)"

    def test_idempotent_second_pass_changes_nothing(self):
        once = strip("Song (2019 Mix) (2019 Mix)", self.SUFFIX)
        assert strip(once, self.SUFFIX) == once == "Song"

    def test_never_produces_empty_title(self):
        assert strip("(2019 Mix)", self.SUFFIX) == "(2019 Mix)"

    def test_trailing_double_whitespace_tidied(self):
        assert strip("Song   (2019 Mix)", self.SUFFIX) == "Song"

    def test_unmatched_track_paren_untouched(self):
        assert strip("Song (2019 Mix", self.SUFFIX) == "Song (2019 Mix"

    def test_trailing_bracket_group_blocks_match(self):
        title = "Song (2019 Mix) [Bonus]"
        assert strip(title, self.SUFFIX) == title

    def test_title_without_any_paren_untouched(self):
        assert strip("Song", self.SUFFIX) == "Song"


class FakeItem:
    def __init__(self, title):
        self.title = title
        self.store_called = False
        self.write_called = False

    def store(self):
        self.store_called = True

    def write(self, tags=None):
        assert tags is True
        self.write_called = True


class FakeAlbum:
    def __init__(self, album, items):
        self.album = album
        self._items = items

    def items(self):
        return iter(self._items)


class FakeLib:
    def __init__(self, albums):
        self._albums = albums

    def albums(self, args=None):
        assert not args
        return iter(self._albums)


def run_command(capsys, dry_run, albums):
    plugin = UnsuffixPlugin()
    opts = SimpleNamespace(dry_run=dry_run)
    plugin.unsuffix_command(FakeLib(albums), opts, [])
    return capsys.readouterr().out


@pytest.fixture
def plugin():
    return UnsuffixPlugin()


class TestCommand:
    def test_registers_unsuffix_subcommand(self, plugin):
        cmds = plugin.commands()
        assert len(cmds) == 1
        assert cmds[0].name == "unsuffix"

    def test_dry_run_option_parses(self, plugin):
        cmd = plugin.commands()[0]
        opts, _ = cmd.parse_args(["--dry-run"])
        assert opts.dry_run is True
        opts, _ = cmd.parse_args([])
        assert opts.dry_run is False

    def test_dry_run_reports_but_writes_nothing(self, capsys):
        item = FakeItem("Come Together (2019 Mix)")
        album = FakeAlbum("Abbey Road (2019 Mix)", [item])
        out = run_command(capsys, True, [album])
        assert "Come Together (2019 Mix) -> Come Together" in out
        assert item.title == "Come Together (2019 Mix)"
        assert not item.store_called
        assert not item.write_called

    def test_real_run_updates_matching_tracks(self, capsys):
        item = FakeItem("Come Together (2019 Mix)")
        album = FakeAlbum("Abbey Road (2019 Mix)", [item])
        out = run_command(capsys, False, [album])
        assert "1 track title(s) updated" in out
        assert item.title == "Come Together"
        assert item.store_called
        assert item.write_called

    def test_skips_albums_without_suffix(self, capsys):
        item = FakeItem("Come Together (2019 Mix)")
        album = FakeAlbum("Abbey Road", [item])
        out = run_command(capsys, False, [album])
        assert out.strip() == "0 track title(s) updated"
        assert item.title == "Come Together (2019 Mix)"
        assert not item.store_called

    def test_leaves_non_matching_tracks_alone(self, capsys):
        keep = FakeItem("Come Together (Live at the BBC)")
        album = FakeAlbum("Abbey Road (2019 Mix)", [keep])
        out = run_command(capsys, False, [album])
        assert "0 track title(s) updated" in out
        assert keep.title == "Come Together (Live at the BBC)"
        assert not keep.store_called

    def test_does_not_touch_album_title(self, capsys):
        album = FakeAlbum("Abbey Road (2019 Mix)", [FakeItem("Come Together")])
        run_command(capsys, False, [album])
        assert album.album == "Abbey Road (2019 Mix)"

    def test_rerun_reports_zero_changes(self, capsys):
        item = FakeItem("Come Together (2019 Mix) (2019 Mix)")
        album = FakeAlbum("Abbey Road (2019 Mix)", [item])
        run_command(capsys, False, [album])
        assert item.title == "Come Together"
        out = run_command(capsys, False, [album])
        assert "0 track title(s) updated" in out
