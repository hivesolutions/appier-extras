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
import types
import unittest

import appier
import appier_extras

try:
    import unittest.mock as mock
except ImportError:
    mock = None


class SocialTest(unittest.TestCase):
    def setUp(self):
        self.app = appier.App(
            parts=(appier_extras.admin.AdminPart,), session_c=appier.MemorySession
        )

    def tearDown(self):
        self.app.unload()

    def test_has_facebook(self):
        self._ensure_mock()

        part = self.app.admin_part

        appier.conf_s("FB_ID", "id")
        appier.conf_s("FB_SECRET", "secret")
        try:
            with mock.patch.dict(sys.modules, {"facebook": None}):
                self.assertEqual(part.has_facebook(), False)

            with mock.patch.dict(sys.modules, {"facebook": self._module("facebook")}):
                self.assertEqual(part.has_facebook(), False)

            with mock.patch.dict(
                sys.modules, {"facebook": self._module("facebook", api=True)}
            ):
                self.assertEqual(part.has_facebook(), True)

                appier.conf_r("FB_SECRET")
                self.assertEqual(part.has_facebook(), False)
        finally:
            appier.conf_r("FB_ID")
            appier.conf_r("FB_SECRET")

    def test_has_github(self):
        self._ensure_mock()

        part = self.app.admin_part

        appier.conf_s("GITHUB_ID", "id")
        appier.conf_s("GITHUB_SECRET", "secret")
        try:
            with mock.patch.dict(sys.modules, {"github": None}):
                self.assertEqual(part.has_github(), False)

            with mock.patch.dict(sys.modules, {"github": self._module("github")}):
                self.assertEqual(part.has_github(), False)

            with mock.patch.dict(
                sys.modules, {"github": self._module("github", api=True)}
            ):
                self.assertEqual(part.has_github(), True)

                appier.conf_r("GITHUB_SECRET")
                self.assertEqual(part.has_github(), False)
        finally:
            appier.conf_r("GITHUB_ID")
            appier.conf_r("GITHUB_SECRET")

    def test_has_google(self):
        self._ensure_mock()

        part = self.app.admin_part

        appier.conf_s("GOOGLE_ID", "id")
        appier.conf_s("GOOGLE_SECRET", "secret")
        try:
            with mock.patch.dict(sys.modules, {"google": None}):
                self.assertEqual(part.has_google(), False)

            with mock.patch.dict(sys.modules, {"google": self._module("google")}):
                self.assertEqual(part.has_google(), False)

            with mock.patch.dict(
                sys.modules, {"google": self._module("google", api=True)}
            ):
                self.assertEqual(part.has_google(), True)

                appier.conf_r("GOOGLE_SECRET")
                self.assertEqual(part.has_google(), False)
        finally:
            appier.conf_r("GOOGLE_ID")
            appier.conf_r("GOOGLE_SECRET")

    def test_has_live(self):
        self._ensure_mock()

        part = self.app.admin_part

        appier.conf_s("LIVE_ID", "id")
        appier.conf_s("LIVE_SECRET", "secret")
        try:
            with mock.patch.dict(sys.modules, {"live": None}):
                self.assertEqual(part.has_live(), False)

            with mock.patch.dict(sys.modules, {"live": self._module("live")}):
                self.assertEqual(part.has_live(), False)

            with mock.patch.dict(sys.modules, {"live": self._module("live", api=True)}):
                self.assertEqual(part.has_live(), True)

                appier.conf_r("LIVE_SECRET")
                self.assertEqual(part.has_live(), False)
        finally:
            appier.conf_r("LIVE_ID")
            appier.conf_r("LIVE_SECRET")

    def test_has_twitter(self):
        self._ensure_mock()

        part = self.app.admin_part

        appier.conf_s("TWITTER_KEY", "key")
        appier.conf_s("TWITTER_SECRET", "secret")
        try:
            with mock.patch.dict(sys.modules, {"twitter": None}):
                self.assertEqual(part.has_twitter(), False)

            with mock.patch.dict(sys.modules, {"twitter": self._module("twitter")}):
                self.assertEqual(part.has_twitter(), False)

            with mock.patch.dict(
                sys.modules, {"twitter": self._module("twitter", api=True)}
            ):
                self.assertEqual(part.has_twitter(), True)

                appier.conf_r("TWITTER_SECRET")
                self.assertEqual(part.has_twitter(), False)
        finally:
            appier.conf_r("TWITTER_KEY")
            appier.conf_r("TWITTER_SECRET")

    def _ensure_mock(self):
        if not mock:
            self.skipTest("Mock not available")
        return True

    def _module(self, name, api=False):
        module = types.ModuleType(name)
        if api:
            module.API = object
        return module
