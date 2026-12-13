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
