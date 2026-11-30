# Thermia Genesis for Home Assistant - agent instructions

Custom integration (domain `thermiagenesis`) that reads and controls Thermia
Diplomat Inverter and Mega heat pumps through `pythermiagenesis` over Modbus
TCP. Upstream: CJNE/thermiagenesis. Read this before writing code.

**Core principle:** a small codebase that stays small. Minimal, KISS and DRY,
yet a proper fix: find the root cause and fix it in the right layer.

## Map

- `custom_components/thermiagenesis/__init__.py` - setup, unload and coordinator.
- `config_flow.py` - connection validation and configuration.
- `entity.py` - shared entity lifecycle and device information.
- `const.py` - entity metadata and register mappings.
- `sensor.py`, `binary_sensor.py` - readings, operating information and alarms.
- `climate.py`, `number.py`, `switch.py` - controls.
- `translations/` and `strings.json` - UI text.
- `tests/` - pytest with a mocked heat pump.

## Workflow

1. Read the whole codebase the change touches and its callers. Reuse what
   exists; never add a parallel path.
2. Check `git blame`, PRs and issues before changing behaviour; it may be
   deliberate.
3. Reproduce before fixing. If you cannot, say so; never present a suspicion
   as a confirmed defect.
4. Make the smallest complete fix. No unrelated refactors, renames or cleanup;
   report other findings separately.
5. Facts, not guesses. Verify every external API against its docs or source:
   Home Assistant developer docs and core, `pythermiagenesis`, and the heat
   pump's Modbus documentation.
6. Validate with the mocked tests first. When a simulator or an explicitly
   authorized test device is available, also check a running Home Assistant
   through its UI and logs. Never write to a real heat pump without its
   owner's explicit permission.
7. Review the final diff for reproducible defects; keep speculation apart.

## Code

- Only what is needed. No verbose comments or code, no new abstraction,
  dependency or option the change does not require. Never vendor a dependency.
- One implementation of each thing; delete code that can no longer run.
- Use Home Assistant's mechanisms the way current core does. Never copy a
  deprecated pattern or change process-wide state.
- Keep blocking Modbus I/O off Home Assistant's event loop. A library method
  being named async does not prove that its implementation is nonblocking.
- Serialize operations that share a connection. Write only what a user or
  automation requests, once per change, and display device readback rather
  than optimistic values.
- Preserve existing entity IDs and user customizations when changing registry
  identities. Cover migration and multiple config entries with tests.
- Comments explain a decision the code cannot show, as the code is now.
  History belongs in commits. No leftover prints or diagnostic logging.
- Docs and PR bodies state only what the code does and what was verified.

## Thermia

- The pinned `pythermiagenesis` register definitions are the authority for
  register names, addresses, scaling and supported pump models. Never copy
  library implementations into the integration.
- Check support for the configured model before reading or exposing a
  register. Retain enabled-entity register filtering and account for shared
  dependencies.
- Writable registers change how the heat pump operates. Modbus TCP has no
  authentication; never expose it to an untrusted network.
- Check the library's actual exception and return-value behaviour, including
  failures it may swallow. Readback alone is not proof that a write succeeded.

## Tests

- A test pins behaviour a user would notice and fails when it changes.
- One test per behaviour; more inputs are `pytest.mark.parametrize` rows.
  Extend an existing test before adding one.
- A guard test must fail without its guard.
- No tests of constants, log text or Home Assistant itself.
- Mock the library boundary; do not contact a real heat pump in the test suite.

## Validation

- Use the Python version and pinned dependencies in the repository's CI and
  requirements files. Keep the tested library version aligned with the manifest.
- While developing: the focused tests and `pre-commit run --all-files`.
- Before every commit: also the full suite,
  `pytest --timeout=9 -n auto -p no:sugar tests`.
- Report what ran, what passed and what could not run. Distinguish mocked
  tests from simulator and hardware validation.

## Git and PRs

- Never commit, push or open a PR unless asked.
- Branch from upstream `master` and open the PR against CJNE/thermiagenesis
  `master`, unless explicitly working in an ordered stack of dependent PRs.
- One clean commit per PR, complete enough to need no follow-up fix. Rebase on
  its current base and rerun the full suite before updating a PR branch.
- PR: a sentence-case title, and a description that says what now happens and
  why, uses a table where it shows the change better, and ends with one
  sentence on what was verified. No tool attribution.
- Release notes use the first paragraph of non-bot PRs that change the
  integration. Write it for users: what they now see, not how the code does it.
- To release, merge a `Version X.Y.Z` manifest bump into `master`; the release
  workflow publishes only after validation. See CONTRIBUTING.md.
