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
import uuid
import logging
import threading

import appier

from appier_extras import base

from . import tracing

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
    "code",
    "saml",
    "sso",
    "identity",
    "card",
    "cvv",
    "cvc",
    "email",
    "phone",
    "forwarded",
    "real-ip",
    "client-ip",
    "connecting-ip",
)
""" The terms that identify the sensitive keys (eg: headers, query
parameters and log attributes) whose values are never sent to
Sentry, matched as case insensitive sub-strings of the keys """

URL_HEADERS = ("referer", "x-original-url", "x-rewrite-url")
""" The (lower cased) names of the headers whose values are URLs,
sent without their query string as it may contain secrets (eg: the
token of a password reset link in the referer) """

PREFIXES = ("code.", "sentry.", "logger.", "thread.", "process.", "server.")
""" The prefixes of the log attributes that are set by the SDK itself
(eg: the location of the code) and that are never filtered """

FILTERED = "[Filtered]"
""" The value that replaces the values of the sensitive keys """

SEPARATOR_REGEX = re.compile(r"[:=][ \t]*")
""" The regular expression of the separators between the keys and
the values in the messages of the log records (eg: "Password: value"
or "api_key=value"), as the values may be part of the message """

KEY_REGEX = re.compile(r"[\w\-\.]+(?: [\w\-\.]+)?")
""" The regular expression of the (reversed) key that precedes a
separator in a message, of at most two words (eg: "Secret Key") """

VALUE_REGEX = re.compile(r"[^\s&]+")
""" The regular expression of the value that follows an equals sign
in a message (eg: query string) up to the next blank or ampersand """

VALUE_LINE_REGEX = re.compile(r"[^\r\n]+")
""" The regular expression of the value that follows a colon in a
message (eg: "Password: value") up to the end of the line, as such
values may contain any character (eg: generated passwords) """

TIMEOUT = 2.0
""" The default timeout (in seconds) for the flush operations, so
that stopping the app never blocks for long (eg: Sentry unreachable) """

DATA_COLLECTION = dict(user_info=False, stack_frame_variables=False)
""" The data collection options of the SDK, that never send the user
information nor the local variables (that may contain any personal
data), the request data is built and filtered by the part itself """

OWNER = None
""" The part that has initialized the (process global) Sentry client
the last, as the apps of a process share the same client """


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
            enabled=True if getattr(self, "_sdk", None) else False,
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
        self._client = None
        self._provider = None
        self._local = threading.local()

        # in case no DSN is defined the part is disabled, the app runs
        # unchanged and a single warning is logged about the situation
        if not self.dsn:
            self.logger.warning("No Sentry DSN defined, Sentry is disabled")
            return

        # tries to initialize the Sentry SDK, which may fail in case it's
        # not installed (eg: older Python versions) or in case the settings
        # are not valid, leaving the part disabled
        self._sdk = self._init()
        if not self._sdk:
            return

        self.owner.bind("before_request", self.before_request)
        self.owner.bind("finally_request", self.finally_request)
        self.owner.bind("exception", self.exception)
        self.owner.bind("child", self.child)
        self.owner.bind("stop", self.stop)

    def unload(self):
        global OWNER

        appier.Part.unload(self)

        if not self._sdk:
            return

        self.owner.unbind("before_request", self.before_request)
        self.owner.unbind("finally_request", self.finally_request)
        self.owner.unbind("exception", self.exception)
        self.owner.unbind("child", self.child)
        self.owner.unbind("stop", self.stop)

        # flushes the pending spans and closes the client created by this
        # part, which sends the pending events and logs before stopping its
        # transport, then stops both the export of spans (and its attributes)
        # and the propagation
        self._flush_traces()
        self._client.close()
        tracing.EXPORTER.exporter = None
        tracing.EXPORTER.attributes = dict()
        if hasattr(appier, "telemetry"):
            appier.telemetry.set_targets([])
        if OWNER is self:
            OWNER = None
        self._sdk = None
        self._client = None

    def before_request(self):
        self._local.request = True

    def finally_request(self):
        self._local.request = False

    def exception(self, exception, is_soft=False):
        if not self._sdk:
            return

        # the soft errors (client errors of the request) are skipped unless
        # configured otherwise, notice that a failure in background work is
        # always reported as there's no request (and client) to blame
        is_request = getattr(self._local, "request", False)
        if not self.soft and is_request and self._is_soft(exception, is_soft=is_soft):
            return

        # captures the exception making sure that a failure while capturing
        # never breaks the handling of the error by the app (eg: response)
        try:
            self.capture_exception(exception)
        except Exception as exception_c:
            self.logger.warning(
                "Problem capturing exception in Sentry: %s" % exception_c
            )

    def child(self, *args, **kwargs):
        # initializes the SDK again in the forked child process, so that the
        # child has its own client and transport, without the events that
        # were still pending in the parent process at the time of the fork
        self._sdk = self._init()

    def stop(self, *args, **kwargs):
        self.flush()

    def flush(self, timeout=None):
        if not self._sdk:
            return
        self._sdk.flush(timeout=timeout or TIMEOUT)
        self._flush_traces(timeout=timeout)

    def capture_exception(self, exception):
        """
        Captures the provided exception as a Sentry event (issue) with
        its stack trace and the context of the request (if any).

        The appier error uid is used as the event id, so that the error
        id returned to the client (X-Error-Id) leads to the issue.

        :type exception: Exception
        :param exception: The exception to be captured.
        :rtype: String
        :return: The identifier of the event that has been captured or
        an invalid value in case the part is disabled or the event has
        not been sent (eg: duplicated).
        """

        if not self._sdk:
            return None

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
            event_id = self._event_id(uid)
            if event_id:
                event["event_id"] = event_id
            tags["error_id"] = str(uid)

        # in case the exception has been raised in the handling of a request
        # adds the (filtered) request information to the event, notice that
        # background work never has the request set (thread local) and that
        # the transaction only uses the (low cardinality) route template
        if getattr(self._local, "request", False):
            request = self.owner.request
            route = getattr(request, "route", None)
            event["request"] = self._request(request)
            event["transaction"] = (
                "%s %s" % (request.method, route) if route else request.method
            )
            if route:
                tags["http.route"] = route
            tags["http.status_code"] = str(request.code)

        return self._sdk.capture_event(event, hint=hint)

    def _init(self):
        global OWNER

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

        # sends the log records of the app as Sentry Logs (never below the
        # info level) without ever creating events (issues) or breadcrumbs
        # from them, as the errors are only captured from the exception event
        if self.logs:
            integrations.append(
                sentry_sdk.integrations.logging.LoggingIntegration(
                    level=max(self.owner.level or logging.INFO, logging.INFO),
                    event_level=None,
                    breadcrumb_level=None,
                )
            )

        # initializes the SDK (and the traces) leaving the part disabled in
        # case the settings are not valid (eg: malformed DSN), restoring the
        # global state that may have been changed by the traces
        try:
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
        except Exception as exception:
            tracing.EXPORTER.exporter = None
            if hasattr(appier, "telemetry"):
                appier.telemetry.set_targets([])
            self.logger.warning(
                "Problem initializing Sentry, Sentry is disabled: %s" % exception
            )
            return None

        # warns about the client being shared with another app of the process,
        # as the client is global and the latest one receives all the events
        if OWNER and not OWNER is self:
            self.logger.warning(
                "Sentry client replaced, events of all apps sent with it"
            )
        OWNER = self

        self._client = sentry_sdk.get_client()

        # sets the environment and the release of the client in the spans
        # exported to Sentry, as Sentry only reads them from the attributes
        # of the spans (and never from the resource) received through OTLP
        tracing.EXPORTER.attributes = {
            "sentry.environment": self._client.options["environment"],
            "sentry.release": self._client.options["release"],
        }

        return sentry_sdk

    def _traces(self):
        # in case the traces are disabled (no sampling) or the version of
        # appier in use does not provide the telemetry there's nothing to
        # be done, the same happens for an invalid sample rate
        if not self.traces_sample_rate or not hasattr(appier, "telemetry"):
            return None
        if self.traces_sample_rate < 0.0 or self.traces_sample_rate > 1.0:
            self.logger.warning(
                "Invalid Sentry traces sample rate (%s), traces are disabled"
                % self.traces_sample_rate
            )
            return None

        try:
            import opentelemetry.trace
            import opentelemetry.sdk.trace
            import opentelemetry.sdk.resources
            import opentelemetry.sdk.trace.export
            import opentelemetry.sdk.trace.sampling
            import opentelemetry.exporter.otlp.proto.http.trace_exporter
            import sentry_sdk.integrations.otlp
        except Exception:
            self.logger.warning("No OpenTelemetry SDK installed, traces are disabled")
            return None

        # creates the tracer provider with the resource of the app and with
        # a sampler that samples the root spans and the ones of remote parents
        # with a random draw (callers can't force the sampling with crafted
        # trace identifiers), notice that the provider created by a previous
        # load is reused and that a provider set by the app keeps its sampler
        provider = opentelemetry.trace.get_tracer_provider()
        if provider is tracing.PROVIDER:
            tracing.SAMPLER.rate = self.traces_sample_rate
        elif isinstance(provider, opentelemetry.sdk.trace.TracerProvider):
            self.logger.warning(
                "Tracer provider set by the app, Sentry sample rate not applied"
            )
        else:
            tracing.SAMPLER = tracing.RateSampler(self.traces_sample_rate)
            provider = opentelemetry.sdk.trace.TracerProvider(
                resource=opentelemetry.sdk.resources.Resource.create(
                    appier.telemetry.resource(self.owner)
                ),
                sampler=opentelemetry.sdk.trace.sampling.ParentBased(
                    tracing.SAMPLER,
                    remote_parent_sampled=tracing.SAMPLER,
                    remote_parent_not_sampled=tracing.SAMPLER,
                ),
            )
            opentelemetry.trace.set_tracer_provider(provider)
            tracing.PROVIDER = provider
        self._provider = provider

        # adds the (global) exporter that removes the personal data from the
        # spans to the provider (only once) and points it to the project of
        # the DSN, as done by the SDK itself (endpoint and authentication)
        if not provider in tracing.PROVIDERS:
            provider.add_span_processor(
                opentelemetry.sdk.trace.export.BatchSpanProcessor(tracing.EXPORTER)
            )
            tracing.PROVIDERS.append(provider)
        auth = sentry_sdk.utils.Dsn(self.dsn).to_auth(
            "sentry.python/%s" % sentry_sdk.VERSION
        )
        exporter_m = opentelemetry.exporter.otlp.proto.http.trace_exporter
        tracing.EXPORTER.exporter = exporter_m.OTLPSpanExporter(
            endpoint=auth.get_api_url(sentry_sdk.consts.EndpointType.OTLP_TRACES),
            headers={"X-Sentry-Auth": auth.to_header()},
        )

        appier.telemetry.set_targets(self.propagation_targets)
        self._instrument()

        return sentry_sdk.integrations.otlp.OTLPIntegration(
            setup_otlp_traces_exporter=False
        )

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

    def _flush_traces(self, timeout=None):
        if not self._provider:
            return
        self._provider.force_flush(int((timeout or TIMEOUT) * 1000))

    def _release(self):
        name = self.owner.name_b
        version = self.owner.version
        return "%s@%s" % (name, version) if version else name

    def _event_id(self, uid):
        # converts the uid into the (lower cased hexadecimal) format of the
        # event identifiers, ignoring the values that are not valid UUIDs
        try:
            return uuid.UUID(str(uid)).hex
        except ValueError:
            return None

    def _is_soft(self, exception, is_soft=False):
        # only the errors of the app itself with a client error code (4xx)
        # are soft, never the errors of other services (eg: HTTP errors of
        # outbound calls) whose codes are not the ones of the request
        if is_soft:
            return True
        if not isinstance(exception, appier.AppierException):
            return False
        code = exception.code
        if not isinstance(code, int):
            return False
        return code >= 400 and code < 500

    def _request(self, request):
        # builds the URL from the host in the headers (as done by the request
        # itself) never failing for invalid values of the environment (port)
        host = request.get_header("X-Forwarded-Host") or request.get_header("Host")
        return dict(
            method=request.method,
            url="%s://%s%s" % (request.scheme or "http", host or "", request.path),
            query_string=self._query(request.query),
            headers=dict(
                (name, self._header(name, value))
                for name, value in request.in_headers.items()
            ),
        )

    def _header(self, name, value):
        if self._is_sensitive(name):
            return FILTERED
        if name.lower() in URL_HEADERS and value:
            return value.split("?", 1)[0].split("#", 1)[0]
        return value

    def _query(self, query):
        if not query:
            return ""
        parts = []
        for part in query.split("&"):
            name, sep, _value = part.partition("=")
            if not sep:
                parts.append(FILTERED)
            elif self._is_sensitive(appier.legacy.unquote(name)):
                parts.append(name + "=" + FILTERED)
            else:
                parts.append(part)
        return "&".join(parts)

    def _before_send_log(self, log, hint):
        # only the records of the loggers of the app are sent, never the ones
        # of third party libraries (eg: HTTP clients logging their URLs)
        attributes = log.get("attributes", None) or dict()
        if not self._is_logger(attributes.get("logger.name", None)):
            return None

        # filters the values of the sensitive keys in the message itself (eg:
        # credentials logged at setup) removing the parameters of the message
        # in case it's changed, as they would contain the same values
        body = log.get("body", None)
        if body and appier.legacy.is_string(body, all=True):
            log["body"] = self._message(body)
            if not log["body"] == body:
                for name in list(attributes.keys()):
                    if not name.startswith("sentry.message.parameter."):
                        continue
                    del attributes[name]

        # filters the attributes (and the values nested in them) whose names
        # are sensitive, keeping the ones that are set by the SDK itself
        for name in list(attributes.keys()):
            if name.startswith(PREFIXES):
                continue
            attributes[name] = self._filter(name, attributes[name])
        return log

    def _message(self, message):
        # replaces the values that follow a sensitive key in the message (eg:
        # "Password: value") going through the separators only, so that the
        # cost is linear in the size of the message (no regex backtracking)
        result = []
        position = 0
        for match in SEPARATOR_REGEX.finditer(message):
            start, end = match.span()
            if start < position:
                continue
            key = KEY_REGEX.match(message[max(0, start - 64) : start][::-1])
            if not key or not self._is_sensitive(key.group()[::-1]):
                continue
            is_line = message[start] == ":"
            value = (VALUE_LINE_REGEX if is_line else VALUE_REGEX).match(message, end)
            if not value:
                continue
            result.append(message[position:end])
            result.append(FILTERED)
            position = value.end()
        result.append(message[position:])
        return "".join(result)

    def _is_logger(self, name):
        if not name:
            return False
        logger = self.owner.logger.name
        return name == logger or name.startswith(logger + ".")

    def _filter(self, name, value):
        if self._is_sensitive(str(name)):
            return FILTERED
        if isinstance(value, dict):
            return dict((key, self._filter(key, item)) for key, item in value.items())
        if isinstance(value, (list, tuple)):
            return [self._filter("", item) for item in value]
        return value

    def _is_sensitive(self, name):
        name = name.lower()
        for term in TERMS:
            if term in name:
                return True
        return False
