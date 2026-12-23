import json, time, threading, pika
from flask import Flask
from prometheus_client import Counter, make_wsgi_app
from werkzeug.middleware.dispatcher import DispatcherMiddleware

app = Flask(__name__)
app.wsgi_app = DispatcherMiddleware(app.wsgi_app, {"/metrics": make_wsgi_app()})
accepted = Counter("api_requests_accepted_total", "Requests queued")
failed = Counter("api_requests_failed_total", "Requests not queued")
local = threading.local()   # one RabbitMQ connection per thread

def publish(body):
    if getattr(local, "ch", None) is None:
        cred = pika.PlainCredentials("user", "changeme123")
        ch = pika.BlockingConnection(
            pika.ConnectionParameters("rabbitmq", credentials=cred)).channel()
        ch.queue_declare(queue="requests", durable=True)
        ch.confirm_delivery()
        local.ch = ch
    local.ch.basic_publish(exchange="", routing_key="requests", body=body)

@app.post("/checkout")
def checkout():
    body = json.dumps({"t": time.time()})
    for attempt in range(2):        # retry once if an idle connection died
        try:
            publish(body)
            accepted.inc()
            return {"status": "queued"}, 202
        except Exception:
            local.ch = None
    failed.inc()
    return {"status": "error"}, 503

@app.get("/healthz")
def healthz():
    return "ok"
