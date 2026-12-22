# Trust boundaries

Use synthetic observations or collect them with a trusted workflow. A passing result only describes the files supplied. Someone who can edit a fixture can misrepresent a live system.

Keep the approved suite, baseline, rules and intent on a reviewed revision. Only candidate observations and the optional proposed suite belong to the proposal. Require review of workflow edits separately. Use a clean Linux runner, read-only permissions, no secrets and no untrusted build or install steps in the same job.

Pin the Action and checkout steps to reviewed commit IDs. The Action downloads a fixed CLI version from the official GitHub release over HTTPS. It checks the binary's version and trusts the release publisher and host. A version banner cannot establish provenance. The runner must trust its Python, Bash, curl and PATH.

Case, server, resource and scope labels appear in the job summary. Use public labels. Keep tokens, credentials, production exports, personal data and raw HTTP logs out of all files. Input files are limited to 1 MiB each and CLI JSON reports to 32 MiB. Exceeding a limit is an incomplete run.

For a security concern, use GitHub's private vulnerability reporting option if available. Otherwise contact the maintainer privately through their GitHub profile. Do not include sensitive information in public issues.
