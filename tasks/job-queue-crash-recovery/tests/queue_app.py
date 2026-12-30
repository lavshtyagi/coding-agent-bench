"""Small huey application that the hidden tests start as separate processes."""
import json
import os
import sys
import time

from huey import SqliteHuey

LEASE = float(os.environ.get('LEASE', '1'))
huey = SqliteHuey('app', filename=os.environ['DB'], utc=False,
                  visibility_timeout=LEASE)


def log(event, name):
    # One short O_APPEND write per event, so lines never interleave.
    fd = os.open(os.environ['LOG'], os.O_WRONLY | os.O_APPEND | os.O_CREAT)
    try:
        os.write(fd, ('%s %s\n' % (event, name)).encode())
    finally:
        os.close(fd)


@huey.task()
def job(name, seconds=0):
    log('start', name)
    time.sleep(60 if os.environ.get('HANG') else seconds)
    log('done', name)


def consume():
    consumer = huey.create_consumer(
        workers=int(os.environ.get('WORKERS', '1')), periodic=False,
        worker_type=os.environ.get('WORKER_TYPE', 'thread'),
        initial_delay=0.05, max_delay=0.05, health_check_interval=1)
    consumer.run()


def drain():
    claimed = []
    while True:
        data, receipt = huey.storage.reserve()
        if data is None:
            break
        assert huey.storage.ack(receipt)
        claimed.append(bytes(data).decode())
    print(json.dumps(claimed))


if __name__ == '__main__':
    {'consume': consume, 'drain': drain}[sys.argv[1]]()
