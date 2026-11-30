"""Exercise release scripts without GitHub requests, tags or publication."""

import json
import os
from pathlib import Path
import subprocess

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SHA = "0123456789abcdef0123456789abcdef01234567"

# Both commands are replaced, so no release test can reach GitHub or change git.
COMMAND = """#!/usr/bin/env python3
import json
import os
from pathlib import Path
import subprocess
import sys

config = json.loads(Path(os.environ["RELEASE_FIXTURE"]).read_text())
args = sys.argv[1:]
tool = Path(sys.argv[0]).name
entry = {"tool": tool, "args": args}
if tool == "gh" and args[:2] == ["release", "create"]:
    entry["notes"] = Path(args[args.index("--notes-file") + 1]).read_text()
with open(os.environ["RELEASE_CALLS"], "a") as out:
    out.write(json.dumps(entry) + "\\n")
if tool == "git":
    if config.get("git_error"):
        sys.exit(1)
    if args[0] == "ls-remote" and config.get("tag_sha"):
        print(config["tag_sha"] + "\\trefs/tags/" + os.environ["TAG"])
    elif args[0] == "rev-parse":
        print(config["tag_sha"])
    sys.exit(0)
if args[:2] == ["release", "view"]:
    sys.exit(0 if config.get("released") else 1)
if args[0] == "api":
    if config.get("notes_error"):
        sys.exit(1)
    data = {"body": "\\n".join("https://github.com/CJNE/thermiagenesis/pull/" + n for n in config.get("prs", {}))}
elif args[:2] == ["pr", "view"]:
    data = config["prs"][args[2]]
elif args[:2] == ["release", "create"]:
    sys.exit(0)
else:
    raise SystemExit("Unexpected command: " + repr(args))
result = subprocess.run(["jq", "-r", args[args.index("--jq") + 1]], input=json.dumps(data), text=True, capture_output=True)
sys.stdout.write(result.stdout)
sys.stderr.write(result.stderr)
sys.exit(result.returncode)
"""


@pytest.fixture
def release_script(tmp_path):
    """Run the actual workflow's shell with isolated command fixtures."""
    workflow = yaml.load(
        (ROOT / ".github/workflows/release.yml").read_text(), Loader=yaml.BaseLoader
    )
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in ("gh", "git"):
        command = bin_dir / name
        command.write_text(COMMAND)
        command.chmod(0o755)
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github/RELEASE_TEMPLATE.md").write_text(
        (ROOT / ".github/RELEASE_TEMPLATE.md").read_text()
    )
    manifest = tmp_path / "custom_components/thermiagenesis/manifest.json"
    manifest.parent.mkdir(parents=True)
    (tmp_path / "hacs.json").write_text('{"homeassistant": "2026.11.0"}')
    runner = tmp_path / "runner"
    runner.mkdir()

    def run(job, config=None, **overrides):
        config = config or {}
        fixture = tmp_path / "fixture.json"
        fixture.write_text(json.dumps(config))
        calls = tmp_path / "calls.jsonl"
        calls.write_text("")
        output = tmp_path / "output"
        output.write_text("")
        manifest.write_text(json.dumps({"version": config.get("version", "0.2.0")}))
        script = next(
            step["run"] for step in workflow["jobs"][job]["steps"] if "run" in step
        )
        result = subprocess.run(
            ["bash", "-e", "-o", "pipefail", "-c", script],
            cwd=tmp_path,
            env={
                **os.environ,
                "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
                "RELEASE_FIXTURE": str(fixture),
                "RELEASE_CALLS": str(calls),
                "GITHUB_OUTPUT": str(output),
                "GITHUB_REF_TYPE": "branch",
                "GITHUB_REF_NAME": "master",
                "GITHUB_REPOSITORY": "CJNE/thermiagenesis",
                "GITHUB_SHA": SHA,
                "GH_TOKEN": "test-only",
                "TAG": "0.2.0",
                "RUNNER_TEMP": str(runner),
                **overrides,
            },
            capture_output=True,
            text=True,
            timeout=8,
        )
        entries = [json.loads(line) for line in calls.read_text().splitlines()]
        return result, entries, output.read_text()

    return run


def test_release_requires_validation_and_dependency_checks():
    """The publisher must require both reusable checks, with no failure bypass."""
    jobs = yaml.load(
        (ROOT / ".github/workflows/release.yml").read_text(), Loader=yaml.BaseLoader
    )["jobs"]
    dependencies = jobs["release"]["needs"]
    checks = {jobs[name].get("uses") for name in dependencies}
    assert {
        "./.github/workflows/validate.yml",
        "./.github/workflows/requirements.yml",
    } <= checks
    condition = jobs["release"].get("if", "")
    assert all(
        override not in condition for override in ("always(", "failure(", "cancelled(")
    )


@pytest.mark.parametrize("released", [False, True])
@pytest.mark.parametrize("ref_type", ["branch", "tag"])
def test_release_version_skips_existing_release(release_script, released, ref_type):
    result, _, output = release_script(
        "version",
        {"released": released},
        GITHUB_REF_TYPE=ref_type,
        GITHUB_REF_NAME="0.2.0" if ref_type == "tag" else "master",
    )
    assert result.returncode == 0, result.stderr
    assert output == ("" if released else "tag=0.2.0\n")


def test_release_tag_must_match_manifest(release_script):
    result, calls, output = release_script(
        "version", GITHUB_REF_TYPE="tag", GITHUB_REF_NAME="0.3.0"
    )
    assert result.returncode != 0
    assert not calls and not output


@pytest.mark.parametrize("version", [None, ""])
def test_release_requires_a_manifest_version(release_script, version):
    result, calls, output = release_script("version", {"version": version})
    assert result.returncode != 0
    assert not calls and not output


@pytest.mark.parametrize("tag", ["0.2.0", "0.2.0-beta.1"])
def test_release_targets_validated_commit(release_script, tag):
    result, calls, _ = release_script("release", {"tag_sha": SHA}, TAG=tag)
    assert result.returncode == 0, result.stderr
    release = next(call for call in calls if call["args"][:2] == ["release", "create"])
    args = release["args"]
    assert args[2] == tag
    assert args[args.index("--target") + 1] == SHA
    assert ("--prerelease" in args) == ("-" in tag)
    assert "--generate-notes" in args
    assert "Needs Home Assistant 2026.11.0 or newer." in release["notes"]
    assert "- None in the integration itself." in release["notes"]


@pytest.mark.parametrize(
    "config", [{"tag_sha": "wrong-commit"}, {"git_error": True}, {"notes_error": True}]
)
def test_release_failure_does_not_publish(release_script, config):
    result, calls, _ = release_script("release", config)
    assert result.returncode != 0
    assert not any(call["args"][:2] == ["release", "create"] for call in calls)


def test_release_rechecks_after_validation(release_script):
    result, calls, _ = release_script("release", {"released": True})
    assert result.returncode == 0
    assert len(calls) == 1 and calls[0]["args"][:2] == ["release", "view"]


def test_release_notes_use_relevant_pr_descriptions(release_script):
    prs = {
        "1": {
            "title": "Fix heating",
            "body": "Heating works.\r\nEven after a reload.\r\n\r\nDetails.",
        },
        "2": {"title": "Update dependency", "body": "Bot update."},
        "3": {"title": "Document updating", "body": "Documentation only."},
        "4": {"title": "Version 0.2.0", "body": "Release bump."},
        "5": {"title": "Correct pool readings", "body": ""},
    }
    for number, pr in prs.items():
        pr.update(
            {
                "number": int(number),
                "author": {"is_bot": number == "2"},
                "files": [
                    {
                        "path": "README.md"
                        if number == "3"
                        else "custom_components/thermiagenesis/climate.py"
                    }
                ],
            }
        )
    result, calls, _ = release_script("release", {"prs": prs})
    assert result.returncode == 0, result.stderr
    notes = next(call["notes"] for call in calls if "notes" in call)
    assert "- Heating works. Even after a reload. (#1)" in notes
    assert "- Correct pool readings (#5)" in notes
    assert all(
        text not in notes
        for text in ("Details.", "Bot update.", "Documentation only.", "Release bump.")
    )
