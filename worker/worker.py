import os, time, json, logging, pika
from prometheus_client import start_http_server, Counter, Histogram
from opentelemetry import trace
from opentelemetry.propagate import extract
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

COLD_START = int(os.getenv("COLD_START_SECONDS", "45"))
WORK_MS = int(os.getenv("WORK_MS", "20"))
HOST = os.getenv("RABBIT_HOST", "rabbitmq")
USER = os.getenv("RABBIT_USER", "user")
PASS = os.getenv("RABBIT_PASS", "changeme123")

time.sleep(COLD_START)          # imitates the 45 s cold start
start_http_server(8000)         # metrics port; readiness waits for this

provider = TracerProvider(resource=Resource.create({"service.name": "worker"}))
provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint="http://jaeger:4318/v1/traces")))
trace.set_tracer_provider(provider)
tracer = trace.get_tracer("worker")
logging.basicConfig(level=logging.WARNING, format="%(message)s")
log = logging.getLogger("worker")
log.setLevel(logging.INFO)

done = Counter("requests_done_total", "Requests processed")
lat = Histogram("request_seconds", "Processing time")
e2e = Histogram("request_e2e_seconds", "Arrival to completion",
                buckets=(.05, .1, .2, .3, .5, 1, 2, 5, 10, 30, 60))

def handle(ch, method, props, body):
    with tracer.start_as_current_span("process", context=extract(props.headers or {})) as span:
        with lat.time():
            time.sleep(WORK_MS / 1000)
        if body.startswith(b"{"):
            waited = time.time() - json.loads(body)["t"]
            e2e.observe(waited)
            span.set_attribute("e2e_seconds", waited)
        done.inc()
        ch.basic_ack(method.delivery_tag)
        log.info(json.dumps({"ts": time.time(), "service": "worker", "event": "done",
            "trace_id": format(span.get_span_context().trace_id, "032x")}))

def consume_forever():
    retry_seconds = 1
    credentials = pika.PlainCredentials(USER, PASS)
    while True:
        conn = None
        try:
            conn = pika.BlockingConnection(
                pika.ConnectionParameters(HOST, credentials=credentials,
                                          connection_attempts=1, socket_timeout=5))
            ch = conn.channel()
            ch.queue_declare(queue="requests", durable=True)
            ch.basic_qos(prefetch_count=10)
            ch.basic_consume(queue="requests", on_message_callback=handle)
            retry_seconds = 1
            log.info(json.dumps({"ts": time.time(), "service": "worker",
                                 "event": "broker_connected"}))
            ch.start_consuming()
        except (pika.exceptions.AMQPError, OSError) as exc:
            log.warning(json.dumps({"ts": time.time(), "service": "worker",
                                    "event": "broker_disconnected", "error": str(exc),
                                    "retry_seconds": retry_seconds}))
        finally:
            if conn is not None:
                try:
                    conn.close()
                except pika.exceptions.AMQPError:
                    pass
        time.sleep(retry_seconds)
        retry_seconds = min(retry_seconds * 2, 10)


consume_forever()
