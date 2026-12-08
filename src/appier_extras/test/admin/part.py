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

import sys
import json
import types
import unittest

import appier
import appier_extras

try:
    import unittest.mock as mock
except ImportError:
    mock = None

AUTHORIZE_URL = "https://oauth.example.com/authorize"
""" The URL of the OAuth authorization page returned by the
stub API, never contacted as the routes only redirect to it """


class API(object):
    def __init__(self, *args, **kwargs):
        self.oauth_token = "token"
        self.oauth_token_secret = "secret"

    def oauth_authorize(self, *args, **kwargs):
        return AUTHORIZE_URL


class AdminPartTest(unittest.TestCase):
    def setUp(self):
        self.app = appier.App(
            parts=(appier_extras.admin.AdminPart,), session_c=appier.MemorySession
        )

    def tearDown(self):
        self.app.unload()

    def test_facebook(self):
        self._ensure_mock()

        response = self.app.get("/admin/facebook")
        self.assertEqual(response.code, 404)
        self.assertEqual(self._message(response), "Facebook not available")

        appier.conf_s("FB_ID", "id")
        appier.conf_s("FB_SECRET", "secret")
        try:
            with mock.patch.dict(sys.modules, {"facebook": self._module("facebook")}):
                response = self.app.get("/admin/facebook")
                self.assertEqual(response.code, 404)
                self.assertEqual(self._message(response), "Facebook not available")

            with mock.patch.dict(
                sys.modules, {"facebook": self._module("facebook", api=True)}
            ):
                response = self.app.get("/admin/facebook")
                self.assertEqual(response.code, 303)
                self.assertEqual(response.headers["Location"], AUTHORIZE_URL)
        finally:
            appier.conf_r("FB_ID")
            appier.conf_r("FB_SECRET")

    def test_oauth_facebook(self):
        self._ensure_mock()

        response = self.app.get("/admin/facebook/oauth")
        self.assertEqual(response.code, 404)
        self.assertEqual(self._message(response), "Facebook not available")

        appier.conf_s("FB_ID", "id")
        appier.conf_s("FB_SECRET", "secret")
        try:
            with mock.patch.dict(sys.modules, {"facebook": self._module("facebook")}):
                response = self.app.get("/admin/facebook/oauth", query="code=code")
                self.assertEqual(response.code, 404)
                self.assertEqual(self._message(response), "Facebook not available")
        finally:
            appier.conf_r("FB_ID")
            appier.conf_r("FB_SECRET")

    def test_github(self):
        self._ensure_mock()

        response = self.app.get("/admin/github")
        self.assertEqual(response.code, 404)
        self.assertEqual(self._message(response), "GitHub not available")

        appier.conf_s("GITHUB_ID", "id")
        appier.conf_s("GITHUB_SECRET", "secret")
        try:
            with mock.patch.dict(sys.modules, {"github": self._module("github")}):
                response = self.app.get("/admin/github")
                self.assertEqual(response.code, 404)
                self.assertEqual(self._message(response), "GitHub not available")

            with mock.patch.dict(
                sys.modules, {"github": self._module("github", api=True)}
            ):
                response = self.app.get("/admin/github")
                self.assertEqual(response.code, 303)
                self.assertEqual(response.headers["Location"], AUTHORIZE_URL)
        finally:
            appier.conf_r("GITHUB_ID")
            appier.conf_r("GITHUB_SECRET")

    def test_oauth_github(self):
        self._ensure_mock()

        response = self.app.get("/admin/github/oauth")
        self.assertEqual(response.code, 404)
        self.assertEqual(self._message(response), "GitHub not available")

        appier.conf_s("GITHUB_ID", "id")
        appier.conf_s("GITHUB_SECRET", "secret")
        try:
            with mock.patch.dict(sys.modules, {"github": self._module("github")}):
                response = self.app.get("/admin/github/oauth", query="code=code")
                self.assertEqual(response.code, 404)
                self.assertEqual(self._message(response), "GitHub not available")
        finally:
            appier.conf_r("GITHUB_ID")
            appier.conf_r("GITHUB_SECRET")

    def test_google(self):
        self._ensure_mock()

        response = self.app.get("/admin/google")
        self.assertEqual(response.code, 404)
        self.assertEqual(self._message(response), "Google not available")

        appier.conf_s("GOOGLE_ID", "id")
        appier.conf_s("GOOGLE_SECRET", "secret")
        try:
            with mock.patch.dict(sys.modules, {"google": self._module("google")}):
                response = self.app.get("/admin/google")
                self.assertEqual(response.code, 404)
                self.assertEqual(self._message(response), "Google not available")

            with mock.patch.dict(
                sys.modules, {"google": self._module("google", api=True)}
            ):
                response = self.app.get("/admin/google")
                self.assertEqual(response.code, 303)
                self.assertEqual(response.headers["Location"], AUTHORIZE_URL)
        finally:
            appier.conf_r("GOOGLE_ID")
            appier.conf_r("GOOGLE_SECRET")

    def test_oauth_google(self):
        self._ensure_mock()

        response = self.app.get("/admin/google/oauth")
        self.assertEqual(response.code, 404)
        self.assertEqual(self._message(response), "Google not available")

        appier.conf_s("GOOGLE_ID", "id")
        appier.conf_s("GOOGLE_SECRET", "secret")
        try:
            with mock.patch.dict(sys.modules, {"google": self._module("google")}):
                response = self.app.get("/admin/google/oauth", query="code=code")
                self.assertEqual(response.code, 404)
                self.assertEqual(self._message(response), "Google not available")
        finally:
            appier.conf_r("GOOGLE_ID")
            appier.conf_r("GOOGLE_SECRET")

    def test_live(self):
        self._ensure_mock()

        response = self.app.get("/admin/live")
        self.assertEqual(response.code, 404)
        self.assertEqual(self._message(response), "Microsoft Live not available")

        appier.conf_s("LIVE_ID", "id")
        appier.conf_s("LIVE_SECRET", "secret")
        try:
            with mock.patch.dict(sys.modules, {"live": self._module("live")}):
                response = self.app.get("/admin/live")
                self.assertEqual(response.code, 404)
                self.assertEqual(
                    self._message(response), "Microsoft Live not available"
                )

            with mock.patch.dict(sys.modules, {"live": self._module("live", api=True)}):
                response = self.app.get("/admin/live")
                self.assertEqual(response.code, 303)
                self.assertEqual(response.headers["Location"], AUTHORIZE_URL)
        finally:
            appier.conf_r("LIVE_ID")
            appier.conf_r("LIVE_SECRET")

    def test_oauth_live(self):
        self._ensure_mock()

        response = self.app.get("/admin/live/oauth")
        self.assertEqual(response.code, 404)
        self.assertEqual(self._message(response), "Microsoft Live not available")

        appier.conf_s("LIVE_ID", "id")
        appier.conf_s("LIVE_SECRET", "secret")
        try:
            with mock.patch.dict(sys.modules, {"live": self._module("live")}):
                response = self.app.get("/admin/live/oauth", query="code=code")
                self.assertEqual(response.code, 404)
                self.assertEqual(
                    self._message(response), "Microsoft Live not available"
                )
        finally:
            appier.conf_r("LIVE_ID")
            appier.conf_r("LIVE_SECRET")

    def test_twitter(self):
        self._ensure_mock()

        response = self.app.get("/admin/twitter")
        self.assertEqual(response.code, 404)
        self.assertEqual(self._message(response), "Twitter not available")

        appier.conf_s("TWITTER_KEY", "key")
        appier.conf_s("TWITTER_SECRET", "secret")
        try:
            with mock.patch.dict(sys.modules, {"twitter": self._module("twitter")}):
                response = self.app.get("/admin/twitter")
                self.assertEqual(response.code, 404)
                self.assertEqual(self._message(response), "Twitter not available")

            with mock.patch.dict(
                sys.modules, {"twitter": self._module("twitter", api=True)}
            ):
                response = self.app.get("/admin/twitter")
                self.assertEqual(response.code, 303)
                self.assertEqual(response.headers["Location"], AUTHORIZE_URL)
        finally:
            appier.conf_r("TWITTER_KEY")
            appier.conf_r("TWITTER_SECRET")

    def test_oauth_twitter(self):
        self._ensure_mock()

        response = self.app.get("/admin/twitter/oauth")
        self.assertEqual(response.code, 404)
        self.assertEqual(self._message(response), "Twitter not available")

        appier.conf_s("TWITTER_KEY", "key")
        appier.conf_s("TWITTER_SECRET", "secret")
        try:
            with mock.patch.dict(sys.modules, {"twitter": self._module("twitter")}):
                response = self.app.get(
                    "/admin/twitter/oauth", query="oauth_verifier=verifier"
                )
                self.assertEqual(response.code, 404)
                self.assertEqual(self._message(response), "Twitter not available")
        finally:
            appier.conf_r("TWITTER_KEY")
            appier.conf_r("TWITTER_SECRET")

    def test_socials(self):
        self._ensure_mock()

        part = self.app.admin_part

        appier.conf_s("GOOGLE_ID", "id")
        appier.conf_s("GOOGLE_SECRET", "secret")
        try:
            with mock.patch.dict(sys.modules, {"google": self._module("google")}):
                self.assertEqual("google" in part.socials(), False)

            with mock.patch.dict(
                sys.modules, {"google": self._module("google", api=True)}
            ):
                self.assertEqual("google" in part.socials(), True)
        finally:
            appier.conf_r("GOOGLE_ID")
            appier.conf_r("GOOGLE_SECRET")

    def _ensure_mock(self):
        if not mock:
            self.skipTest("Mock not available")
        return True

    def _module(self, name, api=False):
        module = types.ModuleType(name)
        if api:
            module.API = API
        return module

    def _message(self, response):
        data = json.loads(response.data.decode("utf-8"))
        return data["message"]
