# Contributing

Issues and pull requests are welcome. Branch from `master`, keep changes
focused, and update tests and documentation when behavior changes.

## Development environment

Use Python 3.14 (the same version as CI) in an isolated environment:

```sh
python3.14 -m venv .venv
source .venv/bin/activate
pip install -r requirements_test.txt
pre-commit install
```

The Home Assistant test plugin and Home Assistant are pinned to matching
versions. The Thermia library in `requirements_dev.txt` must match the
integration manifest; CI checks this. Updating either requires running the
suite again. The local manifest change is not needed to run tests.

## Validation

```sh
pre-commit run --all-files
pytest --timeout=9 --durations=10 -n auto -p no:sugar tests
```

Pre-commit uses Ruff for Python linting, import ordering, and formatting, and
Prettier for other supported text files. Tests use mocked library clients or
the real Thermia library over a mocked Modbus transport. They do not connect
to a heat pump or validate actual network traffic.

Cover behavior a user can observe, including error handling, with regression
tests. Never run control tests against a real heat pump without its owner's
explicit permission.

## Releases

Merge the intended changes into `master`, then open a PR titled `Version X.Y.Z`
that updates `custom_components/thermiagenesis/manifest.json` to that version.
Keep library requirements aligned with `requirements_dev.txt` if changing them.

Merging the version bump automatically publishes a GitHub release after the
same commit passes validation and the dependency-pin check. The tag and release
use the manifest version without a `v` prefix. A version already released is
left alone, including when a later merge only changes its library requirement.
An existing tag pointing to another commit is rejected, never moved.

The release notes show the minimum Home Assistant version from `hacs.json` and
the first paragraph of each non-bot PR that changed the integration, followed by
GitHub's generated changelog. Write those paragraphs for users; version-only
PRs titled `Version ...` are excluded from the user-facing section.

For a prerelease on another branch, set a version such as `0.1.2-beta.1`, commit
it, then push a matching tag. The same validation runs before publishing, and
the release is marked as a prerelease. The branch must contain the release
workflow. Do not manually create a release or move a published tag.

## Reporting issues

Include your Home Assistant and integration versions, heat-pump model,
steps to reproduce, expected and actual behavior, and relevant logs with
private information removed.

## License

Contributions are licensed under the project's [MIT License](LICENSE).
