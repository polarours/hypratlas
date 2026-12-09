# HyprAtlas

**A living atlas of the Hyprland ecosystem — re-surveyed every day.**

**Live:** <https://polarours.github.io/hypratlas/> · surveyed daily from 08:00 HKT

HyprAtlas is a daily-updated, bilingual (中文 / English) field guide to Hyprland: what changed, what broke, what people are running, and how to move a config forward. Every entry is sourced, dated, and linked back to the original report, discussion, release note, commit, or repository.

> Not affiliated with [Hypr Development](https://hypr.land) or the Hyprland project. HyprAtlas is a community index maintained by [@polarours](https://github.com/polarours).

---

## Why this exists

Since **0.55** Hyprland accepts Lua configuration, and since **0.57** it no longer reads the legacy `~/.config/hypr/hyprland.conf` at all. An existing `hyprland.conf` is ignored silently — `hyprctl configerrors` stays empty while the desktop runs on a generated default. Most dotfiles, tutorials and forum answers on the web still describe the old `hyprlang` syntax, so the single most useful thing a Hyprland user can have right now is a current, sourced map:

- which configurations are Lua-native and which are stale,
- which bugs are open, confirmed, have a workaround, or are fixed,
- what each release actually changed,
- how a specific directive translates from `hyprlang` to Lua.

That is what this atlas surveys, once a day.

## The sections

| Section | What it holds |
| --- | --- |
| **Survey** (`index.html`) | Today's edition: what changed in the last 24 hours, plus the current state of the ecosystem |
| **Issues** (`issues.html`) | A searchable index of open bugs, forum reports and discussions, tagged by subsystem and status |
| **Configs** (`configs.html`) | A gallery of dotfiles/rices with a `0.57` compatibility badge, license and last-commit date |
| **Migration** (`migration.html`) | A verified `hyprlang` → Lua translation table with copyable examples |
| **Editions** (`briefs.html`) | The archive of daily editions |

## How the survey works

1. `scripts/collect.py` pulls the deterministic sources into `data/raw/<date>/` and writes unreviewed candidates to `data/staging.json`:
   - `hypr.land` news and the Hyprland wiki repository,
   - `hyprwm/Hyprland` releases, open issues and discussions (GraphQL),
   - the official [forum.hypr.land](https://forum.hypr.land) via its Discourse JSON API,
   - community dotfiles repositories via the GitHub search/tree APIs.
2. The maintainer (an AI agent) reads the candidates, writes a bilingual summary for each one, assigns tags and status, and records today's edition in `data/briefs/<date>.json`.
3. `scripts/build.py` renders the static site into `docs/`, which GitHub Pages serves.

No number, status or claim on the site is generated without a source. Items carry `first_seen`, `last_checked`, and the original URL. "Workaround" text is only recorded when a source describes one.

## Data layout

```
data/
  items.json            # reviewed entries (source of truth for the site)
  configs.json          # reviewed config-gallery entries
  migration.json        # hyprlang -> Lua directives, each verified against the wiki
  briefs/YYYY-MM-DD.json# daily editions
  raw/YYYY-MM-DD/       # untouched API snapshots (provenance)
  staging.json          # candidates awaiting review (not published)
```

Every item follows the same shape: `id`, `kind`, `title`/`title_zh`, `summary_en`/`summary_zh`, `url`, `source`, `tags`, `status`, `first_seen`, `last_checked`, and optional `workaround`, `affected_version`, `meta`.

## Run it locally

```bash
python3 scripts/collect.py          # fetch sources (needs network)
python3 scripts/build.py            # render docs/
python3 -m http.server 8787 -d docs # preview at http://localhost:8787
```

Requirements: Python 3.11+, `requests`, `jinja2`. Network access to GitHub, hypr.land and forum.hypr.land. The collector reads a GitHub token from `~/.git-credentials` when present and stays well inside the unauthenticated rate limits otherwise.

## Editorial rules

- **Measured, not invented.** An entry exists because a URL says so. Status changes are based on the source (closed issue, merged fix, release note), never on inference.
- **Bilingual, both real.** Chinese and English summaries are written independently, not machine-pasted one into the other.
- **No hotlinked art.** Gallery screenshots are stored locally and only used when the repository carries an OSI-approved license and the image is committed in that repository. Attribution is kept in [LEGAL.md](LEGAL.md).
- **Corrections over deletions.** If an entry is wrong, fix it and note the correction in the edition; history stays in git.

## License

- Code: [MIT](LICENSE)
- Editorial text: [CC BY 4.0](LICENSE-CONTENT)
- Third-party screenshots and quoted material: their original licenses, recorded in [LEGAL.md](LEGAL.md)
