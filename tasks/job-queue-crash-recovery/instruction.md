# Add crash recovery to huey's SQLite queue

The repository in `/app/huey` is **huey**, a Python task queue. A consumer process takes tasks from the queue and runs them.

With the SQLite backend, a task is deleted from the database the moment a worker picks it up. If that worker's process is killed while the task is running, the task is lost.

The storage layer already defines `reserve()`, `ack()` and `touch()` for backends that support acknowledgements, and the consumer already calls `ack()` after a task has run. `SqliteStorage` does not implement them. Add this support.

## What to build

`SqliteStorage` accepts a new keyword argument, `visibility_timeout`, in seconds. It also works through `SqliteHuey(..., visibility_timeout=30)`. The default is `None`. Zero or a negative number raises `ValueError`.

**When `visibility_timeout` is `None`, nothing changes.** `reserve()` still removes the task and returns `(data, None)`.

**When it is set:**

1. `reserve()` returns `(data, receipt)` for the next waiting task and keeps the task in the database. It returns `(None, None)` if no task is waiting. Until `visibility_timeout` seconds have passed, no other worker, thread or process can get that task.
2. If the time runs out without an `ack()`, the task is waiting again. It returns to its original place in the queue: higher priority first, then oldest first.
3. `ack(receipt)` removes the task for good and returns `True`. It returns `False` if there was nothing to remove.
4. `touch(receipt, timeout=None)` moves the deadline to `timeout` seconds from now, or `visibility_timeout` seconds from now if `timeout` is `None`. It returns `True` if it worked and `False` if not.
5. A receipt belongs to one delivery. Once a task has been handed out again, the earlier receipt is dead: `ack()` and `touch()` return `False` for it and do not affect the new holder. If the time has run out but nobody has taken the task yet, the receipt still works.
6. `queue_size()`, `enqueued_items()` and `dequeue()` only see waiting tasks. Tasks whose time has run out count as waiting. `dequeue()` still removes the task it returns.
7. `flush_queue()` removes everything in that queue, including tasks that are being worked on.
8. Queues with different names in the same database file do not affect each other.

**The consumer:**

9. A task may take much longer than `visibility_timeout`. While its worker is alive and running it, the task must not be handed to anyone else.
10. If the consumer process is killed while running a task, another consumer runs that task after the timeout.
11. If a task is interrupted, or `execute()` itself raises an unexpected error, the task is not acknowledged. It becomes available again after the timeout, even if the consumer process keeps running.
12. A task that finishes, or that fails and has no retries left, does not run again. Existing retry behaviour does not change.

**Existing databases:**

13. A database file created by the current version, with tasks already waiting in it, must work when it is opened with `visibility_timeout` set. No waiting task may be lost, including when several processes open the file at the same moment, and for files created with `strict_fifo=True`.

## Limits

- A task can run twice if a worker dies after doing the work but before acknowledging it. That is expected.
- All consumers of one queue use the same `visibility_timeout`. You do not need to support a mix.
- Only the SQLite backend in `huey/storage.py` needs this. Other backends must keep working as they do now.
- Use only the Python standard library.

The existing tests must still pass. Run them with `python runtests.py` from `/app/huey`. Tests that need a Redis or Postgres server are skipped here.
