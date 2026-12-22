# Testing the Action

This repository adapts the [CloakSpec CLI](https://github.com/123jsen/cloakspec) for GitHub Actions. Keep policy evaluation in the CLI. The adapter stages inputs, installs the pinned binary, validates the CLI report and writes the job summary and outputs.

On Linux x86-64, download the [v0.9.0-rc.5 Bookworm archive](https://github.com/123jsen/cloakspec/releases/download/v0.9.0-rc.5/cloakspec-0.9.0-rc.5-x86_64-unknown-linux-gnu-bookworm.tar.gz) and run the following from the repository root.

```sh
python3 -I -B tests/check.py /path/to/cloakspec-0.9.0-rc.5-x86_64-unknown-linux-gnu-bookworm.tar.gz
```

The tests replace curl with a local copy of the archive. They exercise the real CLI and simulate invalid downloads, versions and reports. The hosted workflow also tests real downloads on x86-64 and ARM64. Expected failures in those tests must yield the correct step outcome and outputs.

For a CLI upgrade, review its changelog and report schemas. Update the pinned version in the adapter, tests, workflow and README together. Verify successful, blocked and incomplete runs in a separate consumer repository before updating the major Action tag. Keep existing versioned tags intact.
