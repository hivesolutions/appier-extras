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

import re
import sys
import logging
import threading

import appier

from appier_extras import base

TERMS = (
    "auth",
    "token",
    "secret",
    "password",
    "passwd",
    "pwd",
    "key",
    "jwt",
    "bearer",
    "cookie",
    "session",
    "sid",
    "csrf",
    "xsrf",
    "credential",
    "signature",
    "card",
    "cvv",
    "cvc",
    "email",
    "phone",
    "forwarded",
    "real-ip",
    "client-ip",
)
""" The terms that identify the sensitive keys (eg: headers, query
parameters and log attributes) whose values are never sent to
Sentry, matched as case insensitive sub-strings of the keys """

FILTERED = "[Filtered]"
""" The value that replaces the values of the sensitive keys """

EVENT_ID_REGEX = re.compile(r"^[0-9a-f]{32}$")
""" The regular expression that validates an event identifier,
used to make sure that the error uid can be used as such """

DATA_COLLECTION = dict(
    user_info=False,
    cookies=dict(mode="off"),
    http_bodies=[],
    http_headers=dict(request=dict(mode="denylist", terms=list(TERMS))),
    url_query_params=dict(mode="denylist", terms=list(TERMS)),
    stack_frame_variables=False,
)
""" The data collection options of the SDK, that never send the
user information, cookies, bodies and local variables (that may
contain any of those) and filter the sensitive keys """


class SentryPart(appier.Part):
    """
    Modular part class that provides the system to send the
    errors, traces and logs of an Appier app to Sentry.

    The errors are captured from the exception event, the traces
    are the Appier (OpenTelemetry) spans sent through OTLP and the
    logs are the records of the loggers sent as Sentry Logs.

    :see: https://sentry.io
    """

    def __init__(self, *args, **kwargs):
        appier.Part.__init__(self, *args, **kwargs)
        self.dsn = kwargs.get("dsn", None)
        self.environment = kwargs.get("environment", None)
        self.release = kwargs.get("release", None)
        self.traces_sample_rate = kwargs.get("traces_sample_rate", 0.1)
        self.soft = kwargs.get("soft", False)
        self.logs = kwargs.get("logs", True)
        self.propagation_targets = kwargs.get("propagation_targets", [])
        self.transport = kwargs.get("transport", None)
        self.dsn = appier.conf("SENTRY_DSN", self.dsn)
        self.environment = appier.conf("SENTRY_ENVIRONMENT", self.environment)
        self.release = appier.conf("SENTRY_RELEASE", self.release)
        self.traces_sample_rate = appier.conf(
            "SENTRY_TRACES_SAMPLE_RATE", self.traces_sample_rate, cast=float
        )
        self.soft = appier.conf("SENTRY_SOFT", self.soft, cast=bool)
        self.logs = appier.conf("SENTRY_LOGS", self.logs, cast=bool)
        self.propagation_targets = appier.conf(
            "SENTRY_PROPAGATION_TARGETS", self.propagation_targets, cast=list
        )

    def version(self):
        return base.VERSION

    def info(self):
        info = appier.Part.info(self)
        info.update(
            enabled=True if self.dsn else False,
            environment=self.environment,
            release=self.release,
            traces_sample_rate=self.traces_sample_rate,
            soft=self.soft,
            logs=self.logs,
            propagation_targets=self.propagation_targets,
        )
        return info

    def load(self):
        appier.Part.load(self)

        self._sdk = None
        self._provider = None
        self._local = threading.local()

        # in case no DSN is defined the part is disabled, the app runs
        # unchanged and a single warning is logged about the situation
        if not self.dsn:
            self.logger.warning("No Sentry DSN defined, Sentry is disabled")
            return

        # tries to initialize the Sentry SDK, which may fail in case it's
        # not installed (eg: older Python versions) leaving the part disabled
        self._sdk = self._init()
        if not self._sdk:
            return

        self.owner.bind("before_request", self.before_request)
        self.owner.bind("finally_request", self.finally_request)
        self.owner.bind("exception", self.exception)
        self.owner.bind("child", self.child)
        self.owner.bind("stop", self.stop)

    def unload(self):
        appier.Part.unload(self)

        if not self._sdk:
            return

        self.owner.unbind("before_request", self.before_request)
        self.owner.unbind("finally_request", self.finally_request)
        self.owner.unbind("exception", self.exception)
        self.owner.unbind("child", self.child)
        self.owner.unbind("stop", self.stop)

        # flushes the pending spans and closes the client, which sends
        # the pending events and logs before stopping its transport
        self.flush()
        self._sdk.get_client().close()
        self._sdk = None

    def before_request(self):
        self._local.request = True

    def finally_request(self):
        self._local.request = False

    def exception(self, exception, is_soft=False):
        if not self._sdk:
            return
        if not self.soft and self._is_soft(exception, is_soft=is_soft):
            return
        self.capture_exception(exception)

    def child(self, *args, **kwargs):
        # initializes the SDK again in the forked child process, as the
        # transport thread of the parent process does not survive the fork
        self._sdk = self._init()

    def stop(self, *args, **kwargs):
        self.flush()

    def flush(self, timeout=None):
        if not self._sdk:
            return
        self._sdk.flush(timeout=timeout)
        if self._provider:
            self._provider.force_flush()

    def capture_exception(self, exception):
        """
        Captures the provided exception as a Sentry event (issue) with
        its stack trace and the context of the request (if any).

        The appier error uid is used as the event id, so that the error
        id returned to the client (X-Error-Id) leads to the issue.

        :type exception: Exception
        :param exception: The exception to be captured.
        :rtype: String
        :return: The identifier of the event that has been captured.
        """

        # uses the information of the exception that is being handled in
        # case it's the provided one (stack trace) otherwise the exception
        # itself is used to build the event (its traceback is used)
        exc_info = sys.exc_info()
        error = exc_info if exc_info[1] is exception else exception
        event, hint = self._sdk.utils.event_from_exception(
            error, mechanism=dict(type="appier", handled=False)
        )

        # uses the appier error uid as the identifier of the event (in
        # case it's valid) and as a tag, so that it can be searched
        tags = event.setdefault("tags", dict())
        uid = getattr(exception, "uid", None)
        if uid:
            event_id = uid.hex if hasattr(uid, "hex") else str(uid).replace("-", "")
            if EVENT_ID_REGEX.match(event_id):
                event["event_id"] = event_id
            tags["error_id"] = str(uid)

        # in case the exception has been raised in the handling of a request
        # adds the (filtered) request information to the event, notice that
        # background work never has the request set (thread local)
        if getattr(self._local, "request", False):
            request = self.owner.request
            route = getattr(request, "route", None)
            event["request"] = self._request(request)
            event["transaction"] = "%s %s" % (request.method, route or request.path)
            if route:
                tags["http.route"] = route
            tags["http.status_code"] = str(request.code)

        return self._sdk.capture_event(event, hint=hint)

    def _init(self):
        # imports the Sentry SDK (without installing it) making sure that
        # the major version is the expected one (options are not compatible)
        sentry_sdk = appier.import_pip(
            "sentry_sdk", package="sentry-sdk", install=False
        )
        major = getattr(sentry_sdk, "VERSION", "0").split(".")[0]
        if not major.isdigit() or int(major) < 3:
            self.logger.warning("No Sentry SDK (3.x) installed, Sentry is disabled")
            return None

        import sentry_sdk.integrations.dedupe
        import sentry_sdk.integrations.logging

        integrations = [sentry_sdk.integrations.dedupe.DedupeIntegration()]

        # sends the log records as Sentry Logs (never below the info level)
        # without ever creating events (issues) or breadcrumbs from them, as
        # the errors are only captured from the exception event
        if self.logs:
            integrations.append(
                sentry_sdk.integrations.logging.LoggingIntegration(
                    level=max(self.owner.level or logging.INFO, logging.INFO),
                    event_level=None,
                    breadcrumb_level=None,
                )
            )

        # in case the traces are available adds the integration that sends
        # the OpenTelemetry spans to Sentry and links the events to them
        otlp = self._traces()
        if otlp:
            integrations.append(otlp)

        options = dict(
            dsn=self.dsn,
            environment=self.environment or self.owner.instance,
            release=self.release or self._release(),
            default_integrations=False,
            integrations=integrations,
            trace_propagation_targets=[],
            data_collection=DATA_COLLECTION,
            before_send_log=self._before_send_log,
        )
        if self.transport:
            options["transport"] = self.transport
        sentry_sdk.init(**options)

        return sentry_sdk

    def _traces(self):
        # in case the traces are disabled (no sampling) or the version of
        # appier in use does not provide the telemetry there's nothing to
        # be done, otherwise sets the targets of the trace propagation
        if not self.traces_sample_rate or not hasattr(appier, "telemetry"):
            return None
        appier.telemetry.set_targets(self.propagation_targets)

        try:
            import opentelemetry.trace
            import opentelemetry.sdk.trace
            import opentelemetry.sdk.resources
            import opentelemetry.sdk.trace.sampling
            import sentry_sdk.integrations.otlp
        except Exception:
            self.logger.warning("No OpenTelemetry SDK installed, traces are disabled")
            return None

        # creates the tracer provider with the resource of the app and with
        # a sampler that applies the sample rate to the remote parents as well,
        # so that callers cannot force the sampling of the traces, notice that
        # an existing provider (eg: from a previous load) is used instead
        provider = opentelemetry.trace.get_tracer_provider()
        if not isinstance(provider, opentelemetry.sdk.trace.TracerProvider):
            sampling = opentelemetry.sdk.trace.sampling
            ratio = sampling.TraceIdRatioBased(self.traces_sample_rate)
            provider = opentelemetry.sdk.trace.TracerProvider(
                resource=opentelemetry.sdk.resources.Resource.create(
                    appier.telemetry.resource(self.owner)
                ),
                sampler=sampling.ParentBased(
                    ratio,
                    remote_parent_sampled=ratio,
                    remote_parent_not_sampled=ratio,
                ),
            )
            opentelemetry.trace.set_tracer_provider(provider)
        self._provider = provider

        self._instrument()

        return sentry_sdk.integrations.otlp.OTLPIntegration()

    def _instrument(self):
        # instruments the database clients (MongoDB and Redis) in case their
        # OpenTelemetry instrumentations are installed, so that their spans
        # are part of the traces of the requests
        for name, cls_name in (
            ("pymongo", "PymongoInstrumentor"),
            ("redis", "RedisInstrumentor"),
        ):
            try:
                module = __import__(
                    "opentelemetry.instrumentation." + name, fromlist=[cls_name]
                )
            except Exception:
                continue
            instrumentor = getattr(module, cls_name)()
            if instrumentor.is_instrumented_by_opentelemetry:
                continue
            instrumentor.instrument()

    def _release(self):
        name = self.owner.name_b
        version = self.owner.version
        return "%s@%s" % (name, version) if version else name

    def _is_soft(self, exception, is_soft=False):
        if is_soft:
            return True
        code = hasattr(exception, "code") and exception.code or 500
        if not isinstance(code, int):
            return False
        return code >= 400 and code < 500

    def _request(self, request):
        host = request.get_host()
        return dict(
            method=request.method,
            url="%s://%s%s" % (request.scheme or "http", host, request.path),
            query_string=self._query(request.query),
            headers=dict(
                (name, FILTERED if self._is_sensitive(name) else value)
                for name, value in request.in_headers.items()
            ),
        )

    def _query(self, query):
        if not query:
            return ""
        parts = []
        for part in query.split("&"):
            name = part.split("=", 1)[0]
            parts.append((name + "=" + FILTERED) if self._is_sensitive(name) else part)
        return "&".join(parts)

    def _before_send_log(self, log, hint):
        attributes = log.get("attributes", None)
        if not attributes:
            return log
        for name in list(attributes.keys()):
            if not self._is_sensitive(name):
                continue
            attributes[name] = FILTERED
        return log

    def _is_sensitive(self, name):
        name = name.lower()
        for term in TERMS:
            if term in name:
                return True
        return False
