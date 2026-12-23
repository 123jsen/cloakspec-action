"""Run the complete adapter against a real Linux archive with no network access."""
import json
import os
import platform
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = None
SECRET = "private-marker-123"
VERSION = subprocess.check_output(
    [sys.executable, "-I", "-B", ROOT / "tests/version.py"], text=True
).strip()
ARCH = {"x86_64": "x86_64", "aarch64": "aarch64"}[platform.machine()]
RUNNER_ARCH = "ARM64" if ARCH == "aarch64" else "X64"


def fixtures(work):
    def write(name, value):
        (work / name).write_text(json.dumps(value))

    evaluator = dict(client="inspector", secret_env="CLOAKSPEC_INSPECTOR")
    subject = dict(name="Directory sync", client="sync", secret_env="CLOAKSPEC_SYNC")
    target = dict(resource_server="api", resource="users")
    read = dict(target, scope="read")
    delete = dict(target, scope="delete")
    rules = dict(realm="lab", evaluator=evaluator, subjects=[subject],
                 modules=[dict(name="directory", actions=[
                     dict(scope="read", allow=["*"]), dict(scope="delete", allow=[])])],
                 bindings=[dict(target, module="directory")])
    write("rules.yaml", rules)

    for name, change in [("suite", dict(expect="deny")), ("missing", {}),
                         ("weakened", dict(expect="allow")),
                         ("planned", dict(before="deny", expect="allow"))]:
        checks = [dict(read, expect="allow")]
        if change:
            checks.append(dict(delete, **change))
        write(name + ".yaml", dict(realm="lab", evaluator=evaluator,
                                   cases=[dict(subject, permissions=checks)]))
    for file, decision in [("base.json", "deny"), ("grant.json", "allow")]:
        write(file, {subject["name"]: dict(claims={"marker": SECRET},
              permissions=[dict(delete, decision=decision), dict(read, decision="allow")])})
    write("claims.yaml", dict(realm="lab", cases=[dict(subject, expect=[
        dict(path="/aud", check=dict(op="contains", value=["app"]))])]))
    write("old.json", {subject["name"]: {"aud": ["app"]}})
    write("new.json", {subject["name"]: {"aud": ["app", SECRET]}})
    write("intent.yaml", dict(changes=[dict(case=subject["name"], action="add",
                                            kind="audience", value=SECRET)]))
    (work / "bad.json").write_text('{"' + SECRET + '":')
    (work / "broken.yaml").write_text("cases: [" + SECRET)


class Review(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="cloakspec action ")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.work = self.base / "workspace"
        self.runner = self.base / "runner"
        self.runner.mkdir()
        self.work.mkdir()
        fixtures(self.work)
        self.request = self.base / "requests"
        # Only replace the transport. The real release binary does the work.
        curl = self.base / "curl"
        curl.write_text('#!/bin/sh\nprintf "%s\\n" "$@" >> "$REQUESTS"\n'
                        'cp "$ARCHIVE" cli.tar.gz\n')
        curl.chmod(0o700)
        self.env = dict(RUNNER_TEMP=str(self.runner), GITHUB_WORKSPACE=str(self.work),
                        GITHUB_OUTPUT=str(self.base / "output"),
                        GITHUB_STEP_SUMMARY=str(self.base / "summary"),
                        REQUESTS=str(self.request), ARCHIVE=str(ARCHIVE),
                        RUNNER_OS="Linux", RUNNER_ARCH=RUNNER_ARCH, PATH=f"{self.base}:{os.defpath}",
                        REVIEW_SUITE="suite.yaml", REVIEW_RULES="rules.yaml",
                        REVIEW_BASELINE="base.json", REVIEW_CANDIDATE="base.json")

    def check(self, status, expected, *, downloads=1, **env):
        output = self.base / "output"
        summary = self.base / "summary"
        summary.write_text("Earlier step\n")
        output.write_text("")
        self.request.unlink(missing_ok=True)
        p = subprocess.run([sys.executable, "-I", "-B", ROOT / "review.py"],
                           env=self.env | env, cwd=self.work, timeout=30,
                           text=True, capture_output=True)
        text = summary.read_text()
        self.assertNotIn(SECRET, p.stdout + p.stderr + text + output.read_text())
        self.assertEqual(p.returncode, status, text)
        self.assertTrue(text.startswith("Earlier step\n"))
        self.assertIn(expected, text + p.stderr)
        self.assertFalse(list(self.runner.iterdir()))
        calls = self.request.read_text() if self.request.exists() else ""
        self.assertEqual(calls.count("https://github.com/"), downloads)
        if downloads:
            arch = "aarch64" if env.get("RUNNER_ARCH", RUNNER_ARCH) == "ARM64" else "x86_64"
            self.assertIn(f"/v{VERSION}/cloakspec-{VERSION}-{arch}-unknown-linux-gnu-bookworm.tar.gz", calls)
        if "GITHUB_OUTPUT" not in env:
            values = dict(line.split("=", 1) for line in output.read_text().splitlines())
            self.assertEqual(values["exit-code"], str(status))
            self.assertEqual(values["result"], ["passed", "regression", "incomplete"][status])
            self.assertEqual(len(values), 6)
            return values

    def test_approval_boundary(self):
        passed = self.check(0, "2/2", REVIEW_PROPOSED_SUITE="suite.yaml")
        self.assertEqual((passed["coverage"], passed["gaps"], passed["failed-cases"]), ("passed", "0", "0"))
        failed = self.check(1, "deny → allow", REVIEW_CANDIDATE="grant.json")
        self.assertEqual((failed["failed-cases"], failed["changed-permissions"]), ("1", "1"))
        for suite, reason in [("missing.yaml", "missing"), ("weakened.yaml", "wrong expectation")]:
            for candidate in ("grant.json", "base.json"):
                out = self.check(1, reason + " · required deny", REVIEW_PROPOSED_SUITE=suite,
                                 REVIEW_CANDIDATE=candidate)
                self.assertEqual((out["coverage"], out["gaps"], out["failed-cases"]), ("gap", "1", ""))
        self.check(1, "Approved suite covers **1/2**", REVIEW_SUITE="missing.yaml",
                   REVIEW_PROPOSED_SUITE="suite.yaml")
        self.check(2, "Provide rules", REVIEW_PROPOSED_SUITE="suite.yaml", REVIEW_RULES="", downloads=0)
        self.check(2, "proposed suite", REVIEW_PROPOSED_SUITE="broken.yaml")
        self.check(2, "approved suite", REVIEW_RULES="broken.yaml")
        self.check(2, "Review incomplete", REVIEW_CANDIDATE="bad.json")
        planned = self.check(0, "deny → allow (expected)", REVIEW_RULES="",
                             REVIEW_SUITE="planned.yaml", REVIEW_CANDIDATE="grant.json")
        self.assertEqual((planned["coverage"], planned["changed-permissions"]), ("skipped", "1"))

    def test_claim_changes_and_approvals(self):
        self.env.update(REVIEW_SUITE="claims.yaml", REVIEW_BASELINE="old.json",
                        REVIEW_RULES="", REVIEW_CANDIDATE="new.json")
        self.check(1, "unexpected audience change")
        self.check(0, "Coverage skipped", REVIEW_INTENT="intent.yaml")
        self.check(1, "approved changes missing", REVIEW_INTENT="intent.yaml", REVIEW_CANDIDATE="old.json")
        self.check(2, "Review incomplete", REVIEW_INTENT="broken.yaml")

    def test_files_and_runner(self):
        work = self.work
        (work / "large").write_bytes(b"x" * (1024 * 1024 + 1))
        (work / "empty").touch()
        (work / "link").symlink_to(work / "suite.yaml")
        (work / "dir").symlink_to(work, target_is_directory=True)
        os.mkfifo(work / "fifo")
        for path in ("../workspace/suite.yaml", "link", "dir/suite.yaml", "empty", "large", "",
                     "bad\nname", ".", "/etc/hosts", "missing", "fifo"):
            with self.subTest(path=path):
                self.check(2, "Check the suite", downloads=0, REVIEW_SUITE=path)
        for key in ("BASELINE", "CANDIDATE", "PROPOSED_SUITE", "RULES", "INTENT"):
            self.check(2, "relative path", downloads=0, **{"REVIEW_" + key: "link"})
        shutil.copyfile(work / "suite.yaml", work / "two words")
        self.check(0, "CloakSpec · Passed", REVIEW_SUITE="./two words")
        self.check(2, "Linux x86-64", RUNNER_OS="macOS", downloads=0)
        self.check(2, "Linux x86-64", RUNNER_ARCH="X86", downloads=0)
        self.check(2, "job summary", GITHUB_STEP_SUMMARY="/dev/full")
        self.check(2, "step outputs", GITHUB_OUTPUT="/dev/full")
        self.check(2, "Cannot install", ARCHIVE=str(work / "bad.json"))
        self.check(2, "Cannot install", ARCHIVE=str(work / "absent"))

    def test_invalid_reports_and_versions(self):
        fake = self.base / "fake"
        bundle = self.base / "fake.tar.gz"
        for version, code, report, expected in [
                ("0.0.1", 0, "{}", "Cannot install"),
                (VERSION, 0, '{"command":"review","failed":0}', "Review incomplete"),
                (VERSION, 0, "{", "Review incomplete"),
                (VERSION, 1, "{}", "Review incomplete"),
                (VERSION, 2, SECRET, "Review incomplete")]:
            fake.write_text(f'#!/bin/sh\nif [ "$1" = --version ]; then echo "cloakspec {version}"; '
                            f'else echo \'{report}\'; exit {code}; fi\n')
            with tarfile.open(bundle, "w:gz") as t:
                t.add(fake, arcname=f"cloakspec-{VERSION}-{ARCH}-unknown-linux-gnu-bookworm/bin/cloakspec")
            self.check(2, expected, ARCHIVE=str(bundle), REVIEW_RULES="")

    def test_large_report_and_markdown(self):
        work = self.work
        suite = json.loads((work / "suite.yaml").read_text())
        case, = suite["cases"]
        count = 250
        suite["cases"] = [dict(case, name=f"~~~ @someone <tag> {n}", client=f"sync-{n}") for n in range(count)]
        (work / "suite.yaml").write_text(json.dumps(suite))
        for file in ("base.json", "grant.json"):
            path = work / file
            item, = json.loads(path.read_text()).values()
            path.write_text(json.dumps({c["name"]: item for c in suite["cases"]}))
        data = self.check(1, "230 more rows", REVIEW_RULES="", REVIEW_CANDIDATE="grant.json")
        self.assertEqual(data["failed-cases"], str(count))
        text = (self.base / "summary").read_text()
        self.assertEqual(text.count("~~~"), 2)
        self.assertLess(len(text.encode()), 1024 * 1024)


if __name__ == "__main__":
    if sys.argv[1:] == ["--fixtures"]:
        folder = Path("example")
        folder.mkdir()
        fixtures(folder)
        sys.exit(0)
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_file():
        raise SystemExit("Pass the matching Linux tar.gz path for this runner")
    ARCHIVE = Path(sys.argv.pop(1)).resolve()
    unittest.main(verbosity=2)
