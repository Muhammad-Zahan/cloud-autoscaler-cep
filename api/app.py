import json, time, threading, logging, pika
from flask import Flask, request
from prometheus_client import Counter, make_wsgi_app
from werkzeug.middleware.dispatcher import DispatcherMiddleware
from opentelemetry import trace
from opentelemetry.propagate import inject, extract
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

provider = TracerProvider(resource=Resource.create({"service.name": "api"}))
provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint="http://jaeger:4318/v1/traces")))
trace.set_tracer_provider(provider)
tracer = trace.get_tracer("api")
logging.basicConfig(level=logging.WARNING, format="%(message)s")
log = logging.getLogger("api")
log.setLevel(logging.INFO)

def jlog(event, span):
    log.info(json.dumps({"ts": time.time(), "service": "api", "event": event,
        "trace_id": format(span.get_span_context().trace_id, "032x")}))

app = Flask(__name__)
app.wsgi_app = DispatcherMiddleware(app.wsgi_app, {"/metrics": make_wsgi_app()})
accepted = Counter("api_requests_accepted_total", "Requests queued")
failed = Counter("api_requests_failed_total", "Requests not queued")
local = threading.local()   # one RabbitMQ connection per thread

def publish(body, headers):
    if getattr(local, "ch", None) is None:
        cred = pika.PlainCredentials("user", "changeme123")
        ch = pika.BlockingConnection(
            pika.ConnectionParameters("rabbitmq", credentials=cred)).channel()
        ch.queue_declare(queue="requests", durable=True)
        ch.confirm_delivery()
        local.ch = ch
    local.ch.basic_publish(exchange="", routing_key="requests", body=body,
                           properties=pika.BasicProperties(headers=headers))

@app.post("/checkout")
def checkout():
    with tracer.start_as_current_span("checkout", context=extract(request.headers)) as span:
        headers = {}
        inject(headers)
        body = json.dumps({"t": time.time()})
        for attempt in range(2):
            try:
                publish(body, headers)
                accepted.inc()
                jlog("queued", span)
                return {"status": "queued"}, 202
            except Exception:
                local.ch = None
        failed.inc()
        jlog("publish_failed", span)
        return {"status": "error"}, 503

@app.get("/healthz")
def healthz():
    return "ok"
