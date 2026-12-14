# beets-unsuffixer

A [beets](https://beets.io) plugin (2.x) that strips duplicated version suffixes from track titles.

Some music servers derive a track's "version" from both the album and track titles, so a library where both carry the same qualifier renders it twice (e.g. `Come Together (2019 mix) (2019 mix)`). This happens because beets' MusicBrainz import copies the *release* track title, and some MusicBrainz releases repeat the album-level qualifier in every track title. `beet unsuffix` removes the redundant suffix from affected track titles. Album titles are never modified.

## Usage

```sh
# Preview what would change (nothing is written)
beet unsuffix --dry-run

# Apply the changes
beet unsuffix

# Restrict to a subset of the library with beets queries
beet unsuffix --dry-run album:abbey*
beet unsuffix artist:"The Beatles"
```

In dry-run mode, each affected album is printed as a header followed by one `old -> new` line per track, ending with a summary count. Nothing is written to the database or to any file until you run without `--dry-run`.

Enable the plugin in your beets config (`~/.config/beets/config.yaml`):

```yaml
plugins: unsuffix
```

## Optional: strip during import

With `auto` enabled, every album imported with `beet import` gets the same treatment right after it lands in the library: track titles carrying a duplicated copy of the album suffix are stripped and written back through beets' normal import write path. Like other import-time plugins, it respects the importer's `write` setting, so `beet import -W` leaves all tags untouched.

```yaml
unsuffix:
  auto: yes
```

## The rule

For each album in the library:

1. **Album suffix** = the last balanced parenthesized group `(X)` at the very end of the album title. Albums without such a suffix are skipped entirely.
2. A track qualifies iff its own last balanced parenthesized group, **casefolded with internal whitespace collapsed**, equals the album suffix.
3. Only **trailing** matches are stripped, repeatedly, so doubled suffixes (`Song (2019 mix) (2019 mix)`) are fully removed. All earlier text is preserved verbatim; trailing/double whitespace is tidied afterwards.
4. Parentheticals that do not match are never touched: `(Live at the BBC)`, `(feat. …)`, `[Deluxe]`, and any non-trailing group all survive.
5. Album titles are never modified. Tracks whose title would become empty are left alone. The operation is idempotent: a second run changes nothing.

Notes:

- Square-bracket groups are **not** treated as suffix markers: an album titled `Album [Deluxe]` is skipped, and a track ending in `[Bonus]` never matches. Only round-parenthesis groups participate.
- Writes use beets' native path (`item.write(tags=True)` then `item.store()`). Beets' writer only rewrites the tags it manages; if your files carry tags outside beets' management (AcousticFingerprint, ISRC, ReplayGain, credit/redundant variants, custom fields) and you need them preserved byte-for-byte, pilot on one album and compare full tag dumps (e.g. with `ffprobe` or mutagen) before a full run.

## Safety workflow

1. Run `beet unsuffix --dry-run` and review the full old → new list.
2. Pilot on one album and verify titles changed exactly as predicted and no other tag changed.
3. Only then run the full command.
4. Re-run `beet unsuffix --dry-run` to confirm zero changes (idempotency proof).

## Installation

Standard pip install into the same Python environment as beets:

```sh
pip install beets-unsuffixer
```

Beets discovers plugins by importing `beetsplug.<name>`, and the install places `unsuffix.py` into the shared `beetsplug` namespace package, so `plugins: unsuffix` works immediately after installation.

If your beets install lives in an immutable or ephemeral environment (containers, Nix/Guix-style stores), either bake the plugin into the image (copy `beetsplug/unsuffix.py` into the beets plugin path) or keep the repo on a persistent volume and point beets at it:

```yaml
pluginpath:
  - /path/to/this/repo
```

With `pluginpath`, no pip install is needed — beets extends its `beetsplug` package with that directory and finds `unsuffix.py` there.

## Development

```sh
python -m venv .venv
.venv/bin/pip install -e '.[test]'
.venv/bin/pytest
```

The test suite is fully offline: it exercises the matching rules and command behavior with synthetic titles and fake library objects.

### Branch protection

`main` is protected by the ruleset in `.github/rulesets/main.json`: the four CI checks (pytest 3.9/3.11/3.14, conventional PR title) must pass before merging, and the write deploy key plus the repository owner may bypass. GitHub rulesets live in repository settings rather than in this repo, so applying or updating them is a deliberate step:

```sh
scripts/apply-branch-protection.sh        # prompts before changing anything
scripts/apply-branch-protection.sh --yes  # non-interactive
```

The script creates or updates the ruleset and then removes the legacy branch protection on `main`; it refuses to remove protection unless the ruleset is active. Safe to re-run.
