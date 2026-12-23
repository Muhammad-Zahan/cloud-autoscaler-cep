import urllib.request
from opentelemetry import trace
from opentelemetry.propagate import inject
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

provider = TracerProvider(resource=Resource.create({"service.name": "load-generator"}))
provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint="http://localhost:4318/v1/traces")))
trace.set_tracer_provider(provider)

with trace.get_tracer("load").start_as_current_span("send-checkout"):
    headers = {}
    inject(headers)
    req = urllib.request.Request("http://localhost:5000/checkout", method="POST", headers=headers)
    print(urllib.request.urlopen(req, timeout=30).read())
provider.shutdown()
