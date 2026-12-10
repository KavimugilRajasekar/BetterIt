# Security Policy

## Supported Versions

Better It is a young project. Security fixes are applied to the latest
release only.

| Version | Supported |
| ------- | --------- |
| latest   | ✅        |
| older    | ❌        |

## Reporting a Vulnerability

If you discover a security vulnerability in Better It, please **do not open
a public GitHub issue**.

Instead, use [GitHub's private security reporting](https://github.com/KavimugilRajasekar/BetterIt/security/advisories)
for this repository, or email the maintainer directly.

Please include:

* A description of the issue and its impact.
* Steps or proof-of-concept to reproduce it.
* The affected version (visible via `BetterIt.exe --version` or the About
  screen in the Tag Manager).

You should receive a response within a few days. Please avoid public
disclosure until a fix has been released.

## What We Consider a Security Issue

* Anything that leaks or mishandles API keys stored by the application.
* Remote code execution or privilege escalation through the installer or the
  release pipeline.
* Injection or prompt-exfiltration vectors in the LLM call path that expose
  user data beyond the configured provider.

## Notes on API Key Handling

Better It stores your API keys locally, in plain text, in:

```
%APPDATA%\BetterIt\config.json
```

This file never leaves your machine and is not uploaded anywhere. Treat your
user profile accordingly on shared computers.
