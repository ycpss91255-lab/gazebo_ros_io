# TEST.md

Smoke tests: **2 tests** total.

Build-time smoke specs run inside each Dockerfile `-test` stage. Specs live
under `test/bats/smoke/{shared,devel-test,runtime-test}/`; `shared/` runs on
every `-test` stage, the per-stage folders hold stage-specific assertions.
The figure above is the total `@test` count across all stage folders, kept
in sync with `grep -cE '^@test'` (base's `sync-doc-counts.sh` source of
truth) -- regenerate it when you add or remove specs.

## Smoke specs

### test/bats/smoke/shared/gazebo_ros_io_env.bats (2)

| Test | Description |
|------|-------------|
| `entrypoint.sh is installed and executable` | Entrypoint present + executable |
| `bash is available on PATH` | bash resolvable on PATH |

## CI workflow tests

Run the **8 tests** with `python3 test/integration/ci_rollup_test.py -v`.

| Test | What it checks |
|------|----------------|
| `test_docker_build_does_not_suppress_command_failures` | Dockerfile commands propagate failures. |
| `test_integration_suite_runs_in_ci` | The workflow runs this suite. |
| `test_merge_queue_build_requires_trust` | The build receives the merge group trust result. |
| `test_merge_queue_trigger` | Merge group checks trigger CI. |
| `test_no_continue_on_error` | Jobs and steps omit `continue-on-error`. |
| `test_rollup_checks_results` | Required jobs must succeed. Only releases on non-tag refs may be skipped. |
| `test_rollup_needs_every_other_job` | The rollup always runs after every other job. |
| `test_unverified_merge_group_stops_before_build` | An unverified merge group fails before the build. |
