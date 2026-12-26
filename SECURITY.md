# Security Policy

## Reporting a vulnerability

If you discover a security issue in `untried` (for example, a secret-redaction bypass or unexpected network-guard escape within Python's `socket` module), please open a private security advisory on GitHub rather than a public issue:

- https://github.com/Ojasvi-Poonia/untried/security/advisories/new

Include reproduction steps, Python version, and the `untried` version or commit SHA.

## Scope of safety guards

`untried` executes target project code during `untried run`:

- Only settings explicitly listed in `safe_to_try` (or `--allow`) are tried.
- Settings whose names or values match secrets, credentials, tokens, URLs, IP addresses, or hostnames are blocked from trials and redacted in memory before writing to disk.
- During trials, Python's `socket` module blocks `AF_INET` and `AF_INET6` connections by default. This guard does not isolate external subprocesses, native C/Rust extensions calling OS sockets directly, local filesystem mutations, or `AF_UNIX` sockets. Run trials against untrusted code inside an OS container or sandbox.
