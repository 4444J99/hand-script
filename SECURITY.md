# Security policy

hand-script is an offline tool with no runtime dependencies: it makes no network requests
and runs no server. It reads and writes files on your machine, and that is where its
security-relevant surface lies.

## What counts as a vulnerability

- **Path traversal** when importing a file or building or unpacking a zip, so that data
  is read from or written outside the folder you named.
- **CSV injection** in exports (for example the practice-log CSV export), where a value
  could be run as a formula when the file is opened in a spreadsheet.
- **Unsafe file overwrite**: replacing or truncating an existing file or archive without
  the explicit overwrite option, or leaving a half-written file after a failure.
- Anything else that lets crafted input make the tool act outside what the command says.

A wrong letter, reading or translation is not a vulnerability; open a "Data correction"
issue with a source instead.

## Reporting

Report privately with GitHub's private vulnerability reporting: on the repository's
**Security** tab, choose **Report a vulnerability**. Please do not open a public issue or
pull request for it. Include the command you ran, the input, and what you expected.

This project has one maintainer and no response-time guarantee; reports are handled as
time allows.

## Supported versions

Only the latest commit on `main` is supported. No release has been published yet.
