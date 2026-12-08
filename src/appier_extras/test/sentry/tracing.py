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

import unittest

import appier_extras

try:
    import opentelemetry.trace
    import opentelemetry.sdk.trace
    import opentelemetry.sdk.trace.export
    import opentelemetry.sdk.trace.sampling
    import opentelemetry.sdk.trace.export.in_memory_span_exporter
except ImportError:
    opentelemetry = None


class RateSamplerTest(unittest.TestCase):
    def setUp(self):
        if not opentelemetry:
            self.skipTest("OpenTelemetry SDK not available")

    def test_should_sample(self):
        sampling = opentelemetry.sdk.trace.sampling
        sampler = appier_extras.parts.sentry.RateSampler(1.0)

        result = sampler.should_sample(None, 1, "name", attributes=dict(page=1))
        self.assertEqual(result.decision, sampling.Decision.RECORD_AND_SAMPLE)
        self.assertEqual(dict(result.attributes), dict(page=1))

        sampler.rate = 0.0
        result = sampler.should_sample(None, 1, "name", attributes=dict(page=1))
        self.assertEqual(result.decision, sampling.Decision.DROP)
        self.assertEqual(dict(result.attributes), dict())

        result = sampler.should_sample(None, 0, "name")
        self.assertEqual(result.decision, sampling.Decision.DROP)

        sampler.rate = 1.0
        result = sampler.should_sample(
            None, 1, "find", kind=opentelemetry.trace.SpanKind.CLIENT
        )
        self.assertEqual(result.decision, sampling.Decision.DROP)

        result = sampler.should_sample(
            None, 1, "GET /", kind=opentelemetry.trace.SpanKind.SERVER
        )
        self.assertEqual(result.decision, sampling.Decision.RECORD_AND_SAMPLE)

        result = sampler.should_sample(
            None, 1, "job", kind=opentelemetry.trace.SpanKind.INTERNAL
        )
        self.assertEqual(result.decision, sampling.Decision.RECORD_AND_SAMPLE)

        trace_state = opentelemetry.trace.TraceState([("vendor", "value")])
        span = opentelemetry.trace.NonRecordingSpan(
            opentelemetry.trace.SpanContext(1, 2, True, trace_state=trace_state)
        )
        context = opentelemetry.trace.set_span_in_context(span)
        sampler.rate = 1.0
        result = sampler.should_sample(context, 1, "name")
        self.assertEqual(result.trace_state.get("vendor"), "value")

        result = sampler.should_sample(
            context, 1, "find", kind=opentelemetry.trace.SpanKind.CLIENT
        )
        self.assertEqual(result.decision, sampling.Decision.RECORD_AND_SAMPLE)

    def test_get_description(self):
        sampler = appier_extras.parts.sentry.RateSampler(0.5)
        self.assertEqual(sampler.get_description(), "RateSampler{0.5}")


class SentryExporterTest(unittest.TestCase):
    def setUp(self):
        if not opentelemetry:
            self.skipTest("OpenTelemetry SDK not available")

    def test_export(self):
        export = opentelemetry.sdk.trace.export
        exporter = appier_extras.parts.sentry.SentryExporter()

        result = exporter.export([self._span()])
        self.assertEqual(result, export.SpanExportResult.SUCCESS)

        exporter.exporter = export.in_memory_span_exporter.InMemorySpanExporter()
        result = exporter.export([self._span()])
        self.assertEqual(result, export.SpanExportResult.SUCCESS)

        spans = exporter.exporter.get_finished_spans()
        self.assertEqual(len(spans), 1)
        self.assertEqual(spans[0].name, "GET /users/<id>")
        self.assertEqual(dict(spans[0].attributes), {"http.route": "/users/<id>"})

    def test_shutdown(self):
        export = opentelemetry.sdk.trace.export
        exporter = appier_extras.parts.sentry.SentryExporter()
        self.assertEqual(exporter.shutdown(), None)

        exporter.exporter = export.in_memory_span_exporter.InMemorySpanExporter()
        exporter.shutdown()

        result = exporter.exporter.export([self._span()])
        self.assertEqual(result, export.SpanExportResult.FAILURE)

    def test_force_flush(self):
        export = opentelemetry.sdk.trace.export
        exporter = appier_extras.parts.sentry.SentryExporter()
        self.assertEqual(exporter.force_flush(), True)

        exporter.exporter = export.in_memory_span_exporter.InMemorySpanExporter()
        self.assertEqual(exporter.force_flush(1000), True)

    def test__scrub(self):
        exporter = appier_extras.parts.sentry.SentryExporter()
        span = self._span()

        result = exporter._scrub(span)
        self.assertEqual(result.name, span.name)
        self.assertEqual(result.context, span.context)
        self.assertEqual(result.kind, span.kind)
        self.assertEqual(result.start_time, span.start_time)
        self.assertEqual(result.end_time, span.end_time)
        self.assertEqual(dict(result.attributes), {"http.route": "/users/<id>"})
        self.assertEqual(result.events, ())
        self.assertEqual(
            result.status.status_code, opentelemetry.trace.StatusCode.ERROR
        )
        self.assertEqual(result.status.description, None)

        exporter.attributes = {
            "sentry.environment": "production",
            "sentry.release": "1.0.0",
            "http.route": "/",
        }
        result = exporter._scrub(span)
        self.assertEqual(
            dict(result.attributes),
            {
                "sentry.environment": "production",
                "sentry.release": "1.0.0",
                "http.route": "/",
            },
        )
        self.assertEqual(dict(span.attributes)["http.route"], "/users/<id>")

    def _span(self):
        return opentelemetry.sdk.trace.ReadableSpan(
            name="GET /users/<id>",
            context=opentelemetry.trace.SpanContext(1, 2, False),
            attributes={
                "client.address": "10.0.0.1",
                "user_agent.original": "agent",
                "url.path": "/users/john.doe@example.com",
                "http.route": "/users/<id>",
            },
            events=(
                opentelemetry.sdk.trace.Event(
                    "exception", {"exception.message": "john.doe@example.com"}
                ),
            ),
            kind=opentelemetry.trace.SpanKind.SERVER,
            status=opentelemetry.trace.Status(
                opentelemetry.trace.StatusCode.ERROR, "john.doe@example.com"
            ),
            start_time=1,
            end_time=2,
        )
