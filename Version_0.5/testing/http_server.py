"""Route integration-test HTTP requests directly to ASGI and WSGI apps."""

from contextlib import contextmanager
from email.message import Message
from io import BytesIO
from unittest.mock import patch
from urllib.error import URLError

from anyio.from_thread import start_blocking_portal
import httpx


class _AsyncRequestStream(httpx.AsyncByteStream):
    def __init__(self, stream):
        self.stream = stream

    async def __aiter__(self):
        for chunk in self.stream:
            yield chunk


class _OpenerResponse(BytesIO):
    def __init__(self, response):
        super().__init__(response.content)
        self.code = response.status_code
        self.headers = Message()
        for name, value in response.headers.multi_items():
            self.headers[name] = value


class _RoutingTransport(httpx.BaseTransport):
    def __init__(self, environment):
        self.environment = environment

    def handle_request(self, request):
        return self.environment.dispatch(request)


async def _send_asgi(transport, request):
    # Preserve packet boundaries supplied by tests of streamed request bodies.
    inbound = httpx.Request(request.method, request.url, headers=request.headers,
                            stream=_AsyncRequestStream(request.stream))
    response = await transport.handle_async_request(inbound)
    try:
        contents = await response.aread()
        return httpx.Response(response.status_code, headers=response.headers,
                              stream=httpx.ByteStream(contents), extensions=response.extensions)
    finally:
        await response.aclose()


class _HTTPTestEnvironment:
    def __init__(self, portal):
        self.portal = portal
        self.routes = {}
        self.next_origin = 0

    @contextmanager
    def _register(self, transport):
        self.next_origin += 1
        origin = f"http://service-{self.next_origin}.test"
        url = httpx.URL(origin)
        key = url.scheme, url.netloc
        self.routes[key] = transport
        try:
            yield origin
        finally:
            del self.routes[key]

    @contextmanager
    def serve(self, app):
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False,
                                         client=("terminal.test", 8080))
        with self.portal.wrap_async_context_manager(app.router.lifespan_context(app)):
            with self._register(transport) as origin:
                yield origin

    @contextmanager
    def serve_wsgi(self, app):
        with httpx.WSGITransport(app=app, raise_app_exceptions=False,
                                 remote_addr="terminal.test") as transport:
            with self._register(transport) as origin:
                yield origin

    def dispatch(self, request):
        transport = self.routes.get((request.url.scheme, request.url.netloc))
        if transport is None:
            raise httpx.ConnectError("No application registered for this test origin.", request=request)
        if isinstance(transport, httpx.ASGITransport):
            return self.portal.call(_send_asgi, transport, request)
        return transport.handle_request(request)

    def client(self, **options):
        options.setdefault("trust_env", False)
        return httpx.Client(transport=_RoutingTransport(self), **options)

    def open(self, request, timeout):
        # Adapt only the opener so TargetClient still does its usual request
        # preparation, multipart handling, and response validation.
        try:
            with self.client(timeout=timeout, trust_env=False) as client:
                response = client.request(request.method, request.full_url,
                                          content=request.data, headers=request.header_items())
                return _OpenerResponse(response)
        except httpx.RequestError as exc:
            raise URLError(str(exc)) from exc


@contextmanager
def http_test_environment():
    """Supply isolated virtual origins and forbid connections to other hosts."""
    with start_blocking_portal() as portal:
        environment = _HTTPTestEnvironment(portal)
        with patch("tester_service.client.build_opener", return_value=environment):
            yield environment
