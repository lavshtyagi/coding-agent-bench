"""Hidden tests. Numbers in the names refer to the points in instruction.md."""
import json
import os
import random
import signal
import sqlite3
import subprocess
import sys
import threading
import time

import pytest

from huey import SqliteHuey
from huey.storage import SqliteStorage

HERE = os.path.dirname(os.path.abspath(__file__))
POSIX = os.name == 'posix'
LONG = 60       # Never runs out during a test.
SHORT = 0.25    # Runs out quickly.


def wait_for(check, timeout=15):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(0.02)
    return False


def expire(seconds=SHORT):
    time.sleep(seconds + 0.15)


@pytest.fixture
def db(tmp_path):
    return str(tmp_path / 'queue.db')


@pytest.fixture
def open_storage(db):
    opened = []

    def _open(name='q', timeout=LONG, **kwargs):
        storage = SqliteStorage(name, filename=db, visibility_timeout=timeout,
                                **kwargs)
        opened.append(storage)
        return storage
    yield _open
    for storage in opened:
        storage.close()


def reserve(storage):
    data, receipt = storage.reserve()
    return (None if data is None else bytes(data)), receipt


def items(storage, limit=None):
    return [bytes(i) for i in storage.enqueued_items(limit)]


# --- Default behaviour -------------------------------------------------------

def test_00_default_is_unchanged(db):
    s = SqliteStorage('q', filename=db)
    s.enqueue(b'a')
    data, receipt = s.reserve()
    assert (bytes(data), receipt) == (b'a', None)
    assert s.queue_size() == 0
    s.close()
    s = SqliteStorage('q', filename=db)
    assert s.reserve() == (None, None)
    s.close()


@pytest.mark.parametrize('value', [0, -1, -0.5])
def test_00_invalid_timeout(db, value):
    with pytest.raises(ValueError):
        SqliteStorage('q', filename=db, visibility_timeout=value)


# --- Storage -----------------------------------------------------------------

def test_01_reserve_hides_task_from_other_connections(open_storage):
    a, b = open_storage(), open_storage()
    a.enqueue(b'one')
    data, receipt = reserve(a)
    assert data == b'one'
    assert receipt is not None
    assert reserve(a) == (None, None)
    assert reserve(b) == (None, None)


def test_01_reserved_task_survives_reopening(open_storage):
    a = open_storage(timeout=SHORT)
    a.enqueue(b'one')
    reserve(a)
    a.close()
    expire()
    assert reserve(open_storage())[0] == b'one'


def test_02_task_returns_to_its_original_place(open_storage):
    s = open_storage(timeout=SHORT)
    for data, priority in ((b'low-1', 1), (b'high-1', 5), (b'high-2', 5),
                           (b'low-2', 1), (b'none', None)):
        s.enqueue(data, priority)
    assert [reserve(s)[0] for _ in range(3)] == [b'high-1', b'high-2', b'low-1']
    s.enqueue(b'high-3', 5)
    expire()
    order = [b'high-1', b'high-2', b'high-3', b'low-1', b'low-2', b'none']
    assert items(s) == order
    long = open_storage()
    assert [reserve(long)[0] for _ in range(6)] == order


def test_03_ack_removes_once(open_storage):
    s = open_storage(timeout=SHORT)
    s.enqueue(b'one')
    _, receipt = reserve(s)
    assert s.ack(receipt) is True
    assert s.ack(receipt) is False
    expire()
    assert reserve(s) == (None, None)


def test_03_ack_removes_only_its_own_task(open_storage):
    s = open_storage(timeout=SHORT)
    s.enqueue(b'one')
    s.enqueue(b'two')
    _, first = reserve(s)
    reserve(s)
    assert s.ack(first) is True
    expire()
    assert items(s) == [b'two']


def test_04_touch_extends(open_storage):
    s = open_storage(timeout=SHORT)
    s.enqueue(b'one')
    _, receipt = reserve(s)
    assert s.touch(receipt, LONG) is True
    expire()
    assert reserve(s) == (None, None)
    assert s.ack(receipt) is True


def test_04_touch_uses_default_and_can_shorten(open_storage):
    s = open_storage(timeout=LONG)
    s.enqueue(b'one')
    _, receipt = reserve(s)
    assert s.touch(receipt, 0) is True
    time.sleep(0.05)
    assert s.queue_size() == 1
    assert s.touch(receipt) is True      # Back to LONG.
    time.sleep(0.05)
    assert s.queue_size() == 0
    assert s.touch('no-such-receipt') is False


def test_05_old_receipt_is_dead_after_redelivery(open_storage):
    s = open_storage(timeout=SHORT)
    s.enqueue(b'one')
    _, old = reserve(s)
    expire()
    other = open_storage(timeout=LONG)
    data, new = reserve(other)
    assert data == b'one'
    assert new != old
    assert s.touch(old, 0) is False
    assert s.ack(old) is False
    assert s.queue_size() == 0           # The new holder still has it.
    assert other.ack(new) is True


def test_05_late_receipt_works_until_redelivery(open_storage):
    s = open_storage(timeout=SHORT)
    s.enqueue(b'one')
    s.enqueue(b'two')
    _, first = reserve(s)
    _, second = reserve(s)
    expire()
    assert s.ack(first) is True
    assert s.touch(second, LONG) is True
    assert reserve(s) == (None, None)


def test_06_only_waiting_tasks_are_visible(open_storage):
    s = open_storage(timeout=SHORT)
    for data in (b'one', b'two', b'three'):
        s.enqueue(data)
    reserve(s)
    assert s.queue_size() == 2
    assert items(s) == [b'two', b'three']
    assert items(s, 1) == [b'two']
    expire()
    assert s.queue_size() == 3
    assert items(s, 2) == [b'one', b'two']


def test_06_dequeue_skips_held_tasks_and_removes(open_storage):
    s = open_storage(timeout=SHORT)
    s.enqueue(b'one')
    s.enqueue(b'two')
    _, receipt = reserve(s)
    assert bytes(s.dequeue()) == b'two'
    assert s.dequeue() is None
    expire()
    assert bytes(s.dequeue()) == b'one'
    assert s.ack(receipt) is False
    assert s.dequeue() is None


def test_07_flush_removes_held_tasks(open_storage):
    s = open_storage(timeout=SHORT)
    s.enqueue(b'one')
    s.enqueue(b'two')
    _, receipt = reserve(s)
    s.flush_queue()
    assert s.touch(receipt) is False
    expire()
    assert s.queue_size() == 0
    assert reserve(s) == (None, None)


def test_08_queues_are_separate(open_storage):
    a, b = open_storage('a'), open_storage('b')
    a.enqueue(b'from-a')
    b.enqueue(b'from-b')
    _, receipt = reserve(a)
    assert b.ack(receipt) is False
    assert b.touch(receipt, 0) is False
    b.flush_queue()
    assert a.ack(receipt) is True


# --- Consumer ----------------------------------------------------------------

def run_consumer(huey, until, workers=2, settle=0.0, timeout=15):
    consumer = huey.create_consumer(workers=workers, periodic=False,
                                    initial_delay=0.01, max_delay=0.02)
    consumer.start()
    try:
        finished = wait_for(until, timeout)
        time.sleep(settle)
    finally:
        consumer.stop(graceful=True)
    assert finished, 'the consumer did not finish in time'


@pytest.fixture
def make_huey(db, monkeypatch):
    made = []
    # consumer.start() installs signal handlers. Put pytest's back afterwards.
    saved = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM)}
    if POSIX:
        saved[signal.SIGHUP] = signal.getsignal(signal.SIGHUP)

    def _make(timeout):
        huey = SqliteHuey('app', filename=db, utc=False,
                          visibility_timeout=timeout)
        made.append(huey)
        return huey
    yield _make
    for signum, handler in saved.items():
        signal.signal(signum, handler)
    for huey in made:
        huey.storage.close()


def test_09_long_task_runs_once(make_huey):
    huey = make_huey(0.5)
    starts, ends = [], []

    @huey.task()
    def slow():
        starts.append(1)
        time.sleep(2.5)
        ends.append(1)

    slow()
    run_consumer(huey, lambda: ends, settle=0.8)
    assert len(starts) == 1
    assert huey.storage.queue_size() == 0


def test_11_unexpected_error_releases_the_task(make_huey, monkeypatch):
    huey = make_huey(0.4)
    ran = []

    @huey.task()
    def work():
        ran.append(1)
        return 1

    # Storing the result fails once, so execute() itself raises.
    original, failed = huey.storage.put_data, []

    def flaky(*args, **kwargs):
        if not failed:
            failed.append(1)
            raise RuntimeError('disk full')
        return original(*args, **kwargs)
    monkeypatch.setattr(huey.storage, 'put_data', flaky)

    work()
    run_consumer(huey, lambda: len(ran) >= 2, workers=1, settle=0.8)
    assert len(ran) == 2


def test_11_interrupted_task_is_released(make_huey):
    huey = make_huey(0.4)
    ran = []

    @huey.task()
    def work():
        ran.append(1)
        if len(ran) == 1:
            raise KeyboardInterrupt

    work()
    run_consumer(huey, lambda: len(ran) >= 2, workers=1, settle=0.8)
    assert len(ran) == 2


def test_12_failures_and_retries(make_huey):
    huey = make_huey(0.4)
    failing, retried = [], []

    @huey.task()
    def fails():
        failing.append(1)
        raise ValueError('no retries left')

    @huey.task(retries=2)
    def flaky():
        retried.append(1)
        if len(retried) < 3:
            raise ValueError('try again')

    fails()
    flaky()
    run_consumer(huey, lambda: failing and len(retried) >= 3, settle=1.2)
    assert len(failing) == 1
    assert len(retried) == 3
    assert huey.storage.queue_size() == 0


# --- Several processes -------------------------------------------------------

class App(object):
    def __init__(self, tmp_path, db):
        self.log = str(tmp_path / 'events.log')
        self.env = dict(os.environ, DB=db, LOG=self.log)
        self.procs = []

    def start(self, command, **env):
        env = dict(self.env, **{k: str(v) for k, v in env.items()})
        proc = subprocess.Popen(
            [sys.executable, os.path.join(HERE, 'queue_app.py'), command],
            env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            start_new_session=POSIX)
        self.procs.append(proc)
        return proc

    def kill(self, proc):
        if POSIX:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        else:
            proc.kill()
        proc.communicate()

    def events(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as fh:
            return fh.read().split('\n')[:-1]


@pytest.fixture
def app(tmp_path, db):
    app = App(tmp_path, db)
    yield app
    for proc in app.procs:
        if proc.returncode is None:
            app.kill(proc)


def enqueue_job(db, *args):
    huey = SqliteHuey('app', filename=db, utc=False, visibility_timeout=1)

    # Same task name as queue_app.py when it runs as a script.
    def job(name, seconds=0):
        pass
    job.__module__ = '__main__'
    huey.task()(job)(*args)
    huey.storage.close()


WORKER_TYPES = ['thread'] + (['process'] if POSIX else [])


@pytest.mark.parametrize('worker_type', WORKER_TYPES)
def test_10_killed_consumer(app, db, worker_type):
    enqueue_job(db, 'x')
    victim = app.start('consume', HANG=1, LEASE=1, WORKER_TYPE=worker_type)
    assert wait_for(lambda: 'start x' in app.events())
    app.kill(victim)
    app.start('consume', LEASE=1, WORKER_TYPE=worker_type)
    assert wait_for(lambda: 'done x' in app.events())
    time.sleep(1.5)
    assert app.events() == ['start x', 'start x', 'done x']


@pytest.mark.parametrize('worker_type', WORKER_TYPES)
def test_09_slow_consumer_keeps_its_task(app, db, worker_type):
    enqueue_job(db, 'x', 3)
    for _ in range(2):
        app.start('consume', LEASE=0.8, WORKERS=2, WORKER_TYPE=worker_type)
    assert wait_for(lambda: 'done x' in app.events())
    time.sleep(1.2)
    assert app.events() == ['start x', 'done x']


def test_01_processes_never_share_a_task(app, db, open_storage):
    names = ['t%03d' % i for i in range(120)]
    storage = open_storage('app')
    for name in names:
        storage.enqueue(name.encode())
    procs = [app.start('drain', LEASE=LONG) for _ in range(4)]
    claimed = []
    for proc in procs:
        out, err = proc.communicate(timeout=40)
        assert proc.returncode == 0, err.decode()
        claimed.extend(json.loads(out))
    assert sorted(claimed) == names


# --- Databases from the current version --------------------------------------

OLD_SCHEMA = '''
create table kv (queue text not null, key text not null, value blob not null,
  primary key(queue, key));
create table schedule (id integer not null primary key, queue text not null,
  data blob not null, timestamp real not null);
create index schedule_queue_timestamp on schedule (queue, timestamp);
create table task (id integer not null primary key%s, queue text not null,
  data blob not null, priority real not null default 0.0);
create index task_queue_priority_id on task (queue, priority desc, id);
create table counter (queue text not null, key text not null,
  value integer not null default 0, primary key(queue, key));
'''


def old_database(db, rows, strict_fifo=False):
    conn = sqlite3.connect(db)
    conn.executescript(OLD_SCHEMA % (' autoincrement' if strict_fifo else ''))
    conn.executemany('insert into task (queue, data, priority) '
                     'values (?, ?, ?)', rows)
    conn.commit()
    conn.close()


@pytest.mark.parametrize('strict_fifo', [False, True])
def test_13_old_database(db, open_storage, strict_fifo):
    old_database(db, [('q', b'one', 0), ('q', b'two', 3), ('other', b'x', 9)],
                 strict_fifo)
    s = open_storage(timeout=SHORT, strict_fifo=strict_fifo)
    assert items(s) == [b'two', b'one']
    data, receipt = reserve(s)
    assert data == b'two'
    assert s.ack(receipt) is True
    assert reserve(s)[0] == b'one'
    expire()
    assert reserve(s)[0] == b'one'
    assert open_storage('other').queue_size() == 1


def test_13_old_database_opened_by_many(app, db):
    names = ['t%02d' % i for i in range(40)]
    old_database(db, [('app', n.encode(), 0) for n in names])
    procs = [app.start('drain', LEASE=LONG) for _ in range(5)]
    claimed = []
    for proc in procs:
        out, err = proc.communicate(timeout=40)
        assert proc.returncode == 0, err.decode()
        claimed.extend(json.loads(out))
    assert sorted(claimed) == names


class SlowConnection(sqlite3.Connection):
    """Pauses before each transaction, so a gap between checking the table and
    changing it is wide enough for another connection to slip into."""

    @staticmethod
    def pause(sql):
        if sql.strip().lower().startswith('begin'):
            time.sleep(random.uniform(0.01, 0.06))

    def execute(self, sql, *args):
        self.pause(sql)
        return super().execute(sql, *args)

    def cursor(self, *args, **kwargs):
        return super().cursor(SlowCursor)


class SlowCursor(sqlite3.Cursor):
    def execute(self, sql, *args):
        SlowConnection.pause(sql)
        return super().execute(sql, *args)


def test_13_upgrade_has_no_race(db):
    old_database(db, [('q', b'one', 0)])
    barrier, errors = threading.Barrier(8), []

    def opener():
        barrier.wait()
        try:
            SqliteStorage('q', filename=db, visibility_timeout=LONG,
                          factory=SlowConnection).close()
        except Exception as exc:
            errors.append(repr(exc))
    threads = [threading.Thread(target=opener) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert errors == []
    s = SqliteStorage('q', filename=db, visibility_timeout=LONG)
    assert bytes(s.reserve()[0]) == b'one'
    s.close()
