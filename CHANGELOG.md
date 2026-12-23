# CloakSpec Action releases

## 1.0.1

This is the first GitHub release of the standalone CloakSpec Action. It runs CloakSpec CLI v1.0.1 on Linux. Use the same CLI version locally to reproduce a failed check.

In the [example repository](https://github.com/123jsen/cloakspec-example), a directory sync service may read user accounts but must never delete them. In [one run](https://github.com/123jsen/cloakspec-example/actions/runs/51010332671), the approved file says `deny` for `users / delete` and the proposed file says `allow`. In [another](https://github.com/123jsen/cloakspec-example/actions/runs/51010338143), both decision files say `deny`, but the proposed suite drops the required denial test. CloakSpec fails both runs and explains why in the job summary.

[Copy the workflow](https://github.com/123jsen/cloakspec-action#complete-pull-request-workflow) to check your own pull requests. The Action compares recorded observations. It needs no Keycloak credentials.
