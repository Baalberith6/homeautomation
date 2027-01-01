"""The login at the VW EU Data Act portal (changes 040, 041 and 049).

On 2026-11-16 VW moved the portal from eu-data-act.drivesomethinggreater.com
to eu-data-act.vwgroup-datahub.com. The old host 301s its API paths to a path
that 404s. Since 2026-12-28 the portal accepts only a login that it started
itself: its login link sets a login_nonce cookie and gives the authorize URL
of the new identity service. These tests need no network and no credentials.
"""
import os
import sys
import unittest
from urllib.parse import quote

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import vw_euda_auth as auth  # noqa: E402

NEW = "https://eu-data-act.vwgroup-datahub.com"
LEGACY = "https://eu-data-act.drivesomethinggreater.com"
START = NEW + "/services/redirect/authentication"
AUTHORIZE = "https://group.identity.vwgroup.io/authorize?client_id=x&nonce=n1"
SIGNIN = "https://group.identity.vwgroup.io/u/login?state=secret-state"
OLD_SIGNIN = "https://identity.vwgroup.io/signin-service/v1/x"

# One VW identity form step: the fields the login parser needs.
_FORM = ('<form action="/signin-service/v1/x/login/step">'
         '<input name="_csrf" value="c"><input name="hmac" value="h">'
         '</form>')


# The sign-in page of the new identity service: one form, no action.
_UNIVERSAL = ('<form method="POST">'
              '<input type="hidden" name="state" value="st">'
              '<input name="username" value=""><input name="password">'
              '</form>')
_CAPTCHA = _UNIVERSAL.replace("</form>", '<input name="captcha"></form>')


class _Resp:
    def __init__(self, url, text="", status_code=200, headers=None):
        self.url = url
        self.text = text
        self.status_code = status_code
        self.headers = headers or {}


class _FakeSession:
    """Replays the login: login link, sign-in page, portal landing."""

    def __init__(self, landing, token=True, signin=OLD_SIGNIN, page=_FORM,
                 authorize=AUTHORIZE, start_status=302):
        self.cookies = requests.cookies.RequestsCookieJar()
        self._landing = landing
        self._token = token
        self._signin = signin
        self._page = page
        self._authorize = authorize
        self._start_status = start_status
        self.gets = []      # (url, kwargs)
        self.posts = []     # (url, data, cookie names)

    def get(self, url, **kwargs):
        self.gets.append((url, kwargs))
        if url == START:
            if self._start_status != 302:
                return _Resp(url, "", self._start_status)
            self.cookies.set("login_nonce", "n1")
            return _Resp(url, "", 302, {
                "Location": "/content/euda/cz/en/redirect.html?redirect="
                            + quote(self._authorize, safe="")})
        if "identity.vwgroup.io" in url:
            return _Resp(self._signin, self._page)
        return _Resp(url, "", 406)   # the portal root

    def post(self, url, **kwargs):
        self.posts.append((url, dict(kwargs["data"]),
                           sorted(ck.name for ck in self.cookies)))
        if self._page == _FORM and len(self.posts) == 1:
            return _Resp(OLD_SIGNIN + "/login/authenticate", _FORM)
        if self._token:
            self.cookies.set("access_token", "jwt")
        return _Resp(self._landing, "", 404)


def _client(session):
    """An EudaClient with a fake session and no credentials from secret.py."""
    c = object.__new__(auth.EudaClient)
    c._email, c._password = "user@example.com", "pw"
    c._session = session
    c._logged_in = False
    c._cookie_file = None
    return c


class TestPortalUrls(unittest.TestCase):

    def test_api_urls_use_new_host(self):
        for url in (auth._METADATA, auth._LIST, auth._DOWNLOAD):
            self.assertTrue(url.startswith(NEW + "/proxy_api/euda-apim/"), url)

    def test_relation_url_uses_new_host(self):
        c = _client(_FakeSession(NEW + "/"))
        seen = []
        c.get_json = lambda url, headers=None: seen.append(url) or {}
        c.relation_nickname("VIN")
        self.assertEqual(
            seen, [NEW + "/proxy_api/vum/v2/users/me/relations/VIN"])


class TestPortalStart(unittest.TestCase):
    """The login starts at the portal's own login link (change 049)."""

    def test_login_starts_at_portal_link(self):
        s = _FakeSession(NEW + "/cz/en/home")
        _client(s).login()
        url, kwargs = s.gets[0]
        self.assertEqual(url, START)
        self.assertEqual(kwargs["params"], {
            "brand": "VOLKSWAGEN_PASSENGER_CARS", "method": "login"})
        self.assertEqual(kwargs["headers"]["Referer"],
                         NEW + "/cz/en/login.html")
        self.assertIs(kwargs["allow_redirects"], False)
        self.assertEqual(s.gets[1][0], AUTHORIZE)
        self.assertEqual(len(s.gets), 2)

    def test_nonce_cookie_in_jar_at_password_post(self):
        s = _FakeSession(NEW + "/cz/en/home", signin=SIGNIN, page=_UNIVERSAL)
        _client(s).login()
        self.assertIn("login_nonce", s.posts[-1][2])

    def test_portal_does_not_start_login(self):
        s = _FakeSession(NEW + "/cz/en/home", start_status=500)
        with self.assertRaisesRegex(auth.ApiError, "HTTP 500"):
            _client(s).login()
        self.assertEqual(s.posts, [])

    def test_unexpected_identity_host(self):
        for url in ("https://example.com/authorize?nonce=n1",
                    "http://group.identity.vwgroup.io/authorize?nonce=n1",
                    "https://group.identity.vwgroup.io.example.com/authorize"):
            with self.subTest(url=url):
                s = _FakeSession(NEW + "/cz/en/home", authorize=url)
                with self.assertRaises(auth.ApiError):
                    _client(s).login()
                self.assertEqual(s.posts, [])
                self.assertEqual(len(s.gets), 1)

    def test_form_on_other_host_gets_no_credentials(self):
        pages = {
            "sign-in page": ("https://example.com/u/login", _UNIVERSAL),
            "one-step action": (SIGNIN, _UNIVERSAL.replace(
                "<form ", '<form action="https://example.com/x" ')),
            "two-step action": (OLD_SIGNIN, _FORM.replace(
                "/signin-service/v1/x/login/step", "https://example.com/x")),
        }
        for name, (signin, page) in pages.items():
            with self.subTest(name):
                s = _FakeSession(NEW + "/cz/en/home", signin=signin, page=page)
                with self.assertRaises(auth.ApiError):
                    _client(s).login()
                self.assertEqual(s.posts, [])


class TestUniversalLogin(unittest.TestCase):
    """The one-step sign-in page of the new identity service (049)."""

    def _session(self, landing=NEW + "/cz/en/home", **kwargs):
        kwargs.setdefault("page", _UNIVERSAL)
        return _FakeSession(landing, signin=SIGNIN, **kwargs)

    def test_one_step_form_ok(self):
        s = self._session()
        c = _client(s)
        c.login()
        self.assertTrue(c._logged_in)
        self.assertEqual(len(s.posts), 1)
        url, data, _ = s.posts[0]
        self.assertEqual(url, SIGNIN)
        self.assertEqual(data, {"state": "st", "username": "user@example.com",
                                "password": "pw", "action": "default"})

    def test_bad_password(self):
        c = _client(self._session(SIGNIN, token=False))
        with self.assertRaisesRegex(auth.AuthError, "check email/password"):
            c.login()
        self.assertFalse(c._logged_in)

    def test_captcha_stops(self):
        s = self._session(page=_CAPTCHA)
        with self.assertRaisesRegex(auth.AuthError, "captcha"):
            _client(s).login()
        self.assertEqual(s.posts, [])

    def test_captcha_on_old_password_page_stops(self):
        s = _FakeSession(NEW + "/cz/en/home")
        plain_post = s.post

        def post(url, **kwargs):
            r = plain_post(url, **kwargs)
            r.text = r.text.replace("</form>", '<input name="captcha"></form>')
            return r
        s.post = post
        with self.assertRaisesRegex(auth.AuthError, "captcha"):
            _client(s).login()
        self.assertEqual(len(s.posts), 1)       # the email step only
        self.assertNotIn("password", s.posts[0][1])

    def test_error_has_no_query(self):
        c = _client(self._session(
            "https://example.com/x?code=secret-code&state=secret-state"))
        with self.assertRaises(auth.AuthError) as ctx:
            c.login()
        self.assertIn("example.com/x", str(ctx.exception))
        self.assertNotIn("secret", str(ctx.exception))

    def test_network_error_has_no_query(self):
        s = self._session()

        def broken(url, **kwargs):
            raise requests.ConnectionError(
                "Max retries exceeded with url: /login?code=secret-code")
        s.post = broken
        with self.assertRaises(auth.ApiError) as ctx:
            _client(s).login()
        self.assertIn("ConnectionError", str(ctx.exception))
        self.assertNotIn("secret", str(ctx.exception))


class TestLoginLanding(unittest.TestCase):

    def test_landing_on_new_host_ok(self):
        c = _client(_FakeSession(NEW + "/cz/en/home"))
        c.login()
        self.assertTrue(c._logged_in)

    def test_landing_on_legacy_host_ok(self):
        c = _client(_FakeSession(LEGACY + "/cz/en/home"))
        c.login()
        self.assertTrue(c._logged_in)

    def test_landing_on_other_host_fails(self):
        c = _client(_FakeSession("https://example.com/cz/en/home"))
        with self.assertRaises(auth.AuthError):
            c.login()
        self.assertFalse(c._logged_in)

    def test_landing_without_token_fails(self):
        c = _client(_FakeSession(NEW + "/cz/en/home", token=False))
        with self.assertRaises(auth.AuthError):
            c.login()


class _RecordingSession(_FakeSession):
    """A fake session that records the cookie names of each GET."""

    def __init__(self, landing, token=True):
        super().__init__(landing, token)
        self.sent = []      # cookie names before each GET

    def get(self, url, **kwargs):
        self.sent.append(sorted(ck.name for ck in self.cookies))
        return super().get(url, **kwargs)


def _stale(session):
    """Fill the jar as the pickle of 2026-11-16 did (change 041)."""
    session.cookies.set("SESSION", "old", domain="identity.vwgroup.io")
    session.cookies.set("JSESSIONID", "old", domain="identity.vwgroup.io")
    session.cookies.set("access_token", "old",
                        domain="eu-data-act.drivesomethinggreater.com")
    return session


class TestStaleJar(unittest.TestCase):
    """The login starts with an empty cookie jar (change 041)."""

    def test_no_old_cookie_sent(self):
        s = _stale(_RecordingSession(NEW + "/cz/en/home"))
        _client(s).login()
        # The login link gets no cookie; the authorize GET only its nonce.
        self.assertEqual(s.sent, [[], ["login_nonce"]])

    def test_old_token_does_not_pass_login(self):
        s = _stale(_FakeSession(NEW + "/cz/en/home", token=False))
        c = _client(s)
        with self.assertRaises(auth.AuthError):
            c.login()
        self.assertFalse(c._logged_in)

    def test_stale_jar_login_ok(self):
        s = _stale(_FakeSession(NEW + "/cz/en/home"))
        c = _client(s)
        c.login()
        self.assertTrue(c._logged_in)
        self.assertEqual(sorted((ck.name, ck.value) for ck in s.cookies),
                         [("access_token", "jwt"), ("login_nonce", "n1")])


if __name__ == "__main__":
    unittest.main()
