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
        self.refresh_token = "refresh"

    def oauth_authorize(self, *args, **kwargs):
        return AUTHORIZE_URL

    def oauth_access(self, *args, **kwargs):
        return "access"

    def self_user(self, *args, **kwargs):
        return dict(emails=[dict(value="admin@domain.com")])

    def token_info(self, *args, **kwargs):
        return dict(scope="email profile")


class TwitterAPI(API):
    def oauth_access(self, *args, **kwargs):
        return ("access", "access_secret")


class AdminPartTest(unittest.TestCase):
    def setUp(self):
        self.app = appier.App(
            parts=(appier_extras.admin.AdminPart,), session_c=appier.MemorySession
        )

    def tearDown(self):
        self.app.unload()
        adapter = appier.get_adapter()
        adapter.drop_db()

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

                response = self.app.get("/admin/facebook", query="context=global")
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "User not authenticated")

                admin = self._account(
                    "admin", type=appier_extras.admin.Account.ADMIN_TYPE
                )
                response = self.app.get(
                    "/admin/facebook", query="context=global&skey=" + admin.key
                )
                self.assertEqual(response.code, 303)
                self.assertEqual(response.headers["Location"], AUTHORIZE_URL)
        finally:
            appier.conf_r("FB_ID")
            appier.conf_r("FB_SECRET")

    def test_unlink_facebook(self):
        settings = appier_extras.admin.Settings.get_settings()
        settings.facebook_token = "token"
        settings.save()

        response = self.app.get("/admin/facebook/unlink", query="context=global")
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "User not authenticated")

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.facebook_token, "token")

        user = self._account("user")
        response = self.app.get(
            "/admin/facebook/unlink", query="context=global&skey=" + user.key
        )
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "Not enough permissions")

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.facebook_token, "token")

        admin = self._account("admin", type=appier_extras.admin.Account.ADMIN_TYPE)
        response = self.app.get(
            "/admin/facebook/unlink", query="context=global&skey=" + admin.key
        )
        self.assertEqual(response.code, 303)

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.facebook_token, None)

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

            with mock.patch.dict(
                sys.modules, {"facebook": self._module("facebook", api=True)}
            ):
                response = self.app.get(
                    "/admin/facebook/oauth", query="code=code&state=global:"
                )
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "User not authenticated")

                settings = appier_extras.admin.Settings.get_settings()
                self.assertEqual(settings.facebook_token, None)

                admin = self._account(
                    "admin", type=appier_extras.admin.Account.ADMIN_TYPE
                )
                response = self.app.get(
                    "/admin/facebook/oauth",
                    query="code=code&state=global:&skey=" + admin.key,
                )
                self.assertEqual(response.code, 303)

                settings = appier_extras.admin.Settings.get_settings()
                self.assertEqual(settings.facebook_token, "access")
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

                response = self.app.get("/admin/github", query="context=global")
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "User not authenticated")

                admin = self._account(
                    "admin", type=appier_extras.admin.Account.ADMIN_TYPE
                )
                response = self.app.get(
                    "/admin/github", query="context=global&skey=" + admin.key
                )
                self.assertEqual(response.code, 303)
                self.assertEqual(response.headers["Location"], AUTHORIZE_URL)
        finally:
            appier.conf_r("GITHUB_ID")
            appier.conf_r("GITHUB_SECRET")

    def test_unlink_github(self):
        settings = appier_extras.admin.Settings.get_settings()
        settings.github_token = "token"
        settings.save()

        response = self.app.get("/admin/github/unlink", query="context=global")
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "User not authenticated")

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.github_token, "token")

        user = self._account("user")
        response = self.app.get(
            "/admin/github/unlink", query="context=global&skey=" + user.key
        )
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "Not enough permissions")

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.github_token, "token")

        admin = self._account("admin", type=appier_extras.admin.Account.ADMIN_TYPE)
        response = self.app.get(
            "/admin/github/unlink", query="context=global&skey=" + admin.key
        )
        self.assertEqual(response.code, 303)

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.github_token, None)

    def test_unset_github(self):
        account = self._account("user")
        account.github_login = "octocat"
        account.github_token = "github"
        account.twitter_username = "tweeter"
        account.twitter_token = "twitter"
        account.save()

        response = self.app.get("/admin/github/unset", query="skey=" + account.key)
        self.assertEqual(response.code, 303)

        account = account.reload(rules=False)
        self.assertEqual(account.github_login, None)
        self.assertEqual(account.github_token, None)
        self.assertEqual(account.twitter_username, "tweeter")
        self.assertEqual(account.twitter_token, "twitter")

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

            with mock.patch.dict(
                sys.modules, {"github": self._module("github", api=True)}
            ):
                response = self.app.get(
                    "/admin/github/oauth", query="code=code&state=global:"
                )
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "User not authenticated")

                settings = appier_extras.admin.Settings.get_settings()
                self.assertEqual(settings.github_token, None)

                admin = self._account(
                    "admin", type=appier_extras.admin.Account.ADMIN_TYPE
                )
                response = self.app.get(
                    "/admin/github/oauth",
                    query="code=code&state=global:&skey=" + admin.key,
                )
                self.assertEqual(response.code, 303)

                settings = appier_extras.admin.Settings.get_settings()
                self.assertEqual(settings.github_token, "access")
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

                response = self.app.get("/admin/google", query="context=global")
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "User not authenticated")

                admin = self._account(
                    "admin", type=appier_extras.admin.Account.ADMIN_TYPE
                )
                response = self.app.get(
                    "/admin/google", query="context=global&skey=" + admin.key
                )
                self.assertEqual(response.code, 303)
                self.assertEqual(response.headers["Location"], AUTHORIZE_URL)
        finally:
            appier.conf_r("GOOGLE_ID")
            appier.conf_r("GOOGLE_SECRET")

    def test_unlink_google(self):
        settings = appier_extras.admin.Settings.get_settings()
        settings.google_token = "token"
        settings.google_refresh_token = "refresh"
        settings.google_email = "admin@domain.com"
        settings.google_scope = ["email"]
        settings.save()

        response = self.app.get("/admin/google/unlink", query="context=global")
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "User not authenticated")

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.google_token, "token")
        self.assertEqual(settings.google_refresh_token, "refresh")

        user = self._account("user")
        response = self.app.get(
            "/admin/google/unlink", query="context=global&skey=" + user.key
        )
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "Not enough permissions")

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.google_token, "token")
        self.assertEqual(settings.google_refresh_token, "refresh")

        admin = self._account("admin", type=appier_extras.admin.Account.ADMIN_TYPE)
        response = self.app.get(
            "/admin/google/unlink", query="context=global&skey=" + admin.key
        )
        self.assertEqual(response.code, 303)

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.google_token, None)
        self.assertEqual(settings.google_refresh_token, None)
        self.assertEqual(settings.google_email, None)
        self.assertEqual(settings.google_scope, None)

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

            with mock.patch.dict(
                sys.modules, {"google": self._module("google", api=True)}
            ):
                response = self.app.get(
                    "/admin/google/oauth", query="code=code&state=global:"
                )
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "User not authenticated")

                settings = appier_extras.admin.Settings.get_settings()
                self.assertEqual(settings.google_token, None)
                self.assertEqual(settings.google_email, None)

                admin = self._account(
                    "admin", type=appier_extras.admin.Account.ADMIN_TYPE
                )
                response = self.app.get(
                    "/admin/google/oauth",
                    query="code=code&state=global:&skey=" + admin.key,
                )
                self.assertEqual(response.code, 303)

                settings = appier_extras.admin.Settings.get_settings()
                self.assertEqual(settings.google_token, "access")
                self.assertEqual(settings.google_refresh_token, "refresh")
                self.assertEqual(settings.google_email, "admin@domain.com")
                self.assertEqual(settings.google_scope, ["email", "profile"])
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

                response = self.app.get("/admin/live", query="context=global")
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "User not authenticated")

                admin = self._account(
                    "admin", type=appier_extras.admin.Account.ADMIN_TYPE
                )
                response = self.app.get(
                    "/admin/live", query="context=global&skey=" + admin.key
                )
                self.assertEqual(response.code, 303)
                self.assertEqual(response.headers["Location"], AUTHORIZE_URL)
        finally:
            appier.conf_r("LIVE_ID")
            appier.conf_r("LIVE_SECRET")

    def test_unlink_live(self):
        settings = appier_extras.admin.Settings.get_settings()
        settings.live_token = "token"
        settings.save()

        response = self.app.get("/admin/live/unlink", query="context=global")
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "User not authenticated")

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.live_token, "token")

        user = self._account("user")
        response = self.app.get(
            "/admin/live/unlink", query="context=global&skey=" + user.key
        )
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "Not enough permissions")

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.live_token, "token")

        admin = self._account("admin", type=appier_extras.admin.Account.ADMIN_TYPE)
        response = self.app.get(
            "/admin/live/unlink", query="context=global&skey=" + admin.key
        )
        self.assertEqual(response.code, 303)

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.live_token, None)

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

            with mock.patch.dict(sys.modules, {"live": self._module("live", api=True)}):
                response = self.app.get(
                    "/admin/live/oauth", query="code=code&state=global:"
                )
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "User not authenticated")

                settings = appier_extras.admin.Settings.get_settings()
                self.assertEqual(settings.live_token, None)

                admin = self._account(
                    "admin", type=appier_extras.admin.Account.ADMIN_TYPE
                )
                response = self.app.get(
                    "/admin/live/oauth",
                    query="code=code&state=global:&skey=" + admin.key,
                )
                self.assertEqual(response.code, 303)

                settings = appier_extras.admin.Settings.get_settings()
                self.assertEqual(settings.live_token, "access")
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

                response = self.app.get("/admin/twitter", query="context=global")
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "User not authenticated")

                admin = self._account(
                    "admin", type=appier_extras.admin.Account.ADMIN_TYPE
                )
                response = self.app.get(
                    "/admin/twitter", query="context=global&skey=" + admin.key
                )
                self.assertEqual(response.code, 303)
                self.assertEqual(response.headers["Location"], AUTHORIZE_URL)
        finally:
            appier.conf_r("TWITTER_KEY")
            appier.conf_r("TWITTER_SECRET")

    def test_unlink_twitter(self):
        settings = appier_extras.admin.Settings.get_settings()
        settings.twitter_token = "token"
        settings.twitter_token_secret = "secret"
        settings.save()

        response = self.app.get("/admin/twitter/unlink", query="context=global")
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "User not authenticated")

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.twitter_token, "token")
        self.assertEqual(settings.twitter_token_secret, "secret")

        user = self._account("user")
        response = self.app.get(
            "/admin/twitter/unlink", query="context=global&skey=" + user.key
        )
        self.assertEqual(response.code, 403)
        self.assertEqual(self._message(response), "Not enough permissions")

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.twitter_token, "token")
        self.assertEqual(settings.twitter_token_secret, "secret")

        admin = self._account("admin", type=appier_extras.admin.Account.ADMIN_TYPE)
        response = self.app.get(
            "/admin/twitter/unlink", query="context=global&skey=" + admin.key
        )
        self.assertEqual(response.code, 303)

        settings = appier_extras.admin.Settings.get_settings()
        self.assertEqual(settings.twitter_token, None)
        self.assertEqual(settings.twitter_token_secret, None)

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

            with mock.patch.dict(
                sys.modules, {"twitter": self._module("twitter", api=True)}
            ):
                response = self.app.get(
                    "/admin/twitter/oauth",
                    query="oauth_verifier=verifier&state=global:",
                )
                self.assertEqual(response.code, 403)
                self.assertEqual(self._message(response), "User not authenticated")

                settings = appier_extras.admin.Settings.get_settings()
                self.assertEqual(settings.twitter_token, None)
                self.assertEqual(settings.twitter_token_secret, None)

                admin = self._account(
                    "admin", type=appier_extras.admin.Account.ADMIN_TYPE
                )
                response = self.app.get(
                    "/admin/twitter/oauth",
                    query="oauth_verifier=verifier&state=global:&skey=" + admin.key,
                )
                self.assertEqual(response.code, 303)

                settings = appier_extras.admin.Settings.get_settings()
                self.assertEqual(settings.twitter_token, "access")
                self.assertEqual(settings.twitter_token_secret, "access_secret")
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

    def _account(self, username, type=None):
        account = appier_extras.admin.Account(
            username=username,
            email=username + "@domain.com",
            password="password",
            password_confirm="password",
            type=type or appier_extras.admin.Account.USER_TYPE,
        )
        account.save()
        return account.reload(rules=False)
