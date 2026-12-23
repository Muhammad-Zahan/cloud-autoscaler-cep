import time, subprocess, urllib.request
from concurrent.futures import ThreadPoolExecutor

N = 1000

def send(_):
    req = urllib.request.Request("http://localhost:5000/checkout", method="POST")
    urllib.request.urlopen(req, timeout=30).read()

def queued():
    out = subprocess.check_output(["kubectl", "exec", "deploy/rabbitmq", "--",
        "rabbitmqctl", "-q", "list_queues", "name", "messages"], text=True)
    for line in out.splitlines():
        parts = line.split()
        if parts and parts[0] == "requests":
            return int(parts[1])
    raise RuntimeError("queue not found: " + out)

start = time.time()
with ThreadPoolExecutor(20) as pool:
    list(pool.map(send, range(N)))
print("sending took", round(time.time() - start, 1), "s")

while (left := queued()) > 0:
    print("left in queue:", left)
    time.sleep(2)
total = time.time() - start
print("total", round(total, 1), "s =", round(N / total, 1), "requests/s")
