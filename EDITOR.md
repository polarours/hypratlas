# Editor's workflow (daily edition)

This file is the contract between the collector and the AI editor. It is read by the
Hermes cron job that produces each edition.

## 1. Collect

```bash
bash scripts/daily.sh
```

This writes `data/raw/<date>/*.json` (untouched snapshots) and `data/staging.json`
(candidates that are not yet in `data/items.json`, filtered to the freshness window and
capped per kind). Nothing is published by this step.

If a source failed (network, rate limit), the script prints `!` lines. Do not invent
entries to fill the gap; report the source that failed and continue with the rest.

## 2. Review every candidate

For each entry in `data/staging.json["items"]`:

1. Open the source URL and read the actual report/release/thread. Do not summarize
   from the title alone.
2. Write `title_zh`, `summary_zh`, `summary_en`, `tags`, `status`, and, when the source
   describes one, `workaround_zh` / `workaround_en`.
3. Append the finished entry to `data/items.json`. Required fields:
   `id, kind, title, title_zh, summary_zh, summary_en, url, source, tags, status,
   first_seen, last_checked`.
4. Skip entries that are duplicates, pure noise (bot PRs, release-asset churn), or
   unverifiable. Skipped candidates stay in staging and are re-offered next run — if an
   entry is skipped three days running, add it to `data/ignored.json` with a reason.

Bilingual rule: write both languages independently. The English must not be a literal
translation of the Chinese and vice versa; both must carry the same facts.

Status vocabulary:

| status | meaning |
| --- | --- |
| `open` | source says the report is open and no fix/workaround is recorded |
| `confirmed` | a maintainer confirmed it in the source |
| `workaround` | the source contains a usable workaround |
| `fixed` | the source says fixed/merged/released |
| `answered` | the question has an accepted answer in the source |
| `released` | a release/announcement entry |
| `tracker` | a standing tracker issue |

Never mark `fixed` because a newer version exists. Only because the source says so.

## 3. Configs

`data/staging.json["configs"]` holds repositories whose tree contains `hyprland.lua`
and/or `hyprland.conf`. For each new one, write a bilingual entry in `data/configs.json`:

- `config_format`: `lua` if `hyprland.lua` exists, `legacy` if only `hyprland.conf`,
  `mixed` if both.
- `compat_057`: true for lua/mixed, false for legacy.
- Keep `stars`, `license`, `pushed_at` from the collector; do not retype them.
- Never add a `screenshot_url` from an external CDN. Only repository-committed images
  with a declared license are eligible (the collector fills this field).
- Ten to twenty entries is the right size for the gallery. Drop the weakest, never pad.

## 4. Status refresh

At the end of collection, `data/staging.json["open_issue_numbers"]` lists the issue
numbers currently open. For `kind: "issue"` entries in `data/items.json`:

- If the number is absent, verify with
  `gh api repos/hyprwm/Hyprland/issues/<n>` (or the REST URL with the token) before
  changing status. A closed issue is `fixed` only if the closure reason or a linked
  commit says fixed; otherwise use `fixed` with the note "closed without a stated fix"
  in the summary — do not silently upgrade it.

## 5. Write the edition

Create `data/briefs/<date>.json` with 3–6 highlights. Set `edition` to the highest
existing edition number plus one — never to the count of dates, and never reuse a number.
(The first edition was 1; 2026-12-11 is 3, so the next is 4.) Each highlight must:

- link to one of today's items (same URL),
- state what changed and why a reader should care,
- use a tag from the item.

Do not repeat the intro of the previous edition. If nothing important changed, write a
short edition that says so — an honest quiet day is better than invented news.

## 6. Build, verify, publish

```bash
python3 scripts/build.py
```

Check:

- all six pages render without a traceback,
- `docs/index.html` contains the day's headline,
- every new item rendered exactly once,
- no `None`, `Undefined`, or `<built-in method` strings in `docs/*.html`.

Then:

```bash
git add data docs scripts templates README.md LEGAL.md config.json
git commit -m "edition: <date>"
git push origin master
```

GitHub Pages rebuilds `master:/docs` automatically. If the push fails, do not retry
blindly: check the credential helper and network first.

## 7. Hand-off note

Append one line to `EDITOR_LOG.md`:

```
YYYY-MM-DD · N new items · M new configs · K highlights · source failures: none
```

Keep it factual; this is the audit trail.
