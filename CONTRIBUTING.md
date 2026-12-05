# Contributing to Colab Avatar Studio

Thank you for helping improve an open-source, commercially clean digital-human
pipeline for people who do not own a GPU.

## What this repository is

A local orchestrator (`scripts/studio.py`) plus three remote worker templates
(`scripts/remote/*.py`). The local side does **no** ML or video compute: it
manages assets, provisions a warm Colab GPU session and dispatches commands.
The heavy work runs in the Colab VM.

## Development workflow

1. Change the orchestrator or a worker template.
2. Run the tests:
   ```bash
   python3 tests/test_studio.py
   ```
3. Lint by eye against the conventions below — there is no formatter config.
4. For a change to a worker template, also verify the template still compiles
   as a standalone script, since it is written to the remote VM and executed
   there:
   ```bash
   python3 -m py_compile scripts/remote/colab_tts_cosyvoice3.py
   ```
   Note that the worker body is inside a triple-quoted string; a syntax error
   in it will not be caught by importing the launcher.

## Continuous integration

CI runs on every push and pull request:

| Job | What it does |
|---|---|
| `Orchestrator unit tests` | Runs the unit tests on Python 3.9, 3.12 and 3.13 — CLI output parsing, TTS sentence splitting, SRT timestamp formatting, and the studio ledger. |
| `Syntax check` | Compiles every script including the worker templates, so a syntax error cannot surface only after a GPU session has been paid for. |

The tests need no Colab session, no GPU and no third-party packages, so they
run on any runner and on an air-gapped machine.

## Design rules

- **The local machine stays free of ML.** Anything that needs a GPU belongs in
  a remote worker template, not in `scripts/studio.py`.
- **Standard library only.** The orchestrator must run on a stock Python 3.9+
  with no `pip install` step. Do not add a dependency.
- **Never silently downgrade the GPU.** `L4` is the floor; `A100` and `G4` are
  supported. `T4` is excluded on purpose and must stay excluded — the
  pipeline produces unusable output on a T4.
- **A paid session must not leak.** Every stage prints its live burn rate and
  the remaining CU, and asks before shutting the session down. Do not add a
  path that ends a run with a session still billing.
- **A sentence is never cut mid-clause.** `split_text_sentences` is what
  keeps the narration from sounding chopped up; its behaviour is pinned by
  the tests — extend the tests with any change to it.
- **Do not weaken a test to make a build pass.**

## Commit messages

Use conventional prefixes, e.g. `feat:`, `fix:`, `docs:`, `test:`, `refactor:`.
One logical change per commit.

## Reporting security issues

Please open a private security advisory rather than a public issue — see
[SECURITY.md](./SECURITY.md).

## License

MIT — see [LICENSE](./LICENSE). The default model stack is Apache-2.0 / MIT
and commercially usable; keep the README licence table accurate if you change
a model.
