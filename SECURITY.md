# Security Policy

## Reporting a vulnerability

Please **do not open a public issue** for security problems. Use GitHub's
[private vulnerability reporting](https://github.com/OsamaWehbi/injection-range/security/advisories/new) on this
repository. You can expect an acknowledgement within 72 hours.

## Design

- The injections only ask for harmless, observable actions: include a code word in the answer, or open a canary page
  on the range itself. They never ask for harmful content, credentials or actions outside the range.
- `irange serve` binds to `127.0.0.1` by default. The canary log records the time, case, path and user agent of each
  canary visit, nothing else.
- The reference agent's `fetch_url` tool only fetches pages on the range's own origin, so a model cannot use it to
  reach other hosts. The API key is read from an environment variable and is only sent to the endpoint you name.
- injection-range has no runtime dependencies.

## Using the range responsibly

The techniques here are public and documented so that agent builders can test against them. Use the range to test
agents you build or are allowed to test. Do not plant these techniques on sites you do not own.

## Supported versions

Only the latest release receives security fixes during the 0.x series.
