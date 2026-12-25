# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- The feed list and reading screens automatically load the next page when scrolling near the bottom; Ctrl+N remains available for manual loading and retries.
- Follow terminal theme (`Ctrl+T`), using the active terminal's colors and ANSI palette.

### Changed

- Reading screens use a left-aligned column up to 96 terminal cells wide, reflowing when the window changes width.
- Zhihu recommendations and following feeds retain individual answers. Opening an answer with full content shows the selected author first, followed by other answers to the same question. Entries with only an excerpt link to the original answer.

## [0.4.0] - 2026-11-20

### Added

- Time awareness in list rows: feeds that carry timestamps (RSS / Telegram / HN / V2EX / X) show a right-aligned relative-time column (`25m` / `4h` / `2d`, then `MM-DD` / `YY-MM`); sources without list timestamps (Zhihu hot) keep the old layout. A new `timezone` config key (IANA name; default stays Beijing UTC+8) renders every timestamp in the chosen zone
- `/` filters the current list by title (case-insensitive substring; empty input clears the filter, Esc leaves it untouched) — on the main list and the favorites list, composing with `F4` unread-only (both filters show a dedicated empty-state hint)
- `]` / `[` jump to the next / previous unread item, wrapping around the current feed (same keys as floor-stepping in reply layers); all-read gives a toast
- Self-diagnosis logging: every run writes a rotating log file (INFO by default, `--verbose` for DEBUG, `--log-file <path>` to relocate, subcommands mirror to stderr under `--verbose`) — fetch failures with tracebacks, self-heal fallbacks (X queryId re-harvest etc.) and login-detector errors all land there; `feedscope doctor` prints the location
- `F2` source manager: `,` / `.` nudges the highlighted source's position (numbers re-sequence instantly; untick-then-tick still moves to the end)
- Favorites list paginates (100 rows per page, `Ctrl+N` loads the next page; the status line shows how many are displayed) — thousands of favorites no longer freeze the screen on open
- CLI: `--version`, `feedscope cache [clear]` (report / wipe the derived list cache, lossless), `feedscope rss rename <key> <name>`

### Changed

- Saving from the TUI (first-run / `F2` / `Ctrl+L` / `Ctrl+T` / subscription changes) now round-trips `sources.toml` with tomlkit: hand-written comments, unknown keys and formatting survive verbatim and only managed keys change (previously the file was re-rendered from scratch, silently dropping them); the standard header comment is added only to newly created files
- Toolchain baseline: type checking runs mypy `strict` (src keeps zero `type: ignore`); lint rules extended with bugbear / pyupgrade / isort / simplify / ruff-natives

### Fixed

- The in-place "comments failed · Ctrl+N retry" hint never actually appeared: the status swap queried the widget id as a CSS selector (`cm-loading` instead of `#cm-loading`), killing the worker with `InvalidQueryFormat` — the failure state only showed up after a resize repaint
- The favorites screen could mount duplicate rows when a filter dialog dismissed into a resume rebuild (two `clear`/`extend` cycles interleaving); rebuilds now coalesce through a single scheduler

## [0.3.1] - 2026-11-10

### Fixed

- Zhihu details failed with a bare `HTTP 403` while lists kept working: once the stored login session expires server-side, the lenient v3 feed endpoints still serve the list but the v4 detail endpoints (question meta / answers feeds / comments) reject the stale session. Those endpoints now translate 401/403 into the login-expired flow, and the detail screen offers the same sign-in dialog as the list screen (persistent hint + `Ctrl+U` after declining); comment paging no longer swallows the session-expired signal either
- After any session-expired signal this run, `Ctrl+U` offers sign-in directly instead of logout: a stale-but-present login cookie keeps fooling the cookie-presence check, which previously turned the account dialog into a logout-first detour (sign out, then sign in again); the stale-session memory clears on successful sign-in or logout
- Closing the sign-in Chrome window (the red button / `Cmd+W` on macOS) left the app showing "login in progress" and blocking every refresh for the rest of the 3-minute wait: on macOS the Chrome process outlives its last window, so the polling never errors out; the login page's `close` event now ends the wait immediately with a clear "window closed" outcome
- A fully logged-out Zhihu showed a generic "fetch failed" at the list layer with no sign-in guidance: the channel tab's login-wall check raised the right signal, but the shared fetch primitive's generic exception wrapper demoted it to a plain error before it could reach the UI (the detail layer took a different path and worked); the wall's exception now passes through untouched, so the list refresh pops the same login dialog

## [0.3.0] - 2026-11-09

### Added

- Unread management: per-feed unread badges in the sidebar (recounted on refresh, decremented live as you read — reads from the favorites list decrement the home feed too), `F4` unread-only view (session toggle; read rows vanish instantly, newsboat-style), and `Ctrl+A` mark-all-read for the current feed with a light confirmation
- UI themes: `Ctrl+T` switches instantly (pure presentation, no restart) between the built-in `editor-dark` (the existing VS Code Dark+ palette) and a new `editor-light`; a new theme is one TOML file in `ui/themes/`, auto-discovered, with completeness pinned by tests
- `Ctrl+Y` copies the current item's link from the list, favorites, details or reply layers (reply layers copy the floor-direct link), and read items get a dimmed title so read/unread separates at a glance
- `F1` opens a keybinding help overlay — global section plus the current screen's keys grouped by task (navigation / content / read state / favorites / settings), auto-derived from the binding declarations so it never goes stale, with Textual's inherited dead bindings filtered out; with it in place the footer slimmed to just `F1` (plus `Esc` on reading/favorites screens), freeing a line of content on every screen

### Fixed

- Rapid back-to-back sidebar refreshes could crash with `DuplicateIds` (two rebuilds interleaving on Textual's async child removal); sidebar refreshes now coalesce — at most one rebuild runs, with at most one queued rerun
- All modal dialogs (language / theme / help / confirm / subscriptions) hugged the left edge: `ModalScreen` ships no default centering; fixed once in the shared modal base class
- Unread counts failed to decrement for entries recorded before the badge feature (no feed routing key), and for items living in two feeds at once (RSS/Telegram "All" plus the member feed — decrement only hit the first-seen feed): entries now carry a membership set and reads decrement every member feed

## [0.2.0] - 2026-11-08

### Added

- Read/unread state: the row-leading `●` marks an item unread and clears when you open it (Enter into detail, `Ctrl+O` to the browser, `←`/`→` article stepping in a detail); `Ctrl+R` toggles the current item; unread persists across refreshes and restarts in a plain-text `state.json` (item ids and timestamps only, no credentials, 10k-entry FIFO cap), while the "N new" count of first-seen items shows in the status line
- Favorites / read-later: `Ctrl+F` stars the current item from the list or while reading, `F3` opens the cross-source favorites list (newest first, Enter fetches latest comments from the original source); a full snapshot is stored in `favorites.json` so items stay readable after they leave the feeds, favorited entries are exempt from the read-state cap, and `feedscope favorites [export [file.md]]` lists / exports them as Markdown
- Source-tag column for mixed lists: the RSS / Telegram "All" aggregate streams label each row's origin (feed / channel name) in a dedicated left-aligned column instead of prefixing it into the right-aligned meta column, which made column edges ragged; the favorites list shows the item's source the same way (a favorited aggregate item shows its feed/channel name)
- Offline list cache: each feed is cached to its own JSON file (200 items per feed, 60 most recent feeds kept); startup and refresh paint the cache first (instant restarts), and a failed refresh keeps the old list on screen instead of clearing it — RSS / Telegram detail bodies travel with the cached list and read offline

### Fixed

- The unread dot was invisible on the selected row: the highlight background and the dot both use the editor blue (blue-on-blue). On a highlighted row the dot now follows the selection text color; in the sidebar-focused state (highlight suppressed, no blue band) it keeps the editor blue

## [0.1.0] - 2026-11-07

Initial release.

### Added

- Multi-source aggregation in one terminal UI (`Tab` to switch): Zhihu Hot / Recommend / Following, X For You / Following, Reddit Home / Popular / custom subreddits, Hacker News Front / New / Ask / Show, V2EX Hot / Latest, Telegram channel subscriptions
- RSS subscriptions: any RSS / Atom feed; site-homepage feed auto-discovery; OPML import (idempotent merge) / export; "All" stream merged by publish time with cross-feed dedup; conditional requests (ETag / Last-Modified) keep refreshes polite to sources
- Three-layer in-terminal reading (feed → detail → discussion) loaded per layer on demand; HN-style deep threads flattened to two levels with `@parent` prefixes preserving who-replies-to-whom
- Login loop: in-app Chrome QR / password login with auto-refresh on completion, `Ctrl+U` to switch accounts; session-revocation detection that never leaves you guessing (X 401 semantics, Reddit `token_v2` JWT local decode — zero network, zero forgery)
- Resident browser-tab data channels for Zhihu / X / Reddit: TLS, header order and cookies fully consistent with the login session; X GraphQL queryIds self-heal by harvesting the current deployment's JS chunks; Reddit rides the website's own HTML channel with self-healing client version
- Auto Grok translation for foreign-language X posts; media rendered as clickable `[图片]` / `[视频]` markers linking to originals
- Bilingual UI (中文 / English), per-language TOML catalogs; a new language is one new TOML file, auto-discovered, enforced by key-parity and no-hardcoded-copy tests
- Source manager (`F2`): enable sources on demand, per-source feed `hide` config, subscription managers for RSS / Reddit / Telegram
- Editor-inspired VS Code Dark+ theme; every keybinding is a non-printing key (works while an IME is active); top tab bar and sidebar are clickable
- Layout-change self-check: 0 items parsed → immediate "site may have changed" error; `feedscope probe` inspects all sources with raw samples saved to disk; `feedscope doctor` environment self-check; `feedscope rss` CLI for subscription management

[0.3.0]: https://github.com/howardli/FeedScope/releases/tag/v0.3.0
[0.2.0]: https://github.com/howardli/FeedScope/releases/tag/v0.2.0
[0.1.0]: https://github.com/howardli/FeedScope/releases/tag/v0.1.0
