# Report a vulnerability

[Send a private report to the maintainer](https://github.com/123jsen/cloakspec-action/security/advisories/new) if the Action accepts an unauthorized change, exposes input data or reads files outside the checkout. Include the Action version or commit, runner architecture, expected result and a minimal example with invented data. Omit tokens, private logs and real realm exports.

For a flaw in the [CloakSpec CLI](https://github.com/123jsen/cloakspec/security/policy), follow its security policy. If you are unsure where the problem lies, use the Action's private form. Keep vulnerability details out of public issues.

## Trust boundaries

Use synthetic observations or collect them with a trusted workflow. A passing result only describes the files supplied. Someone who can edit a fixture can misrepresent a live system.

Keep the approved suite, baseline, rules and intent on a reviewed revision. Only candidate observations and the optional proposed suite belong to the proposal. Require review of workflow edits separately. Use a clean Linux runner, read-only permissions, no secrets and no untrusted build or install steps in the same job.

Pin the Action and checkout steps to reviewed commit IDs. The Action downloads a fixed CLI version from the official GitHub release over HTTPS. It checks the binary's version and trusts the release publisher and host. A version banner cannot establish provenance. The runner must trust its Python, Bash, curl and PATH.

Case, server, resource and scope labels appear in the job summary. Use public labels. Keep tokens, credentials, production exports, personal data and raw HTTP logs out of all files. Input files are limited to 1 MiB each and CLI JSON reports to 32 MiB. Exceeding a limit is an incomplete run.

See [Privacy and data handling](https://github.com/123jsen/cloakspec-action#privacy-and-data-handling) for what stays on the runner and what appears in GitHub Actions.
