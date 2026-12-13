"""Checks for socket-free HTTP integration fixtures."""

import unittest

from fastapi import FastAPI, Request
from flask import Flask, request
import httpx

from tester_service.client import CommunicationError, TargetClient
from testing.http_server import http_test_environment


class HTTPTestEnvironmentTests(unittest.TestCase):
    def test_asgi_receives_stream_chunks_in_order(self):
        app = FastAPI()

        @app.post("/stream")
        async def read_chunks(request: Request):
            return {
                "chunks": [chunk.decode() async for chunk in request.stream() if chunk],
                "encoding": request.headers.get("transfer-encoding"),
            }

        with (http_test_environment() as environment,
              environment.serve(app) as origin,
              environment.client(base_url=origin) as client):
            response = client.post("/stream", content=iter((b"first", b"second")))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"chunks": ["first", "second"], "encoding": "chunked"})

    def test_urllib_client_keeps_headers_and_multipart_over_wsgi(self):
        app = Flask(__name__)

        @app.post("/system/inspect")
        def inspect_request():
            return {
                "session": request.headers["X-Test-Session-Id"],
                "filename": request.files["file"].filename,
                "body": request.files["file"].read().decode(),
                "payload": request.form["payload"],
            }, 202

        with http_test_environment() as environment, environment.serve_wsgi(app) as origin:
            client = TargetClient(origin + "/system", "session-name", 5)
            response = client.request("POST", "/inspect", fields=(("payload", "text"),),
                                      file=("sample.png", b"test image bytes", "image/png"))
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json(), {
            "session": "session-name", "filename": "sample.png",
            "body": "test image bytes", "payload": "text",
        })

    def test_unregistered_origin_fails_in_both_http_clients(self):
        with http_test_environment() as environment, environment.client() as client:
            with self.assertRaises(httpx.ConnectError):
                client.get("http://unregistered.test/health")
            target = TargetClient("http://unregistered.test", "test", 5)
            with self.assertRaises(CommunicationError):
                target.request("GET", "/health")
