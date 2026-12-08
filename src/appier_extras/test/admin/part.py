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
    accesses = 0

    def __init__(self, *args, **kwargs):
        self.oauth_token = "token"
        self.oauth_token_secret = "secret"
        self.refresh_token = "refresh"

    def oauth_authorize(self, *args, **kwargs):
        return AUTHORIZE_URL

    def oauth_access(self, *args, **kwargs):
        API.accesses += 1
        return "access"

    def self_user(self, *args, **kwargs):
        return dict(emails=[dict(value="admin@domain.com")])

    def token_info(self, *args, **kwargs):
        return dict(scope="email profile")


class TwitterAPI(API):
    def oauth_access(self, *args, **kwargs):
        API.accesses += 1
        return ("access", "access_secret")


class AdminPartTest(unittest.TestCase):
    def setUp(self):
        self.app = appier.App(
            parts=(appier_extras.admin.AdminPart,), session_c=appier.MemorySession
        )
        API.accesses = 0

    def tearDown(self):
        self.app.unload()
        adapter = appier.get_adapter()
        adapter.drop_db()

    def test_facebook(self):
        self._ensure_mock()

        admin, user, manager, social = self._accounts()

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

                response = self._get("/admin/facebook", "context=global")
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "User not authenticated")

                response = self._get("/admin/facebook", "context=global", user)
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "Not enough permissions")

                response = self._get("/admin/facebook", "context=global", manager)
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "Not enough permissions")

                response = self._get("/admin/facebook", "context=global", social)
                self.assertEqual(response.code, 303)
                self.assertEqual(response.headers["Location"], AUTHORIZE_URL)

                response = self._get("/admin/facebook", "context=global", admin)
                self.assertEqual(response.code, 303)
                self.assertEqual(response.headers["Location"], AUTHORIZE_URL)
        finally:
            appier.conf_r("FB_ID")
            appier.conf_r("FB_SECRET")

    def test_unlink_facebook(self):
        admin, user, manager, social = self._accounts()

        settings = appier_extras.admin.Settings.get_settings()
        settings.facebook_token = "token"
        settings.save()

        response = self._get("/admin/facebook/unlink", "context=global")
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "User not authenticated")

        response = self._get("/admin/facebook/unlink", "context=global", user)
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "Not enough permissions")

        response = self._get("/admin/facebook/unlink", "context=global", manager)
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "Not enough permissions")

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.facebook_token, "token")

        response = self._get("/admin/facebook/unlink", "context=global", social)
        self.assertEqual(response.code, 303)

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.facebook_token, None)

        settings.facebook_token = "token"
        settings.save()

        response = self._get("/admin/facebook/unlink", "context=global", admin)
        self.assertEqual(response.code, 303)

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.facebook_token, None)

        response = self._get("/admin/facebook/unlink", "next=https://example.com/")
        self.assertEqual(response.code, 401)
        self.assertEqual(self._message(response), "Attempt to redirect to absolute URL")

    def test_unset_facebook(self):
        account = self._account("user")
        account.facebook_id = "id"
        account.facebook_token = "token"
        account.twitter_username = "other"
        account.save()

        response = self.app.get("/admin/facebook/unset")
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "User not authenticated")

        account = account.reload(rules=False)
        self.assertEqual(account.facebook_id, "id")
        self.assertEqual(account.facebook_token, "token")

        response = self.app.get("/admin/facebook/unset", query="skey=" + account.key)
        self.assertEqual(response.code, 303)

        account = account.reload(rules=False)
        self.assertEqual(account.facebook_id, None)
        self.assertEqual(account.facebook_token, None)
        self.assertEqual(account.twitter_username, "other")

    def test_oauth_facebook(self):
        self._ensure_mock()

        admin, user, manager, social = self._accounts()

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

            with mock.patch.dict(
                sys.modules, {"facebook": self._module("facebook", api=True)}
            ):
                query = "code=code&state=global:"

                response = self._get("/admin/facebook/oauth", query)
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "User not authenticated")

                response = self._get("/admin/facebook/oauth", query, user)
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "Not enough permissions")

                response = self._get("/admin/facebook/oauth", query, manager)
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "Not enough permissions")

                settings = appier_extras.admin.Settings.get_settings()
                self.assertEqual(settings.facebook_token, None)
                self.assertEqual(API.accesses, 0)

                response = self._get("/admin/facebook/oauth", query, social)
                self.assertEqual(response.code, 303)
                self.assertEqual(API.accesses, 1)

                settings = appier_extras.admin.Settings.get_settings()
                self.assertEqual(settings.facebook_token, "access")

                response = self._get("/admin/facebook/oauth", query, admin)
                self.assertEqual(response.code, 303)
                self.assertEqual(API.accesses, 2)

                response = self._get("/admin/facebook/oauth", "code=code&state=global")
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "User not authenticated")

                response = self._get(
                    "/admin/facebook/oauth", "code=code&state=global", admin
                )
                self.assertEqual(response.code, 303)
                self.assertEqual(API.accesses, 3)
        finally:
            appier.conf_r("FB_ID")
            appier.conf_r("FB_SECRET")

    def test_github(self):
        self._ensure_mock()

        admin, user, manager, social = self._accounts()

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

                response = self._get("/admin/github", "context=global")
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "User not authenticated")

                response = self._get("/admin/github", "context=global", user)
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "Not enough permissions")

                response = self._get("/admin/github", "context=global", manager)
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "Not enough permissions")

                response = self._get("/admin/github", "context=global", social)
                self.assertEqual(response.code, 303)
                self.assertEqual(response.headers["Location"], AUTHORIZE_URL)

                response = self._get("/admin/github", "context=global", admin)
                self.assertEqual(response.code, 303)
                self.assertEqual(response.headers["Location"], AUTHORIZE_URL)
        finally:
            appier.conf_r("GITHUB_ID")
            appier.conf_r("GITHUB_SECRET")

    def test_unlink_github(self):
        admin, user, manager, social = self._accounts()

        settings = appier_extras.admin.Settings.get_settings()
        settings.github_token = "token"
        settings.save()

        response = self._get("/admin/github/unlink", "context=global")
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "User not authenticated")

        response = self._get("/admin/github/unlink", "context=global", user)
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "Not enough permissions")

        response = self._get("/admin/github/unlink", "context=global", manager)
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "Not enough permissions")

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.github_token, "token")

        response = self._get("/admin/github/unlink", "context=global", social)
        self.assertEqual(response.code, 303)

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.github_token, None)

        settings.github_token = "token"
        settings.save()

        response = self._get("/admin/github/unlink", "context=global", admin)
        self.assertEqual(response.code, 303)

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.github_token, None)

    def test_unset_github(self):
        account = self._account("user")
        account.github_login = "id"
        account.github_token = "token"
        account.twitter_username = "other"
        account.save()

        response = self.app.get("/admin/github/unset")
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "User not authenticated")

        account = account.reload(rules=False)
        self.assertEqual(account.github_login, "id")
        self.assertEqual(account.github_token, "token")

        response = self.app.get("/admin/github/unset", query="skey=" + account.key)
        self.assertEqual(response.code, 303)

        account = account.reload(rules=False)
        self.assertEqual(account.github_login, None)
        self.assertEqual(account.github_token, None)
        self.assertEqual(account.twitter_username, "other")

    def test_oauth_github(self):
        self._ensure_mock()

        admin, user, manager, social = self._accounts()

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

            with mock.patch.dict(
                sys.modules, {"github": self._module("github", api=True)}
            ):
                query = "code=code&state=global:"

                response = self._get("/admin/github/oauth", query)
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "User not authenticated")

                response = self._get("/admin/github/oauth", query, user)
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "Not enough permissions")

                response = self._get("/admin/github/oauth", query, manager)
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "Not enough permissions")

                settings = appier_extras.admin.Settings.get_settings()
                self.assertEqual(settings.github_token, None)
                self.assertEqual(API.accesses, 0)

                response = self._get("/admin/github/oauth", query, social)
                self.assertEqual(response.code, 303)
                self.assertEqual(API.accesses, 1)

                settings = appier_extras.admin.Settings.get_settings()
                self.assertEqual(settings.github_token, "access")

                response = self._get("/admin/github/oauth", query, admin)
                self.assertEqual(response.code, 303)
                self.assertEqual(API.accesses, 2)

                response = self._get("/admin/github/oauth", "code=code&state=global")
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "User not authenticated")

                response = self._get(
                    "/admin/github/oauth", "code=code&state=global", admin
                )
                self.assertEqual(response.code, 303)
                self.assertEqual(API.accesses, 3)
        finally:
            appier.conf_r("GITHUB_ID")
            appier.conf_r("GITHUB_SECRET")

    def test_google(self):
        self._ensure_mock()

        admin, user, manager, social = self._accounts()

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

                response = self._get("/admin/google", "context=global")
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "User not authenticated")

                response = self._get("/admin/google", "context=global", user)
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "Not enough permissions")

                response = self._get("/admin/google", "context=global", manager)
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "Not enough permissions")

                response = self._get("/admin/google", "context=global", social)
                self.assertEqual(response.code, 303)
                self.assertEqual(response.headers["Location"], AUTHORIZE_URL)

                response = self._get("/admin/google", "context=global", admin)
                self.assertEqual(response.code, 303)
                self.assertEqual(response.headers["Location"], AUTHORIZE_URL)
        finally:
            appier.conf_r("GOOGLE_ID")
            appier.conf_r("GOOGLE_SECRET")

    def test_unlink_google(self):
        admin, user, manager, social = self._accounts()

        settings = appier_extras.admin.Settings.get_settings()
        settings.google_token = "token"
        settings.google_refresh_token = "refresh"
        settings.google_email = "admin@domain.com"
        settings.google_scope = ["email"]
        settings.save()

        response = self._get("/admin/google/unlink", "context=global")
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "User not authenticated")

        response = self._get("/admin/google/unlink", "context=global", user)
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "Not enough permissions")

        response = self._get("/admin/google/unlink", "context=global", manager)
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "Not enough permissions")

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.google_token, "token")
        self.assertEqual(settings.google_refresh_token, "refresh")

        response = self._get("/admin/google/unlink", "context=global", social)
        self.assertEqual(response.code, 303)

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.google_token, None)
        self.assertEqual(settings.google_refresh_token, None)
        self.assertEqual(settings.google_email, None)
        self.assertEqual(settings.google_scope, None)

        settings.google_token = "token"
        settings.save()

        response = self._get("/admin/google/unlink", "context=global", admin)
        self.assertEqual(response.code, 303)

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.google_token, None)

    def test_unset_google(self):
        account = self._account("user")
        account.google_id = "id"
        account.google_token = "token"
        account.twitter_username = "other"
        account.save()

        response = self.app.get("/admin/google/unset")
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "User not authenticated")

        account = account.reload(rules=False)
        self.assertEqual(account.google_id, "id")
        self.assertEqual(account.google_token, "token")

        response = self.app.get("/admin/google/unset", query="skey=" + account.key)
        self.assertEqual(response.code, 303)

        account = account.reload(rules=False)
        self.assertEqual(account.google_id, None)
        self.assertEqual(account.google_token, None)
        self.assertEqual(account.twitter_username, "other")

    def test_oauth_google(self):
        self._ensure_mock()

        admin, user, manager, social = self._accounts()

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

            with mock.patch.dict(
                sys.modules, {"google": self._module("google", api=True)}
            ):
                query = "code=code&state=global:"

                response = self._get("/admin/google/oauth", query)
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "User not authenticated")

                response = self._get("/admin/google/oauth", query, user)
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "Not enough permissions")

                response = self._get("/admin/google/oauth", query, manager)
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "Not enough permissions")

                settings = appier_extras.admin.Settings.get_settings()
                self.assertEqual(settings.google_token, None)
                self.assertEqual(settings.google_email, None)
                self.assertEqual(API.accesses, 0)

                response = self._get("/admin/google/oauth", query, social)
                self.assertEqual(response.code, 303)
                self.assertEqual(API.accesses, 1)

                settings = appier_extras.admin.Settings.get_settings()
                self.assertEqual(settings.google_token, "access")
                self.assertEqual(settings.google_refresh_token, "refresh")
                self.assertEqual(settings.google_email, "admin@domain.com")
                self.assertEqual(settings.google_scope, ["email", "profile"])

                response = self._get("/admin/google/oauth", query, admin)
                self.assertEqual(response.code, 303)
                self.assertEqual(API.accesses, 2)

                response = self._get("/admin/google/oauth", "code=code&state=global")
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "User not authenticated")

                response = self._get(
                    "/admin/google/oauth", "code=code&state=global", admin
                )
                self.assertEqual(response.code, 303)
                self.assertEqual(API.accesses, 3)
        finally:
            appier.conf_r("GOOGLE_ID")
            appier.conf_r("GOOGLE_SECRET")

    def test_live(self):
        self._ensure_mock()

        admin, user, manager, social = self._accounts()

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

                response = self._get("/admin/live", "context=global")
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "User not authenticated")

                response = self._get("/admin/live", "context=global", user)
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "Not enough permissions")

                response = self._get("/admin/live", "context=global", manager)
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "Not enough permissions")

                response = self._get("/admin/live", "context=global", social)
                self.assertEqual(response.code, 303)
                self.assertEqual(response.headers["Location"], AUTHORIZE_URL)

                response = self._get("/admin/live", "context=global", admin)
                self.assertEqual(response.code, 303)
                self.assertEqual(response.headers["Location"], AUTHORIZE_URL)
        finally:
            appier.conf_r("LIVE_ID")
            appier.conf_r("LIVE_SECRET")

    def test_unlink_live(self):
        admin, user, manager, social = self._accounts()

        settings = appier_extras.admin.Settings.get_settings()
        settings.live_token = "token"
        settings.save()

        response = self._get("/admin/live/unlink", "context=global")
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "User not authenticated")

        response = self._get("/admin/live/unlink", "context=global", user)
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "Not enough permissions")

        response = self._get("/admin/live/unlink", "context=global", manager)
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "Not enough permissions")

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.live_token, "token")

        response = self._get("/admin/live/unlink", "context=global", social)
        self.assertEqual(response.code, 303)

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.live_token, None)

        settings.live_token = "token"
        settings.save()

        response = self._get("/admin/live/unlink", "context=global", admin)
        self.assertEqual(response.code, 303)

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.live_token, None)

    def test_unset_live(self):
        account = self._account("user")
        account.live_id = "id"
        account.live_token = "token"
        account.twitter_username = "other"
        account.save()

        response = self.app.get("/admin/live/unset")
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "User not authenticated")

        account = account.reload(rules=False)
        self.assertEqual(account.live_id, "id")
        self.assertEqual(account.live_token, "token")

        response = self.app.get("/admin/live/unset", query="skey=" + account.key)
        self.assertEqual(response.code, 303)

        account = account.reload(rules=False)
        self.assertEqual(account.live_id, None)
        self.assertEqual(account.live_token, None)
        self.assertEqual(account.twitter_username, "other")

    def test_oauth_live(self):
        self._ensure_mock()

        admin, user, manager, social = self._accounts()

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

            with mock.patch.dict(sys.modules, {"live": self._module("live", api=True)}):
                query = "code=code&state=global:"

                response = self._get("/admin/live/oauth", query)
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "User not authenticated")

                response = self._get("/admin/live/oauth", query, user)
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "Not enough permissions")

                response = self._get("/admin/live/oauth", query, manager)
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "Not enough permissions")

                settings = appier_extras.admin.Settings.get_settings()
                self.assertEqual(settings.live_token, None)
                self.assertEqual(API.accesses, 0)

                response = self._get("/admin/live/oauth", query, social)
                self.assertEqual(response.code, 303)
                self.assertEqual(API.accesses, 1)

                settings = appier_extras.admin.Settings.get_settings()
                self.assertEqual(settings.live_token, "access")

                response = self._get("/admin/live/oauth", query, admin)
                self.assertEqual(response.code, 303)
                self.assertEqual(API.accesses, 2)

                response = self._get("/admin/live/oauth", "code=code&state=global")
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "User not authenticated")

                response = self._get(
                    "/admin/live/oauth", "code=code&state=global", admin
                )
                self.assertEqual(response.code, 303)
                self.assertEqual(API.accesses, 3)
        finally:
            appier.conf_r("LIVE_ID")
            appier.conf_r("LIVE_SECRET")

    def test_twitter(self):
        self._ensure_mock()

        admin, user, manager, social = self._accounts()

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

                response = self._get("/admin/twitter", "context=global")
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "User not authenticated")

                response = self._get("/admin/twitter", "context=global", user)
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "Not enough permissions")

                response = self._get("/admin/twitter", "context=global", manager)
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "Not enough permissions")

                response = self._get("/admin/twitter", "context=global", social)
                self.assertEqual(response.code, 303)
                self.assertEqual(response.headers["Location"], AUTHORIZE_URL)

                response = self._get("/admin/twitter", "context=global", admin)
                self.assertEqual(response.code, 303)
                self.assertEqual(response.headers["Location"], AUTHORIZE_URL)
        finally:
            appier.conf_r("TWITTER_KEY")
            appier.conf_r("TWITTER_SECRET")

    def test_unlink_twitter(self):
        admin, user, manager, social = self._accounts()

        settings = appier_extras.admin.Settings.get_settings()
        settings.twitter_token = "token"
        settings.twitter_token_secret = "secret"
        settings.save()

        response = self._get("/admin/twitter/unlink", "context=global")
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "User not authenticated")

        response = self._get("/admin/twitter/unlink", "context=global", user)
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "Not enough permissions")

        response = self._get("/admin/twitter/unlink", "context=global", manager)
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "Not enough permissions")

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.twitter_token, "token")
        self.assertEqual(settings.twitter_token_secret, "secret")

        response = self._get("/admin/twitter/unlink", "context=global", social)
        self.assertEqual(response.code, 303)

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.twitter_token, None)
        self.assertEqual(settings.twitter_token_secret, None)

        settings.twitter_token = "token"
        settings.save()

        response = self._get("/admin/twitter/unlink", "context=global", admin)
        self.assertEqual(response.code, 303)

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.twitter_token, None)

    def test_unset_twitter(self):
        account = self._account("user")
        account.twitter_username = "id"
        account.twitter_token = "token"
        account.github_login = "other"
        account.save()

        response = self.app.get("/admin/twitter/unset")
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "User not authenticated")

        account = account.reload(rules=False)
        self.assertEqual(account.twitter_username, "id")
        self.assertEqual(account.twitter_token, "token")

        response = self.app.get("/admin/twitter/unset", query="skey=" + account.key)
        self.assertEqual(response.code, 303)

        account = account.reload(rules=False)
        self.assertEqual(account.twitter_username, None)
        self.assertEqual(account.twitter_token, None)
        self.assertEqual(account.github_login, "other")

    def test_oauth_twitter(self):
        self._ensure_mock()

        admin, user, manager, social = self._accounts()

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

            with mock.patch.dict(
                sys.modules, {"twitter": self._module("twitter", api=True)}
            ):
                query = "oauth_verifier=verifier&state=global:"

                response = self._get("/admin/twitter/oauth", query)
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "User not authenticated")

                response = self._get("/admin/twitter/oauth", query, user)
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "Not enough permissions")

                response = self._get("/admin/twitter/oauth", query, manager)
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "Not enough permissions")

                settings = appier_extras.admin.Settings.get_settings()
                self.assertEqual(settings.twitter_token, None)
                self.assertEqual(settings.twitter_token_secret, None)
                self.assertEqual(API.accesses, 0)

                response = self._get("/admin/twitter/oauth", query, social)
                self.assertEqual(response.code, 303)
                self.assertEqual(API.accesses, 1)

                settings = appier_extras.admin.Settings.get_settings()
                self.assertEqual(settings.twitter_token, "access")
                self.assertEqual(settings.twitter_token_secret, "access_secret")

                response = self._get("/admin/twitter/oauth", query, admin)
                self.assertEqual(response.code, 303)
                self.assertEqual(API.accesses, 2)

                response = self._get(
                    "/admin/twitter/oauth", "oauth_verifier=verifier&state=global"
                )
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "User not authenticated")

                response = self._get(
                    "/admin/twitter/oauth",
                    "oauth_verifier=verifier&state=global",
                    admin,
                )
                self.assertEqual(response.code, 303)
                self.assertEqual(API.accesses, 3)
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
            module.API = TwitterAPI if name == "twitter" else API
        return module

    def _message(self, response):
        data = json.loads(response.data.decode("utf-8"))
        return data["message"]

    def _get(self, location, query, account=None):
        if account:
            query += "&skey=" + account.key
        return self.app.get(location, query=query)

    def _account(self, username, type=None, tokens=None):
        account = appier_extras.admin.Account(
            username=username,
            email=username + "@domain.com",
            password="password",
            password_confirm="password",
            type=type or appier_extras.admin.Account.USER_TYPE,
        )
        account.save()
        if tokens:
            role = appier_extras.admin.Role()
            role.name = username
            role.tokens = tokens
            role.save()
            account = account.reload(rules=False)
            account.add_role_s(role.name)
        return account.reload(rules=False)

    def _accounts(self):
        admin = self._account("admin", type=appier_extras.admin.Account.ADMIN_TYPE)
        user = self._account("user")
        manager = self._account("manager", tokens=["admin"])
        social = self._account("social", tokens=["admin.social"])
        return admin, user, manager, social
