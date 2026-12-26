# Contributing

Thank you for your interest in the Stackreps Open Learning SDK. Bug reports, ideas
and questions are welcome as GitHub issues.

The project does not have a license yet. Please open an issue before you prepare a
pull request, so that the terms are clear before you invest time.

## Development setup

You need Python 3.11 or newer.

```shell
git clone https://github.com/stackreps/open-learning-sdk.git
cd open-learning-sdk
python -m venv .venv
```

Activate the environment with `source .venv/bin/activate` on Linux and macOS, or
`.venv\Scripts\activate` on Windows. Then install the package and run the tests:

```shell
python -m pip install -e ".[test]"
python -m pytest
```

## Guidelines

- Keep changes small, readable and covered by tests.
- Do not add runtime dependencies, network access or telemetry.
- Contribute only work that you have the right to share publicly.
- Use fictional data in examples and tests, and never include credentials or
  personal information.
- Update the documentation and changelog when behavior changes.

[AGENTS.md](AGENTS.md) describes the development boundaries that apply to every
change. Report security concerns privately, as described in
[SECURITY.md](SECURITY.md).
