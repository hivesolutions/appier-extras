#!/usr/bin/python
# -*- coding: utf-8 -*-

# Hive Appier Framework
# Copyright (c) 2008-2024 Hive Solutions Lda.
#
# This file is part of Hive Appier Framework.
#
# Hive Appier Framework is free software: you can redistribute it and/or modify
# it under the terms of the Apache License as published by the Apache
# Foundation, either version 2.0 of the License, or (at your option) any
# later version.
#
# Hive Appier Framework is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# Apache License for more details.
#
# You should have received a copy of the Apache License along with
# Hive Appier Framework. If not, see <http://www.apache.org/licenses/>.

__author__ = "João Magalhães <joamag@hive.pt>"
""" The author(s) of the module """

__copyright__ = "Copyright (c) 2008-2024 Hive Solutions Lda."
""" The copyright for the module """

__license__ = "Apache License, Version 2.0"
""" The license for the module """

import time
import uuid
import logging
import unittest

import appier
import appier_extras

try:
    import unittest.mock as mock
except ImportError:
    mock = None

try:
    import sentry_sdk
    import sentry_sdk.transport
except ImportError:
    sentry_sdk = None

try:
    import opentelemetry.trace
    import opentelemetry.sdk.trace
    import opentelemetry.sdk.trace.export
    import opentelemetry.sdk.trace.export.in_memory_span_exporter
except ImportError:
    opentelemetry = None

DSN = "https://public@sentry.example.com/1"
""" The DSN used in the tests, never contacted as the events
are kept by the test transport and the spans in memory """


if sentry_sdk:

    class SentryTransport(sentry_sdk.transport.Transport):
        def __init__(self, *args, **kwargs):
            sentry_sdk.transport.Transport.__init__(self, *args, **kwargs)
            self.envelopes = []

        def capture_envelope(self, envelope):
            self.envelopes.append(envelope)


class SentryApp(appier.App):
    def routes(self):
        return [
            ("GET", "/hello", self.hello),
            ("GET", "/fail", self.fail),
            ("GET", "/missing", self.missing),
            ("GET", "/forbidden", self.forbidden),
            ("GET", "/upstream", self.upstream),
        ]

    def hello(self):
        return "hello"

    def fail(self):
        raise appier.OperationalError(message="failure")

    def missing(self):
        raise appier.NotFoundError(message="missing")

    def forbidden(self):
        raise appier.OperationalError(message="forbidden", code=403)

    def upstream(self):
        raise appier.HTTPError(None, code=401, message="expired key", extended=False)


class SentryPartTest(unittest.TestCase):
    def setUp(self):
        self.transport = SentryTransport() if sentry_sdk else None
        self.app = self._app()

    def tearDown(self):
        self.app.unload()

    def test_init(self):
        part = appier_extras.SentryPart()
        self.assertEqual(part.dsn, None)
        self.assertEqual(part.environment, None)
        self.assertEqual(part.release, None)
        self.assertEqual(part.traces_sample_rate, 0.1)
        self.assertEqual(part.soft, False)
        self.assertEqual(part.logs, True)
        self.assertEqual(part.propagation_targets, [])
        self.assertEqual(part.transport, None)

        appier.conf_s("SENTRY_DSN", DSN)
        appier.conf_s("SENTRY_TRACES_SAMPLE_RATE", "0.5")
        appier.conf_s("SENTRY_SOFT", "1")
        appier.conf_s("SENTRY_PROPAGATION_TARGETS", "hive.pt;bemisc.com")
        try:
            part = appier_extras.SentryPart(dsn="https://other@sentry.example.com/2")
        finally:
            appier.conf_r("SENTRY_DSN")
            appier.conf_r("SENTRY_TRACES_SAMPLE_RATE")
            appier.conf_r("SENTRY_SOFT")
            appier.conf_r("SENTRY_PROPAGATION_TARGETS")

        self.assertEqual(part.dsn, DSN)
        self.assertEqual(part.traces_sample_rate, 0.5)
        self.assertEqual(part.soft, True)
        self.assertEqual(part.propagation_targets, ["hive.pt", "bemisc.com"])

    def test_version(self):
        self.assertEqual(self.app.sentry_part.version(), appier_extras.VERSION)

    def test_info(self):
        info = self.app.sentry_part.info()

        self.assertEqual(info["name"], "sentry")
        self.assertEqual(info["enabled"], True if self.app.sentry_part._sdk else False)
        self.assertEqual(info["traces_sample_rate"], 0.0)
        self.assertEqual("dsn" in info, False)

        info = appier_extras.SentryPart(dsn=DSN).info()
        self.assertEqual(info["enabled"], False)

    def test_load(self):
        app = self._app(dsn=None)
        try:
            self.assertEqual(app.sentry_part._sdk, None)

            response = app.get("/fail")
            self.assertEqual(response.code, 500)

            self.assertEqual(app.sentry_part.flush(), None)
        finally:
            app.unload()

        if not self._ensure_sdk():
            return

        self.assertEqual(self.app.sentry_part._sdk, sentry_sdk)
        self.assertEqual(self.app.sentry_part._client, sentry_sdk.get_client())
        self.assertEqual(sentry_sdk.get_client().options["dsn"], DSN)
        self.assertEqual(sentry_sdk.get_client().options["default_integrations"], False)
        self.assertEqual(
            sentry_sdk.get_client().options["trace_propagation_targets"], []
        )

    def test_unload(self):
        self._ensure_sdk()

        client = sentry_sdk.get_client()
        self.app.unload()
        self.assertEqual(self.app.sentry_part._sdk, None)
        self.assertEqual(self.app.sentry_part._client, None)
        self.assertEqual(client.transport, None)
        self.assertEqual(appier_extras.parts.sentry.tracing.EXPORTER.exporter, None)
        self.assertEqual(appier_extras.parts.sentry.tracing.EXPORTER.attributes, {})
        self.assertEqual(appier_extras.parts.sentry.part.OWNER, None)

        self.app.sentry_part.exception(appier.OperationalError(message="failure"))
        self.assertEqual(self._events(), [])

        self.app = self._app()
        app = self._app()
        try:
            client = sentry_sdk.get_client()
            self.app.unload()
            self.assertNotEqual(client.transport, None)
            self.assertEqual(appier_extras.parts.sentry.part.OWNER, app.sentry_part)
        finally:
            app.unload()

        self.app = self._app()

    def test_before_request(self):
        part = self.app.sentry_part
        part.before_request()
        self.assertEqual(part._local.request, True)

    def test_finally_request(self):
        part = self.app.sentry_part
        part.before_request()
        part.finally_request()
        self.assertEqual(part._local.request, False)

    def test_exception(self):
        self._ensure_sdk()

        response = self.app.get(
            "/fail",
            headers=[
                ("Cookie", "sid=secret"),
                ("Authorization", "Basic dXNlcm5hbWU6c2VjcmV0"),
                ("X-Forwarded-For", "10.0.0.1"),
                ("Cf-Connecting-Ip", "10.0.0.2"),
                ("Referer", "https://shop.example.com/reset?token=secret#top"),
                ("User-Agent", "appier-test"),
            ],
            query="page=1&token=secret&code=oauth&SECRET",
        )
        self.assertEqual(response.code, 500)

        error_id = response.headers["X-Error-Id"]
        events = self._events()
        self.assertEqual(len(events), 1)

        event = events[0]
        self.assertEqual(event["event_id"], uuid.UUID(error_id).hex)
        self.assertEqual(event["tags"]["error_id"], error_id)
        self.assertEqual(event["tags"]["http.status_code"], "500")
        if hasattr(appier, "telemetry"):
            self.assertEqual(event["tags"]["http.route"], "/fail")
        self.assertEqual(
            event["transaction"],
            "GET /fail" if hasattr(appier, "telemetry") else "GET",
        )
        self.assertEqual(event["release"], "SentryApp")

        request = event["request"]
        self.assertEqual(request["method"], "GET")
        self.assertEqual(request["url"].endswith("/fail"), True)
        self.assertEqual(
            request["query_string"],
            "page=1&token=[Filtered]&code=[Filtered]&[Filtered]",
        )
        self.assertEqual(request["headers"]["Cookie"], "[Filtered]")
        self.assertEqual(request["headers"]["Authorization"], "[Filtered]")
        self.assertEqual(request["headers"]["X-Forwarded-For"], "[Filtered]")
        self.assertEqual(request["headers"]["Cf-Connecting-Ip"], "[Filtered]")
        self.assertEqual(
            request["headers"]["Referer"], "https://shop.example.com/reset"
        )
        self.assertEqual(request["headers"]["User-Agent"], "appier-test")
        self.assertEqual("data" in request, False)
        self.assertEqual("cookies" in request, False)

        exception = event["exception"]["values"][-1]
        self.assertEqual(exception["type"], "OperationalError")
        self.assertEqual(exception["value"], "failure")
        self.assertEqual(exception["mechanism"]["type"], "appier")
        self.assertEqual(exception["mechanism"]["handled"], False)
        frame = exception["stacktrace"]["frames"][-1]
        self.assertEqual(frame["function"], "fail")
        self.assertEqual("vars" in frame, False)

        response = self.app.get("/missing")
        self.assertEqual(response.code, 404)

        response = self.app.get("/forbidden")
        self.assertEqual(response.code, 403)

        response = self.app.get("/unknown")
        self.assertEqual(response.code, 404)

        self.assertEqual(len(self._events()), 1)

        response = self.app.get("/upstream")
        self.assertEqual(response.code, 401)

        events = self._events()
        self.assertEqual(len(events), 2)
        self.assertEqual(events[1]["tags"]["http.status_code"], "401")
        self.assertEqual(events[1]["exception"]["values"][-1]["type"], "HTTPError")

        def capture_exception(exception):
            raise ValueError("capture")

        self.app.sentry_part.capture_exception = capture_exception
        response = self.app.get("/fail")
        self.assertEqual(response.code, 500)
        self.assertNotEqual(response.headers.get("X-Error-Id", None), None)
        del self.app.sentry_part.capture_exception

        self.app.unload()
        self.app = self._app(soft=True)

        response = self.app.get("/missing")
        self.assertEqual(response.code, 404)

        response = self.app.get("/forbidden")
        self.assertEqual(response.code, 403)

        events = self._events()
        self.assertEqual(len(events), 4)
        self.assertEqual(events[2]["tags"]["http.status_code"], "404")
        self.assertEqual(events[3]["tags"]["http.status_code"], "403")

    def test_exception_background(self):
        self._ensure_sdk()

        if not hasattr(appier, "telemetry"):
            self.skipTest("Appier without background errors reporting")

        thread = appier.ExecutionThread()

        def failure():
            raise appier.OperationalError(message="background")

        def missing():
            raise appier.NotFoundError(message="missing")

        thread.insert_work(failure, target_time=time.time() - 2)
        thread.insert_work(
            missing,
            target_time=time.time() - 1,
            callback=lambda error=None: thread.stop(),
        )
        thread.run()

        events = self._events()
        self.assertEqual(len(events), 2)
        self.assertEqual(events[1]["exception"]["values"][-1]["value"], "missing")
        self.assertEqual(events[0]["exception"]["values"][-1]["value"], "background")
        self.assertEqual("request" in events[0], False)
        self.assertEqual("transaction" in events[0], False)
        self.assertEqual(
            events[0]["exception"]["values"][-1]["stacktrace"]["frames"][-1][
                "function"
            ],
            "failure",
        )

    def test_child(self):
        self._ensure_sdk()

        client = sentry_sdk.get_client()
        self.app.trigger("child")
        self.assertNotEqual(sentry_sdk.get_client(), client)

        response = self.app.get("/fail")
        self.assertEqual(response.code, 500)
        self.assertEqual(len(self._events()), 1)

        client.close()

    def test_stop(self):
        self._ensure_sdk()

        self.app.logger.info("hello %s", "world")
        self.assertEqual(self._logs(), [])

        self.app.trigger("stop")

        logs = self._logs()
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["body"], "hello world")

    def test_flush(self):
        self._ensure_sdk()

        self.app.logger.warning(
            "hello",
            extra=dict(password="secret", page=1, data=dict(card_number="4111")),
        )
        self.app.logger.error("problem")
        self.app.logger.debug("debug")
        logging.getLogger("httpx").warning("GET https://api.example.com/?key=secret")
        self.app.sentry_part.flush()

        logs = self._logs()
        self.assertEqual(len(logs), 2)
        self.assertEqual(logs[0]["body"], "hello")
        self.assertEqual(logs[0]["level"], "warn")
        self.assertEqual(logs[0]["attributes"]["password"]["value"], "[Filtered]")
        self.assertEqual(logs[0]["attributes"]["page"]["value"], 1)
        self.assertEqual("4111" in str(logs[0]["attributes"]["data"]), False)
        self.assertEqual("code.function.name" in logs[0]["attributes"], True)
        self.assertEqual(logs[1]["body"], "problem")
        self.assertEqual(logs[1]["level"], "error")
        self.assertEqual(self._events(), [])

    def test_capture_exception(self):
        app = self._app(dsn=None)
        try:
            result = app.sentry_part.capture_exception(Exception("disabled"))
            self.assertEqual(result, None)
        finally:
            app.unload()

        self._ensure_sdk()

        try:
            raise Exception("raised")
        except Exception as exception:
            error = exception

        error.uid = "11111111-2222-3333-4444-555555555555"
        self.app.sentry_part.capture_exception(error)

        error = Exception("invalid")
        error.uid = "invalid"
        self.app.sentry_part.capture_exception(error)

        error = Exception("created")
        self.app.sentry_part.capture_exception(error)

        error = Exception("upper")
        error.uid = "AAAAAAAA-2222-3333-4444-555555555555"
        self.app.sentry_part.capture_exception(error)

        error = appier.OperationalError(message="appier")
        self.app.sentry_part.capture_exception(error)

        events = self._events()
        self.assertEqual(len(events), 5)
        self.assertEqual(events[0]["event_id"], "11111111222233334444555555555555")
        self.assertEqual(
            events[0]["tags"]["error_id"], "11111111-2222-3333-4444-555555555555"
        )
        self.assertEqual(
            events[0]["exception"]["values"][-1]["stacktrace"]["frames"][-1][
                "function"
            ],
            "test_capture_exception",
        )
        self.assertNotEqual(events[1]["event_id"], "invalid")
        self.assertEqual(events[1]["tags"]["error_id"], "invalid")
        self.assertEqual(events[2]["exception"]["values"][-1]["value"], "created")
        self.assertEqual("error_id" in events[2]["tags"], False)
        self.assertEqual(events[3]["event_id"], "aaaaaaaa222233334444555555555555")
        self.assertEqual(events[4]["event_id"], error.uid.hex)
        self.assertEqual(events[4]["tags"]["error_id"], str(error.uid))

    def test__init(self):
        self._ensure_sdk()

        options = sentry_sdk.get_client().options
        integrations = [
            integration.__class__.__name__ for integration in options["integrations"]
        ]
        self.assertEqual(integrations, ["DedupeIntegration", "LoggingIntegration"])
        self.assertEqual(options["data_collection"]["user_info"], False)
        self.assertEqual(options["data_collection"]["stack_frame_variables"], False)

        self.app.unload()
        self.app = self._app(logs=False, environment="test", release="sentry@1.0.0")

        options = sentry_sdk.get_client().options
        integrations = [
            integration.__class__.__name__ for integration in options["integrations"]
        ]
        self.assertEqual(integrations, ["DedupeIntegration"])
        self.assertEqual(options["environment"], "test")
        self.assertEqual(options["release"], "sentry@1.0.0")

        with mock.patch.object(sentry_sdk, "VERSION", "2.40.0"):
            self.assertEqual(self.app.sentry_part._init(), None)

        part = appier_extras.SentryPart(dsn="not a dsn", traces_sample_rate=0.0)
        app = SentryApp(parts=(part,), level=logging.INFO)
        try:
            self.assertEqual(app.sentry_part._sdk, None)
            self.assertEqual(app.sentry_part.info()["enabled"], False)

            response = app.get("/fail")
            self.assertEqual(response.code, 500)
        finally:
            app.unload()

    def test__traces(self):
        self._ensure_sdk()

        self.assertEqual(self.app.sentry_part._traces(), None)

        self.app.sentry_part.traces_sample_rate = 10.0
        self.assertEqual(self.app.sentry_part._traces(), None)

        if not opentelemetry or not hasattr(appier, "telemetry"):
            self.app.sentry_part.traces_sample_rate = 0.5
            self.assertEqual(self.app.sentry_part._traces(), None)
            return

        tracing = appier_extras.parts.sentry.tracing
        exporter_m = opentelemetry.sdk.trace.export.in_memory_span_exporter
        exporter = exporter_m.InMemorySpanExporter()

        self.app.unload()
        self.app = self._app(
            environment="testing",
            release="sentry@1.0.0",
            traces_sample_rate=1.0,
            propagation_targets=["hive.pt"],
        )
        tracing.EXPORTER.exporter = exporter
        try:
            self.assertEqual(appier.telemetry.TARGETS, ["hive.pt"])
            self.assertEqual(
                opentelemetry.trace.get_tracer_provider(), tracing.PROVIDER
            )
            self.assertEqual(tracing.SAMPLER.rate, 1.0)

            response = self.app.get(
                "/fail",
                headers=[("X-Forwarded-For", "10.0.0.1"), ("User-Agent", "agent")],
            )
            self.assertEqual(response.code, 500)
            self.app.sentry_part.flush()

            spans = exporter.get_finished_spans()
            server = [span for span in spans if span.name == "GET /fail"][-1]
            self.assertEqual("client.address" in server.attributes, False)
            self.assertEqual("user_agent.original" in server.attributes, False)
            self.assertEqual("url.path" in server.attributes, False)
            self.assertEqual(server.attributes["http.route"], "/fail")
            self.assertEqual(server.attributes["sentry.environment"], "testing")
            self.assertEqual(server.attributes["sentry.release"], "sentry@1.0.0")
            self.assertEqual(server.events, ())
            self.assertEqual(server.status.description, None)
            self.assertEqual(
                server.resource.attributes["service.name"], self.app.name_b
            )

            tracer = opentelemetry.trace.get_tracer("test")
            with tracer.start_as_current_span(
                "orphan", kind=opentelemetry.trace.SpanKind.CLIENT
            ):
                pass
            with tracer.start_as_current_span("job"):
                with tracer.start_as_current_span(
                    "query", kind=opentelemetry.trace.SpanKind.CLIENT
                ):
                    pass
            self.app.sentry_part.flush()
            names = [span.name for span in exporter.get_finished_spans()]
            self.assertEqual("orphan" in names, False)
            self.assertEqual("job" in names, True)
            self.assertEqual("query" in names, True)

            event = self._events()[0]
            self.assertEqual(
                event["contexts"]["trace"]["trace_id"],
                format(server.context.trace_id, "032x"),
            )

            self.app.sentry_part.traces_sample_rate = 0.5
            self.app.sentry_part._traces()
            self.assertEqual(tracing.SAMPLER.rate, 0.5)

            provider = tracing.PROVIDER
            tracing.PROVIDER = None
            try:
                self.app.sentry_part.traces_sample_rate = 0.25
                self.app.sentry_part._traces()
                self.assertEqual(tracing.SAMPLER.rate, 0.5)
                self.assertEqual(tracing.PROVIDERS.count(provider), 1)
            finally:
                tracing.PROVIDER = provider
        finally:
            exporter.shutdown()

    def test__instrument(self):
        try:
            import opentelemetry.instrumentation.pymongo as pymongo_m
        except Exception:
            self.assertEqual(self.app.sentry_part._instrument(), None)
            return

        instrumentor = pymongo_m.PymongoInstrumentor()
        is_instrumented = instrumentor.is_instrumented_by_opentelemetry
        try:
            self.app.sentry_part._instrument()
            self.assertEqual(instrumentor.is_instrumented_by_opentelemetry, True)

            self.app.sentry_part._instrument()
            self.assertEqual(instrumentor.is_instrumented_by_opentelemetry, True)
        finally:
            if not is_instrumented:
                instrumentor.uninstrument()

    def test__flush_traces(self):
        part = self.app.sentry_part
        part._provider = None
        self.assertEqual(part._flush_traces(), None)

    def test__release(self):
        part = self.app.sentry_part
        self.assertEqual(part._release(), "SentryApp")

        self.app.version = "1.2.3"
        self.assertEqual(part._release(), "SentryApp@1.2.3")

    def test__event_id(self):
        part = self.app.sentry_part
        self.assertEqual(
            part._event_id(uuid.UUID("11111111-2222-3333-4444-555555555555")),
            "11111111222233334444555555555555",
        )
        self.assertEqual(
            part._event_id("AAAAAAAA-2222-3333-4444-555555555555"),
            "aaaaaaaa222233334444555555555555",
        )
        self.assertEqual(part._event_id("invalid"), None)
        self.assertEqual(part._event_id(1.5), None)

    def test__is_soft(self):
        part = self.app.sentry_part
        self.assertEqual(part._is_soft(Exception(), is_soft=True), True)
        self.assertEqual(part._is_soft(Exception()), False)
        self.assertEqual(part._is_soft(appier.NotFoundError(message="missing")), True)
        self.assertEqual(part._is_soft(appier.OperationalError(code=403)), True)
        self.assertEqual(part._is_soft(appier.OperationalError(code=500)), False)
        self.assertEqual(part._is_soft(appier.OperationalError(code=None)), False)
        self.assertEqual(part._is_soft(appier.OperationalError(code="400")), False)
        self.assertEqual(
            part._is_soft(appier.HTTPError(None, code=401, extended=False)), False
        )

    def test__request(self):
        part = self.app.sentry_part
        request = appier.Request(
            method="GET",
            path="/path",
            query="page=1&token=secret",
            scheme="https",
            environ=dict(SERVER_PORT="None"),
        )
        request.in_headers["Host"] = "shop.example.com"
        request.in_headers["Cookie"] = "sid=secret"

        result = part._request(request)
        self.assertEqual(result["method"], "GET")
        self.assertEqual(result["url"], "https://shop.example.com/path")
        self.assertEqual(result["query_string"], "page=1&token=[Filtered]")
        self.assertEqual(result["headers"]["Cookie"], "[Filtered]")

        request.in_headers["X-Forwarded-Host"] = "proxy.example.com"
        result = part._request(request)
        self.assertEqual(result["url"], "https://proxy.example.com/path")

        request = appier.Request(method="GET", path="/path", environ=dict())
        self.assertEqual(part._request(request)["url"], "http:///path")

    def test__header(self):
        part = self.app.sentry_part
        self.assertEqual(part._header("Authorization", "Basic secret"), "[Filtered]")
        self.assertEqual(
            part._header("Referer", "https://example.com/path?token=secret#top"),
            "https://example.com/path",
        )
        self.assertEqual(part._header("X-Original-Url", "/oauth?code=secret"), "/oauth")
        self.assertEqual(part._header("Referer", ""), "")
        self.assertEqual(part._header("User-Agent", "agent"), "agent")

    def test__query(self):
        part = self.app.sentry_part
        self.assertEqual(part._query(None), "")
        self.assertEqual(part._query("page=1"), "page=1")
        self.assertEqual(
            part._query("page=1&api_key=secret&sid&Email=a%40b.com&code=secret"),
            "page=1&api_key=[Filtered]&[Filtered]&Email=[Filtered]&code=[Filtered]",
        )
        self.assertEqual(
            part._query("%74oken=secret&page=1"), "%74oken=[Filtered]&page=1"
        )

    def test__before_send_log(self):
        part = self.app.sentry_part
        logger = self.app.logger.name

        self.assertEqual(part._before_send_log(dict(body="hello"), {}), None)

        log = dict(attributes={"logger.name": "httpx"})
        self.assertEqual(part._before_send_log(log, {}), None)

        log = dict(
            attributes={
                "logger.name": logger,
                "code.function.name": "hello",
                "token": "secret",
                "page": 1,
                "data": dict(password="secret", items=[dict(card="4111")]),
            }
        )
        result = part._before_send_log(log, {})
        self.assertEqual(
            result["attributes"],
            {
                "logger.name": logger,
                "code.function.name": "hello",
                "token": "[Filtered]",
                "page": 1,
                "data": dict(password="[Filtered]", items=[dict(card="[Filtered]")]),
            },
        )

        log = dict(
            body="Password: root",
            attributes={
                "logger.name": logger,
                "sentry.message.template": "Password: %s",
                "sentry.message.parameter.0": "root",
            },
        )
        result = part._before_send_log(log, {})
        self.assertEqual(result["body"], "Password: [Filtered]")
        self.assertEqual(
            result["attributes"],
            {"logger.name": logger, "sentry.message.template": "Password: %s"},
        )

        log = dict(
            body="Order 1 loaded",
            attributes={"logger.name": logger, "sentry.message.parameter.0": 1},
        )
        result = part._before_send_log(log, {})
        self.assertEqual(result["body"], "Order 1 loaded")
        self.assertEqual(result["attributes"]["sentry.message.parameter.0"], 1)

    def test__message(self):
        part = self.app.sentry_part
        self.assertEqual(part._message("Password: root"), "Password: [Filtered]")
        self.assertEqual(part._message("Secret Key: 3f2a"), "Secret Key: [Filtered]")
        self.assertEqual(part._message("Username: root"), "Username: root")
        self.assertEqual(
            part._message("GET https://example.com/?api_key=secret&page=1"),
            "GET https://example.com/?api_key=[Filtered]&page=1",
        )
        self.assertEqual(
            part._message("Problem: token=secret retrying"),
            "Problem: token=[Filtered] retrying",
        )
        self.assertEqual(part._message("Password: &secret"), "Password: [Filtered]")
        self.assertEqual(
            part._message("Password: part&secret;more, end"), "Password: [Filtered]"
        )
        self.assertEqual(
            part._message("Password: secret\nUsername: root"),
            "Password: [Filtered]\nUsername: root",
        )
        self.assertEqual(part._message("token=a,b;c&page=1"), "token=[Filtered]&page=1")
        self.assertEqual(
            part._message("Password: token=secret"), "Password: [Filtered]"
        )
        self.assertEqual(part._message("Time: 12:30:45"), "Time: 12:30:45")
        self.assertEqual(part._message("Token:"), "Token:")
        self.assertEqual(part._message(""), "")

    def test__is_logger(self):
        part = self.app.sentry_part
        logger = self.app.logger.name
        self.assertEqual(part._is_logger(logger), True)
        self.assertEqual(part._is_logger(logger + ".child"), True)
        self.assertEqual(part._is_logger(logger + "x"), False)
        self.assertEqual(part._is_logger("httpx"), False)
        self.assertEqual(part._is_logger(None), False)

    def test__filter(self):
        part = self.app.sentry_part
        self.assertEqual(part._filter("token", "secret"), "[Filtered]")
        self.assertEqual(
            part._filter("data", dict(page=1, key="secret")),
            dict(page=1, key="[Filtered]"),
        )
        self.assertEqual(
            part._filter("items", (dict(pwd="secret"), 1)),
            [dict(pwd="[Filtered]"), 1],
        )
        self.assertEqual(part._filter(1, "value"), "value")

    def test__is_sensitive(self):
        part = self.app.sentry_part
        self.assertEqual(part._is_sensitive("Authorization"), True)
        self.assertEqual(part._is_sensitive("X-Api-Key"), True)
        self.assertEqual(part._is_sensitive("X-Real-Ip"), True)
        self.assertEqual(part._is_sensitive("Cf-Connecting-Ip"), True)
        self.assertEqual(part._is_sensitive("card_number"), True)
        self.assertEqual(part._is_sensitive("code"), True)
        self.assertEqual(part._is_sensitive("SAMLResponse"), True)
        self.assertEqual(part._is_sensitive("User-Agent"), False)
        self.assertEqual(part._is_sensitive("page"), False)

    def _app(self, dsn=DSN, **kwargs):
        kwargs["traces_sample_rate"] = kwargs.get("traces_sample_rate", 0.0)
        part = appier_extras.SentryPart(dsn=dsn, transport=self.transport, **kwargs)
        return SentryApp(parts=(part,), level=logging.INFO)

    def _ensure_sdk(self):
        if not self.app.sentry_part._sdk:
            self.skipTest("Sentry SDK (3.x) not available")
        return True

    def _events(self):
        if not self.transport:
            return []
        events = [envelope.get_event() for envelope in self.transport.envelopes]
        return [event for event in events if event]

    def _logs(self):
        if not self.transport:
            return []
        logs = []
        for envelope in self.transport.envelopes:
            for item in envelope.items:
                if not item.type == "log":
                    continue
                logs.extend(item.payload.json["items"])
        return logs
