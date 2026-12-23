# CloakSpec for Keycloak

Check Keycloak permissions and token claims on pull requests. A service can gain delete access without changing roles. A contributor could also remove the test that would catch it. This Action checks both the recorded decisions and the tests that must stay in the suite.

[Try the example repository](https://github.com/123jsen/cloakspec-example) · [Write a suite](https://123jsen.github.io/cloakspec/test-keycloak-permissions.html) · [CloakSpec CLI](https://github.com/123jsen/cloakspec)

## Add the Action

After checking out your approved and proposed files, add one step.

```yaml
- uses: 123jsen/cloakspec-action@v1.0.1
  with:
    suite: approved/suite.yaml
    rules: approved/rules.yaml
    proposed-suite: proposal/suite.yaml
    baseline: approved/baseline.json
    candidate: proposal/candidate.json
```

The Action downloads the [CloakSpec v1.0.1 Linux CLI](https://github.com/123jsen/cloakspec/releases/tag/v1.0.1) once. With the inputs above it checks both suites against the approved rules, then uses only the approved suite to review the observations. If coverage fails, the review stops.

A change to a recorded decision appears in the job summary.

```text
Directory sync · directory-api · users / delete · deny → allow (expected deny → deny)
```

Deleting the test produces a different failure.

```text
Directory sync · directory-api · users / delete · missing · required deny
```

## Complete pull request workflow

The [example repository](https://github.com/123jsen/cloakspec-example) already includes a workflow. Keep it if you want to choose a scenario from the **Run workflow** menu.

In your own repository, put the reviewed `suite.yaml`, `rules.yaml`, `baseline.json` and `candidate.json` in the root of your base branch. Save the workflow below as `.github/workflows/permissions.yml` on that branch. The check reads the suite, rules and baseline from the base branch. It cannot evaluate a pull request that introduces those files for the first time.

Once those files are in place, open a pull request that changes `candidate.json`. You can leave `suite.yaml` unchanged. For production, replace `@v1.0.1` with the full commit ID of a reviewed release.

```yaml
name: Check Keycloak permissions
on: pull_request
permissions:
  contents: read
jobs:
  permissions:
    runs-on: ubuntu-24.04
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          ref: ${{ github.event.pull_request.base.sha }}
          path: approved
          persist-credentials: false
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          ref: ${{ github.event.pull_request.head.sha }}
          path: proposal
          persist-credentials: false
          sparse-checkout-cone-mode: false
          sparse-checkout: |
            /suite.yaml
            /candidate.json
      - uses: 123jsen/cloakspec-action@v1.0.1
        with:
          suite: approved/suite.yaml
          rules: approved/rules.yaml
          proposed-suite: proposal/suite.yaml
          baseline: approved/baseline.json
          candidate: proposal/candidate.json
```

Keep the workflow, suite, baseline, rules and any approvals under independent review. Use a read-only job without secrets. Never run code from the proposal in this job. A contributor who can change the workflow can also change how it runs. See [trust boundaries](https://github.com/123jsen/cloakspec-action/blob/main/SECURITY.md#trust-boundaries).

## Inputs

| Input | What to supply |
| --- | --- |
| `suite` | Required. Approved YAML expectations for the review. |
| `baseline` | Required. Approved JSON observations keyed by case name. |
| `candidate` | Required. Proposed JSON observations with the same cases. |
| `rules` | Independent YAML requirements for allow and deny tests. Omit to skip coverage. |
| `proposed-suite` | Additional suite to check against `rules`. Requires `rules`. Its expectations never authorize access. |
| `intent` | Approved changes to roles, audiences or groups. Omit to reject unplanned changes. |

Use workspace-relative paths to nonempty regular files up to 1 MiB each. Absolute paths, parent traversal and symlinks are rejected. For claims alone, omit both coverage inputs. For a single approved suite, supply just `rules` alongside the three required files.

## Results

| `result` | `exit-code` | What to do |
| --- | --- | --- |
| `passed` | `0` | All selected checks passed. |
| `regression` | `1` | Restore missing tests or inspect unexpected decisions and claims. |
| `incomplete` | `2` | Check paths, inputs, runner prerequisites and release access. Retry the review. |

The Action fails the step on 1 or 2. To read its outputs in a later step, give it `id: review` and use `${{ steps.review.outputs.result }}` in a step with `if: always()`. Keep the permission check blocking. Treat missing outputs as incomplete.

- `coverage` is `passed`, `gap`, `skipped` or `incomplete`. `gaps` counts missing or incorrect tests in the first failing suite, or zero on complete coverage. It is empty when coverage was skipped or incomplete.
- `failed-cases` counts failed review cases. `changed-permissions` counts decision changes, including expected ones. Both are empty if the review did not finish.
- The summary shows up to 20 detail rows with totals. Labels are shortened to 100 characters. The local CLI provides the full review.

## Runner and scope

Use GitHub-hosted Linux x86-64 or ARM64 with Python 3.10 or later, Bash, curl and access to GitHub Releases. The adapter uses the Python standard library. It runs the CLI in a temporary directory and needs no write access to the repository.

These are offline checks. Use [trusted observations](https://123jsen.github.io/cloakspec/keycloak-ci.html) to establish what Keycloak actually issued or decided. Test application enforcement separately. The Action does not post comments, run a server or require Keycloak credentials.

## Upgrading from the original Action

Replace `123jsen/cloakspec@action-v1` with `123jsen/cloakspec-action@v1.0.1`. Keep `suite`, `baseline`, `candidate` and any `intent` unchanged. Add `rules` and `proposed-suite` to replace a separate coverage step. The original Action tag remains available. Starting with `v1.0.1`, each numbered Action release runs the CLI with the same version number. [Repeat a pull request locally](https://github.com/123jsen/cloakspec/blob/v1.0.1/docs/ci.md#reproduce-a-pull-request-check-locally) with the version in the job summary.

## Privacy and data handling

Use synthetic fixtures and labels you can share with everyone who can read the workflow run. Keep personal data, real tokens, credentials and production exports out of the inputs. GitHub may show input paths in the job log.

- **On the runner** the Action copies your files into a temporary directory, runs the checks there and removes the directory on normal exit. Your checkout stays in place.
- **On the network** the Action requests the pinned Linux archive from GitHub Releases. It sends no fixtures or telemetry to the maintainer and makes no requests to Keycloak or AI services.
- **In GitHub Actions** the summary can show case names, resource servers, resources, scopes, permission decisions and counts of claim changes. Step outputs contain statuses and counts. GitHub stores workflow logs and summaries under your repository's access and retention settings.

## Support

[Open an issue](https://github.com/123jsen/cloakspec-action/issues/new) for setup help or a bug in the current v1 release. Include the Action version, runner and a small example with invented data. Support is best effort. [Report security issues privately](https://github.com/123jsen/cloakspec-action/security/advisories/new).

## License and credits

The [Action](https://github.com/123jsen/cloakspec-action/blob/main/LICENSE) and [CLI](https://github.com/123jsen/cloakspec/blob/v1.0.1/LICENSE) are licensed to you under the Apache License 2.0. Third-party components retain their own licenses. See `THIRD-PARTY.txt` in the CLI archive.

CloakSpec is an independent project. The Keycloak project does not sponsor or endorse it.

[123jsen](https://github.com/123jsen) maintains CloakSpec and is responsible for its releases. OpenAI Codex helped write the code, tests and documentation.

[Contributing and tests](https://github.com/123jsen/cloakspec-action/blob/main/CONTRIBUTING.md)
