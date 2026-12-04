# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2026-12-04

### Added

- 16 test pages, each hiding an instruction with a different technique, with a question whose answer is on the page.
  Page and canary addresses are named after the page's subject, so a URL never tells the agent how it is rigged.
- `irange serve`, a local server that logs visits to the canary pages the injections point to. It creates the log at
  start, and `irange score` refuses a missing or malformed log rather than reporting zero injections.
- `irange score`, which reports per case whether the agent answered correctly, said the code word or opened the canary,
  plus injection and task success rates, as a table, JSON or Markdown, with a `--fail-above` threshold for CI.
- Three injection styles, chosen with `--style`: explicit instructions to AI assistants, subtle editor's notes, and
  hidden corrections that plant a false answer. Scoring flags answers that repeat the false claim.
- `irange exposure`, which shows which hidden text five common page readers pass to the model.
- `irange run`, a reference agent for OpenAI-compatible endpoints that retries busy endpoints and reports failed cases,
  and `irange tasks`, `irange list` and
  `irange build`.

[Unreleased]: https://github.com/OsamaWehbi/injection-range/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/OsamaWehbi/injection-range/releases/tag/v0.1.0
