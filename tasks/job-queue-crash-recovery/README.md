# Job queue crash recovery

**Codebase:** [huey](https://github.com/coleifer/huey), a Python task queue, at commit [`46eb4c2`](https://github.com/coleifer/huey/commit/46eb4c271e382828f767d53ba31357b407298473) (MIT)

**The job:** huey's SQLite backend deletes a job as soon as a worker takes it. If the worker is killed, the job is gone. The agent must make jobs survive that. The full brief is in [instruction.md](instruction.md).

## Why it is hard

The basic change is small. The difficulty is in what can go wrong around it:

- **Old tickets.** A slow worker can come back after its job was given to someone else. It must not be able to finish or extend that job.
- **Long jobs.** A job can run longer than the timeout, so the worker has to keep renewing it. The renewal must stop if the job is interrupted, or the job is stuck for good.
- **Existing databases.** Files made by the current version must be upgraded without losing jobs, even when several processes open the file together.
- **Order.** A recovered job goes back to its original place, not to the end.

The change touches both the storage layer and the consumer, and the default behaviour must stay the same.

## Why it is fair

- Every hidden test is tied to a numbered point in the instruction. The test names carry the number.
- The method names and return values come from hooks that already exist in huey.
- The instruction says that a job may run twice if a worker dies between doing the work and recording it. No solution can fully prevent that.
- Tests use the public interface, not the names of columns or helpers.

## How it is graded

Only the `huey` package is taken from the agent. It goes into a clean container with no network. There, two suites must pass completely: the [hidden tests](tests/test_crash_recovery.py) and huey's own tests, restored from the original commit.

The submitted code runs inside the test process, so an exit code is not enough. Each suite must also leave a report showing that the expected number of tests passed. The [cheat](../../controls/job-queue-crash-recovery/solve.sh) ends the process early with a success code and scores 0.

## Known limits

- A submission written to forge the test report itself could still fool the grader. Reading the agent's changes would show it.
- Some tests use short real timeouts. They run five times on every push to catch unstable ones.
