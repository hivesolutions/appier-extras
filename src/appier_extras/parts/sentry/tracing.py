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

import random

ATTRIBUTES = ("client.address", "user_agent.original", "url.path")
""" The span attributes that may contain personal data (eg: the
IP address of the client or emails in paths) and that are never
exported, the low cardinality route (template) is kept instead """


class RateSampler(object):
    """
    Sampler that samples a ratio of the traces with a random draw,
    used for the root spans and for the spans of remote parents
    (callers), as the caller chooses the trace identifier and would
    otherwise be able to force the sampling of its traces.

    The client spans (eg: database queries and outbound requests)
    without a parent never start a trace, as they are made outside
    of a request or job (eg: background loops) and would otherwise
    start a trace of their own for each of them.

    The OpenTelemetry SDK is only imported when the sampler is
    created, so that this module can be imported without it.
    """

    def __init__(self, rate):
        import opentelemetry.trace
        import opentelemetry.sdk.trace.sampling

        self.rate = rate
        self._trace = opentelemetry.trace
        self._sampling = opentelemetry.sdk.trace.sampling

    def should_sample(
        self,
        parent_context,
        trace_id,
        name,
        kind=None,
        attributes=None,
        links=None,
        trace_state=None,
    ):
        span = self._trace.get_current_span(parent_context)
        is_root = not span.get_span_context().is_valid
        is_orphan = is_root and kind == self._trace.SpanKind.CLIENT
        is_sampled = not is_orphan and random.random() < self.rate
        decision = (
            self._sampling.Decision.RECORD_AND_SAMPLE
            if is_sampled
            else self._sampling.Decision.DROP
        )
        return self._sampling.SamplingResult(
            decision,
            attributes if is_sampled else None,
            span.get_span_context().trace_state,
        )

    def get_description(self):
        return "RateSampler{%s}" % self.rate


class SentryExporter(object):
    """
    Span exporter that removes the personal data from the spans
    (attributes, exception events and status descriptions) before
    exporting them through the inner (OTLP) exporter.

    The provided attributes (eg: the environment and the release of
    the client) are added to every exported span, as Sentry reads them
    from the attributes of the spans and not from their resource.

    Nothing is exported while there's no inner exporter, which is
    the case once the part that set it is unloaded.
    """

    def __init__(self, exporter=None, attributes=None):
        self.exporter = exporter
        self.attributes = attributes or dict()

    def export(self, spans):
        import opentelemetry.sdk.trace.export

        exporter = self.exporter
        if not exporter:
            return opentelemetry.sdk.trace.export.SpanExportResult.SUCCESS
        return exporter.export([self._scrub(span) for span in spans])

    def shutdown(self):
        exporter = self.exporter
        if not exporter:
            return
        exporter.shutdown()

    def force_flush(self, timeout_millis=30000):
        exporter = self.exporter
        if not exporter:
            return True
        return exporter.force_flush(timeout_millis)

    def _scrub(self, span):
        import opentelemetry.trace
        import opentelemetry.sdk.trace

        attributes = dict(
            (key, value)
            for key, value in (span.attributes or dict()).items()
            if not key in ATTRIBUTES
        )
        attributes.update(self.attributes)
        return opentelemetry.sdk.trace.ReadableSpan(
            name=span.name,
            context=span.context,
            parent=span.parent,
            resource=span.resource,
            attributes=attributes,
            events=(),
            links=span.links,
            kind=span.kind,
            status=opentelemetry.trace.Status(span.status.status_code),
            start_time=span.start_time,
            end_time=span.end_time,
            instrumentation_scope=span.instrumentation_scope,
        )


EXPORTER = SentryExporter()
""" The global exporter of the spans to Sentry, added only once
to the tracer provider (that is global to the process) and pointed
to the Sentry project of the part that is loaded """

SAMPLER = None
""" The global sampler of the tracer provider created by the part,
whose rate is updated by the part that is loaded """

PROVIDER = None
""" The tracer provider created by the part (if any), as opposed to
a tracer provider set by the app itself """

PROVIDERS = []
""" The tracer providers to which the global exporter has already
been added, so that it's never added twice to the same provider """
