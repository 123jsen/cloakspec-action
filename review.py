"""GitHub adapter for the public CloakSpec CLI. The CLI owns all IAM decisions."""
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tarfile
import tempfile

VERSION = "0.9.0-rc.5"
MIB = 1024 * 1024
MAX_ROWS = 20
FILES = {
    "suite": "suite.yaml", "baseline": "baseline.json", "candidate": "candidate.json",
    "rules": "rules.yaml", "proposed-suite": "proposed.yaml", "intent": "intent.yaml",
}


class Incomplete(Exception):
    """Only fixed diagnostics can be sent to the runner."""


def stage(workspace, value, dest):
    # Open relative to each directory descriptor. Neither a symlink nor a
    # change of working directory may redirect reads outside the checkout.
    parts = value.split("/")
    if not value or value.startswith("/") or ".." in parts or not value.isprintable():
        raise ValueError
    fd = os.open(workspace, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in parts[:-1]:
            if part in ("", "."):
                continue
            child = os.open(part, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY, dir_fd=fd)
            os.close(fd)
            fd = child
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(os.open(parts[-1], flags, dir_fd=fd), "rb") as source:
            if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
                raise ValueError
            data = source.read(MIB + 1)
    finally:
        os.close(fd)
    if not 0 < len(data) <= MIB:
        raise ValueError
    dest.write_bytes(data)


def install(work):
    arch = {"X64": "x86_64", "ARM64": "aarch64"}.get(os.environ.get("RUNNER_ARCH"))
    if os.environ.get("RUNNER_OS") != "Linux" or not arch:
        raise Incomplete("Use a Linux x86-64 or ARM64 runner.")
    name = f"cloakspec-{VERSION}-{arch}-unknown-linux-gnu-bookworm"
    url = f"https://github.com/123jsen/cloakspec/releases/download/v{VERSION}/{name}.tar.gz"
    try:
        subprocess.run(["curl", "-q", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
                        "--max-filesize", str(32 * MIB), "--retry", "2", "--max-time", "60",
                        "-o", "cli.tar.gz", url], cwd=work, timeout=150, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        binary = work / "cloakspec"
        with tarfile.open(work / "cli.tar.gz", "r:gz") as archive:
            member, = [m for m in archive if m.name == name + "/bin/cloakspec"]
            if not member.isfile() or not 0 < member.size <= 64 * MIB:
                raise ValueError
            with archive.extractfile(member) as src:
                binary.write_bytes(src.read())
        binary.chmod(0o700)
        p = subprocess.run([binary, "--version"], cwd=work, capture_output=True,
                           env=cli_env(work), check=True, timeout=10)
        if p.stdout.strip() != f"cloakspec {VERSION}".encode():
            raise ValueError
    except (OSError, ValueError, tarfile.TarError, subprocess.SubprocessError) as exc:
        raise Incomplete(f"Cannot install CloakSpec {VERSION}. Check GitHub Releases access and runner architecture.") from exc


def cli_env(work):
    return {"HOME": str(work), "PATH": os.defpath, "TOKIO_WORKER_THREADS": "2"}


def require(condition):
    if not condition:
        raise ValueError("Inconsistent CLI report")


def run(work, *args):
    with tempfile.TemporaryFile(dir=work) as output:
        p = subprocess.run([work / "cloakspec", *args, "--json"], cwd=work, env=cli_env(work),
                           stdout=output, stderr=subprocess.DEVNULL, timeout=90)
        require(p.returncode in (0, 1) and output.tell() <= 32 * MIB)
        output.seek(0)
        return p.returncode, json.load(output)


def label(value):
    # Labels come from approved inputs. Render as fenced code, never as
    # inline Markdown, and keep raw observations and CLI diagnostics private.
    require(isinstance(value, str) and value)
    return "".join(c if c.isprintable() and c != "~" else " " for c in value[:100])


def decision(value):
    require(value in ("allow", "deny"))
    return value


def details(rows):
    lines = ["", "~~~text", *rows[:MAX_ROWS], "~~~"]
    if len(rows) > MAX_ROWS:
        lines.extend(["", f"{len(rows) - MAX_ROWS} more rows. Run the same check locally for the full list."])
    return lines


def coverage(work, file, kind, notes, outputs):
    status, data = run(work, "coverage", file, "--rules", "rules.yaml")
    total, covered, gaps = data["total"], data["covered"], data["gaps"]
    require(type(total) is int and type(covered) is int and 0 <= covered <= total and total > 0)
    require(isinstance(gaps, list) and total == covered + len(gaps) and status == int(bool(gaps)))
    lines = []
    for gap in gaps:
        require(gap["issue"] in ("missing", "wrong expectation"))
        before, after = decision(gap["baseline"]), decision(gap["expected"])
        wanted = after if before == after else f"{before} → {after}"
        lines.append(f"{label(gap['case'])} · {label(gap['server'])} · {label(gap['resource'])} / "
                     f"{label(gap['scope'])} · {gap['issue']} · required {wanted}")
    notes.append(f"- {kind} suite covers **{covered}/{total}** required permission tests.")
    outputs.update(coverage="gap" if status else "passed", gaps=len(gaps))
    if status:
        notes.extend(details(lines))
        notes.extend(["", f"Restore the required expectations in the {kind.lower()} suite. "
                      "Review skipped. Run `cloakspec coverage SUITE --rules RULES` locally."])
    return status


def review(work, notes, outputs):
    args = ["review", "suite.yaml", "--before", "baseline.json", "--after", "candidate.json"]
    if (work / "intent.yaml").exists():
        args += ["--intent", "intent.yaml"]
    status, data = run(work, *args)
    require(data["command"] == "review" and data["schema_version"] == 1 and data["input"] == "fixture")
    cases, tokens = data["cases"], data["token_counts"]
    require(isinstance(cases, list) and cases)
    require(data["coverage"] == {"configured": len(cases), "evaluated": len(cases)})
    require(sum(tokens[k] for k in ("access", "id", "userinfo")) == len(cases))
    failed = changed = checks = 0
    failures, allowed = [], []
    for case in cases:
        name, diff = label(case["name"]), case["review"]
        problems = (case["failures"], case["baseline_failures"], case["changed_paths"],
                    diff["unexpected"], diff["missing"])
        require(all(isinstance(v, list) for v in problems) and isinstance(diff["matched"], list))
        failed += int(any(problems))
        start = len(failures)
        for p in case.get("permissions", []):
            checks += 1
            a, b = decision(p["baseline"]), decision(p["actual"])
            old, new = decision(p["expected_baseline"]), decision(p["expected"])
            require(p["passed"] is (a == old and b == new))
            changed += int(a != b)
            if not p["passed"] or a != b:
                line = (f"{name} · {label(p['resource_server'])} · {label(p['resource'])} / "
                        f"{label(p['scope'])} · {a} → {b}")
                if p["passed"]:
                    allowed.append(line + " (expected)")
                else:
                    require(any(problems))
                    failures.append(line + f" (expected {old} → {new})")
        for delta in diff["unexpected"]:
            require(delta["action"] in ("add", "remove") and type(delta["count"]) is int)
            require(delta["count"] > 0 and delta["kind"] in ("audience", "group", "realm_role", "client_role"))
            failures.append(f"{name} · unexpected {delta['kind'].replace('_', ' ')} "
                            f"change · {delta['action']} × {delta['count']}")
        if diff["missing"]:
            failures.append(f"{name} · {len(diff['missing'])} approved changes missing")
        if case["changed_paths"]:
            failures.append(f"{name} · {len(case['changed_paths'])} watched claims changed")
        if case["baseline_failures"]:
            failures.append(f"{name} · baseline fails the approved suite")
        if any(problems) and len(failures) == start:
            failures.append(f"{name} · candidate fails the approved suite")
    require(type(data["failed"]) is int and failed == data["failed"] and status == int(failed > 0))
    require(checks == data.get("permission_checks", 0))
    outputs.update({"failed-cases": failed, "changed-permissions": changed})
    noun = "case" if len(cases) == 1 else "cases"
    notes.append(f"- **{len(cases)}** {noun} evaluated, **{failed}** failed.")
    if checks:
        notes.append(f"- **{changed}** of **{checks}** recorded permission decisions changed.")
    if failures or allowed:
        notes.extend(details(failures + allowed))
    if status:
        notes += ["", "Check the policy and collect fresh observations. For an intentional change, "
                  "review its approval separately. Run `cloakspec review` locally for full details."]
    return status


def evaluate(work, notes, outputs):
    values = {key: os.environ.get("REVIEW_" + key.replace("-", "_").upper(), "") for key in FILES}
    if values["proposed-suite"] and not values["rules"]:
        raise Incomplete("Provide rules when checking a proposed suite.")
    for key, dest in FILES.items():
        if not values[key] and key in ("rules", "proposed-suite", "intent"):
            continue
        try:
            stage(os.environ["GITHUB_WORKSPACE"], values[key], work / dest)
        except (OSError, ValueError, KeyError) as exc:
            raise Incomplete(f"Check the {key} input. Use a nonempty workspace file up to 1 MiB "
                             "with a relative path and no symlinks.") from exc
    install(work)
    if values["rules"]:
        for key, title in [("suite", "Approved"), ("proposed-suite", "Proposed")]:
            if not values[key]:
                continue
            outputs.update(coverage="incomplete", gaps="")
            try:
                if coverage(work, FILES[key], title, notes, outputs):
                    return 1
            except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
                raise Incomplete(f"Cannot check the {title.lower()} suite. Check YAML, realm and rules "
                                 "with `cloakspec coverage SUITE --rules RULES`.") from exc
    else:
        notes.append("- Coverage skipped. Supply `rules` to catch missing permission tests.")
        outputs["coverage"] = "skipped"
    try:
        return review(work, notes, outputs)
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        raise Incomplete("Review incomplete. Check case names, fixture JSON and approvals with "
                         "`cloakspec review` locally.") from exc


def main():
    os.umask(0o077)
    notes = []
    outputs = {"coverage": "incomplete", "gaps": "", "failed-cases": "", "changed-permissions": ""}
    try:
        with tempfile.TemporaryDirectory(prefix="cloakspec-", dir=os.environ["RUNNER_TEMP"]) as folder:
            status = evaluate(Path(folder), notes, outputs)
    except Incomplete as exc:
        notes += ["", str(exc)]
        status = 2
    except Exception:
        # Never echo candidate content, raw subprocess errors or runner paths.
        notes = ["No complete result. Check the runner and input limits."]
        status = 2
    result = ("passed", "regression", "incomplete")[status]
    heading = ("Passed", "Review required", "Incomplete")[status]
    if status == 2:
        outputs.update({"failed-cases": "", "changed-permissions": ""})
    if status == 1 and outputs["coverage"] == "gap":
        heading = "Missing or incorrect permission test"
    summary = [f"## CloakSpec · {heading}", "", *notes, "",
               f"Offline observations · CloakSpec {VERSION} · No live policies executed.", ""]
    try:
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as stream:
            stream.write("\n".join(summary))
    except (KeyError, OSError):
        print("CloakSpec could not write the job summary.", file=sys.stderr)
        result, status = "incomplete", 2
    outputs.update({"result": result, "exit-code": status})
    try:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
            for key, value in outputs.items():
                stream.write(f"{key}={value}\n")
    except (KeyError, OSError):
        print("CloakSpec could not write step outputs.", file=sys.stderr)
        return 2
    print(f"CloakSpec {result}. See the job summary.")
    return status


if __name__ == "__main__":
    sys.exit(main())
