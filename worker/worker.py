import os, time, pika
from prometheus_client import start_http_server, Counter, Histogram

COLD_START = int(os.getenv("COLD_START_SECONDS", "45"))
WORK_MS = int(os.getenv("WORK_MS", "20"))
HOST = os.getenv("RABBIT_HOST", "rabbitmq")
USER = os.getenv("RABBIT_USER", "user")
PASS = os.getenv("RABBIT_PASS", "changeme123")

time.sleep(COLD_START)          # imitates the 45 s cold start
start_http_server(8000)         # metrics port; readiness waits for this

done = Counter("requests_done_total", "Requests processed")
lat = Histogram("request_seconds", "Processing time")

conn = pika.BlockingConnection(
    pika.ConnectionParameters(HOST, credentials=pika.PlainCredentials(USER, PASS)))
ch = conn.channel()
ch.queue_declare(queue="requests", durable=True)
ch.basic_qos(prefetch_count=1)

def handle(ch, method, props, body):
    with lat.time():
        time.sleep(WORK_MS / 1000)
    done.inc()
    ch.basic_ack(method.delivery_tag)

ch.basic_consume(queue="requests", on_message_callback=handle)
ch.start_consuming()