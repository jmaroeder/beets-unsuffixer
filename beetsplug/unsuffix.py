"""Beets plugin that strips duplicated album-title suffixes from track titles."""

from __future__ import annotations

from beets import ui
from beets.plugins import BeetsPlugin


def normalize_for_comparison(text: str) -> str:
    return " ".join(text.casefold().split())


def trailing_group_span(text: str) -> tuple[int, int] | None:
    if not text.endswith(")"):
        return None
    depth = 0
    for index in range(len(text) - 1, -1, -1):
        char = text[index]
        if char == ")":
            depth += 1
        elif char == "(":
            depth -= 1
            if depth == 0:
                return index, len(text)
    return None


def album_suffix(title: str) -> str | None:
    text = title.rstrip()
    span = trailing_group_span(text)
    if span is None:
        return None
    return text[span[0] + 1 : span[1] - 1]


def strip_trailing_matches(title: str, suffix: str) -> str:
    normalized_suffix = normalize_for_comparison(suffix)
    text = title.rstrip()
    while (span := trailing_group_span(text)) is not None:
        contents = text[span[0] + 1 : span[1] - 1]
        if normalize_for_comparison(contents) != normalized_suffix:
            break
        remaining = text[: span[0]].rstrip()
        if not remaining:
            return title
        text = remaining
    if text == title.rstrip():
        return title
    return text


class UnsuffixPlugin(BeetsPlugin):
    def __init__(self):
        super().__init__()
        self.config.add({"auto": False})
        if self.config["auto"]:
            self.register_listener("album_imported", self.on_album_imported)

    def on_album_imported(self, lib, album):
        if not ui.should_write():
            return
        suffix = album_suffix(album.album)
        if suffix is None:
            return
        for item in album.items():
            new_title = strip_trailing_matches(item.title, suffix)
            if new_title != item.title:
                self._update_item(item, new_title)

    def commands(self):
        cmd = ui.Subcommand(
            "unsuffix",
            help="strip duplicated album-title suffixes from track titles",
        )
        cmd.parser.add_option(
            "-n",
            "--dry-run",
            action="store_true",
            default=False,
            help="show planned changes without writing them",
        )
        cmd.func = self.unsuffix_command
        return [cmd]

    def unsuffix_command(self, lib, opts, args):
        changed = 0
        failed = 0
        for album in lib.albums(args):
            suffix = album_suffix(album.album)
            if suffix is None:
                continue
            renames = []
            for item in album.items():
                new_title = strip_trailing_matches(item.title, suffix)
                if new_title != item.title:
                    renames.append((item, new_title))
            if not renames:
                continue
            ui.print_("\n{}".format(album.album))
            for item, new_title in renames:
                old_title = item.title
                if not opts.dry_run and not self._update_item(item, new_title):
                    failed += 1
                    continue
                ui.print_("  {} -> {}".format(old_title, new_title))
                changed += 1
        if opts.dry_run:
            ui.print_(
                "\n{} track title(s) would change (dry run, nothing written)".format(
                    changed
                )
            )
        elif failed:
            ui.print_("\n{} track title(s) updated, {} failed".format(changed, failed))
        else:
            ui.print_("\n{} track title(s) updated".format(changed))

    def _update_item(self, item, new_title) -> bool:
        old_title = item.title
        try:
            item.title = new_title
            item.write()
            item.store()
            return True
        except Exception as exc:
            self._log.warning("failed to update {!r}: {}", old_title, exc)
            return False
