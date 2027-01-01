"""Authenticated client for the VW EU Data Act portal.

VW shut down the online API the carconnectivity library used, so the ID.3 is
now read from the EU-Data-Act-mandated self-service portal
(eu-data-act.vwgroup-datahub.com; eu-data-act.drivesomethinggreater.com
until 2026-11-16), which emits a ~15-min ZIP export of a
flat key/value telemetry dump.

Auth is the VW ID OIDC form-login. Since 2026-12-28 the portal accepts only a
login that it started itself (change 049): its login link sets a `login_nonce`
cookie and gives the authorize URL, on group.identity.vwgroup.io. The login
redirect chain drops an `access_token` (a 60-min VW ID JWT) plus session
cookies into the cookie jar; subsequent proxy_api calls just carry the jar.

The fragile OIDC form-scraping flow is ported from the MIT-licensed
mikrohard/hass-vw-eu-data-act (via jochen/vw-euda-mqtt), adapted to
synchronous `requests` and this project's config/secret layout.
"""
import io
import json
import os
import pickle
import re
import uuid
import zipfile
from html.parser import HTMLParser
from urllib.parse import parse_qs, urljoin, urlparse

import requests

from config import generalConfig as c
from config import vwEudaConfig as cfg
from secret import carConnectivityConfig
from common import get_logger

log = get_logger("vw_euda")

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36"
)
NO_CONTENT_SUFFIX = "_no_content_found.zip"

# The portal's login link. It answers 500 without a portal page as Referer;
# the country and the language of that page go into the login (change 049).
_LOGIN_START = cfg["base_url"] + "/services/redirect/authentication"
_LOGIN_PAGE = (f"{cfg['base_url']}/{cfg['country']}/{cfg['language']}"
               "/login.html")
# The login may land on either portal host.
_PORTAL_HOSTS = {urlparse(cfg["base_url"]).netloc,
                 urlparse(cfg["legacy_base_url"]).netloc}
_METADATA = (cfg["base_url"] +
             "/proxy_api/euda-apim/datarequest/vehicles/{vin}/metadata/partial")
_LIST = (cfg["base_url"] +
         "/proxy_api/euda-apim/datadelivery/vehicles/{vin}/{ident}/list")
_DOWNLOAD = (cfg["base_url"] +
             "/proxy_api/euda-apim/datadelivery/vehicles/{vin}/{ident}/download")


class ApiError(Exception):
    """Generic portal API failure."""


class AuthError(ApiError):
    """Authentication failed or session expired."""


def _credentials():
    """Return (email, password) from the shared carconnectivity config."""
    connectors = carConnectivityConfig["carConnectivity"]["connectors"]
    for conn in connectors:
        conf = conn.get("config", {})
        if conf.get("username") and conf.get("password"):
            return conf["username"], conf["password"]
    raise AuthError("No username/password found in carConnectivityConfig")


class _FormParser(HTMLParser):
    """Extract the first <form> action and all input fields."""

    def __init__(self):
        super().__init__()
        self.action = None
        self.fields = {}
        self._in_form = False
        self._done = False

    def handle_starttag(self, tag, attrs):
        if self._done:
            return
        a = dict(attrs)
        if tag == "form" and self.action is None:
            self.action = a.get("action")
            self._in_form = True
        elif tag == "input" and self._in_form:
            name = a.get("name")
            if name:
                self.fields[name] = a.get("value") or ""

    def handle_endtag(self, tag):
        if tag == "form" and self._in_form:
            self._in_form = False
            self._done = True


def _template_model(html):
    """Extract the VW identity `templateModel` JSON embedded in the page.

    The signin/authenticate pages carry form state (hmac, relayState, error)
    in a `window._IDK = { templateModel: {...} }` JS object, not HTML inputs.
    """
    idx = html.find("templateModel")
    if idx == -1:
        return {}
    brace = html.find("{", idx)
    if brace == -1:
        return {}
    depth = 0
    for i in range(brace, len(html)):
        ch = html[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(html[brace:i + 1])
                except ValueError:
                    return {}
    return {}


def _csrf(html):
    m = re.search(r"csrf_token\s*[:=]\s*['\"]([^'\"]+)['\"]", html)
    return m.group(1) if m else None


def _login_fields(html):
    """Collect fields for a VW identity login step (HTML inputs + JS model)."""
    parser = _FormParser()
    parser.feed(html)
    fields = dict(parser.fields)
    model = _template_model(html)
    for key in ("hmac", "relayState"):
        if model.get(key):
            fields[key] = model[key]
    email = (model.get("emailPasswordForm") or {}).get("email")
    if email:
        fields.setdefault("email", email)
    csrf = _csrf(html)
    if csrf:
        fields.setdefault("_csrf", csrf)
    return fields, parser.action


def _login_error(html):
    model = _template_model(html)
    err = model.get("error") or model.get("errorCode")
    if isinstance(err, dict):
        return err.get("text") or err.get("errorCode") or str(err)
    return str(err) if err else None


def _without_query(url):
    """Host and path of a URL: a login URL can hold a code or a state."""
    parsed = urlparse(url)
    return parsed.netloc + parsed.path


def _identity_url(url):
    """Return url if it is https on a VW identity host, else raise ApiError."""
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.netloc not in cfg["identity_hosts"]:
        raise ApiError(
            f"Login at an unexpected address ({_without_query(url)})")
    return url


def _stop_on_captcha(fields):
    """A captcha is for the owner: never send credentials with it."""
    if "captcha" in fields:
        raise AuthError("VW asks for a captcha; sign in with a browser")


class EudaClient:
    """Authenticated, session-reusing client for the EU Data Act portal."""

    def __init__(self):
        self._email, self._password = _credentials()
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": USER_AGENT})
        self._logged_in = False
        self._cookie_file = cfg.get("cookie_file")
        self._load_cookies()

    # -- cookie persistence (lockout safety: reuse a session across polls) --

    def _load_cookies(self):
        if not self._cookie_file or not os.path.exists(self._cookie_file):
            return
        try:
            with open(self._cookie_file, "rb") as fh:
                self._session.cookies.update(pickle.load(fh))
            # Assume a persisted jar is usable; a 401 triggers re-login.
            self._logged_in = True
            if c["debug"]:
                print("[vw_euda] Loaded cookies from disk")
        except Exception as e:
            print(f"[vw_euda] Could not load cookies: {e}")

    def _save_cookies(self):
        if not self._cookie_file:
            return
        try:
            with open(self._cookie_file, "wb") as fh:
                pickle.dump(self._session.cookies, fh)
        except Exception as e:
            print(f"[vw_euda] Could not save cookies: {e}")

    # -- authentication ----------------------------------------------------

    def login(self):
        """Run the full OIDC login, populating the session cookie jar."""
        try:
            self._login()
        except requests.RequestException as e:
            # The text of e can hold a login URL with its code (change 049).
            raise ApiError(
                f"Network error during login: {type(e).__name__}") from None

    def _start_portal_login(self):
        """Start the login at the portal; return the authorize URL it gives.

        The portal also sets the login_nonce cookie. Without it the callback
        sets no access_token (change 049).
        """
        r = self._session.get(
            _LOGIN_START, params={"brand": cfg["brand"], "method": "login"},
            headers={"Referer": _LOGIN_PAGE}, timeout=20,
            allow_redirects=False)
        location = r.headers.get("Location")
        if r.status_code not in (301, 302, 303) or not location:
            raise ApiError(
                f"Portal did not start the login (HTTP {r.status_code})")
        # The authorize URL is the `redirect` parameter of a script page.
        location = urljoin(r.url, location)
        query = parse_qs(urlparse(location).query)
        return _identity_url(query.get("redirect", [location])[0])

    def _login(self):
        s = self._session
        # Start from an empty jar (change 041). A stale jar (old identity
        # SESSION cookies, an old access_token) broke the login on
        # 2026-11-18, and an old token could hide a failed login. With
        # prompt=login the flow needs no earlier cookie.
        s.cookies.clear()

        # 1. The portal starts the login, then open the sign-in page.
        r = s.get(self._start_portal_login(), timeout=20)
        signin_url, signin_html = _identity_url(r.url), r.text
        fields, action = _login_fields(signin_html)

        # 2. Send the credentials; follow the redirects back to the portal,
        #    which sets the session cookies via /services/callbacklogin.
        _stop_on_captcha(fields)
        if {"state", "username", "password"} <= fields.keys():
            # The new identity service: one form, posted to its own URL.
            fields.update(username=self._email, password=self._password,
                          action="default")
            r = s.post(_identity_url(urljoin(signin_url, action or "")),
                       data=fields, headers={"Referer": signin_url},
                       timeout=20)
        else:
            r = self._two_step_form(signin_url, fields, action)
        landing = r.url
        has_token = "access_token" in [ck.name for ck in s.cookies]
        if any(part in landing
               for part in ("signin-service", "/u/login", "/error")):
            raise AuthError(
                _login_error(r.text) or "Login failed - check email/password")
        if urlparse(landing).netloc not in _PORTAL_HOSTS:
            raise AuthError("Login did not complete (ended at "
                            f"{_without_query(landing)})")
        # The redirect chain already dropped the session cookies by the time
        # the browser lands on the portal page, so the landing page's own
        # status is irrelevant — the portal has served 404s for its post-login
        # landing URL while the session was perfectly valid. Only treat a
        # missing access_token as a real failure.
        if not has_token:
            raise AuthError(
                _login_error(r.text)
                or f"Login rejected (no access_token, HTTP {r.status_code})")

        self._logged_in = True
        self._save_cookies()
        if c["debug"]:
            print("[vw_euda] Login OK, access_token present:",
                  "access_token" in [ck.name for ck in s.cookies])

    def _two_step_form(self, signin_url, fields, action):
        """The old VW identity form: the email first, then the password."""
        s = self._session
        if "hmac" not in fields or "_csrf" not in fields:
            raise AuthError(
                f"Could not parse sign-in form (fields: {sorted(fields)})")
        fields["email"] = self._email
        r = s.post(_identity_url(urljoin(signin_url, action or "")),
                   data=fields, headers={"Referer": signin_url}, timeout=20)
        auth_url, auth_html = r.url, r.text

        # The password (authenticate) page: fields live in the JS model.
        fields2, action2 = _login_fields(auth_html)
        if "hmac" not in fields2 or "_csrf" not in fields2:
            raise AuthError(
                _login_error(auth_html)
                or "Identity portal did not return the password form "
                "(check the email address or the login flow changed)")
        _stop_on_captcha(fields2)
        fields2["email"] = self._email
        fields2["password"] = self._password
        # Post to the clean authenticate action; keeping ?relayState= 400s.
        if action2:
            authenticate_action = urljoin(auth_url, action2)
        else:
            authenticate_action = auth_url.split("?", 1)[0]
        return s.post(_identity_url(authenticate_action), data=fields2,
                      headers={"Referer": auth_url}, timeout=20)

    def ensure_login(self):
        if not self._logged_in:
            self.login()

    # -- authenticated requests -------------------------------------------

    def _get(self, url, headers=None, _retry=True):
        self.ensure_login()
        try:
            r = self._session.get(url, headers=headers or {}, timeout=30)
        except requests.RequestException as e:
            raise ApiError(f"Connection error for {url}: {e}") from e
        if r.status_code in (401, 403) and _retry:
            # The normal hourly re-login: INFO, not WARNING (change 020 revision 5).
            log.info(f"Session expired ({r.status_code}); re-authenticating")
            self._logged_in = False
            self.login()
            return self._get(url, headers=headers, _retry=False)
        if r.status_code >= 400:
            raise ApiError(f"GET {url} -> HTTP {r.status_code}")
        return r

    def get_json(self, url, headers=None):
        r = self._get(url, headers=headers)
        try:
            return r.json()
        except ValueError as e:
            raise ApiError(f"Invalid JSON from {url}: {e}") from e

    def get_identifier(self, vin):
        """Return the standing data-request Identifier for a VIN."""
        meta = self.get_json(_METADATA.format(vin=vin),
                             headers={"type": "partial"})
        ident = meta.get("Identifier")
        if not ident:
            raise ApiError(f"No Identifier in metadata: {meta}")
        return ident

    def list_datasets(self, vin, ident):
        """Return [{name, createdOn, size}], newest-first (portal order)."""
        url = _LIST.format(vin=vin, ident=ident)
        data = self.get_json(url, headers={"type": "partial"})
        files = data if isinstance(data, list) else data.get("files", [])
        return [f for f in files
                if not str(f.get("name", "")).endswith(NO_CONTENT_SUFFIX)]

    def download_dataset(self, vin, ident, name):
        """Download one ZIP by name and return the parsed JSON inside it."""
        url = _DOWNLOAD.format(vin=vin, ident=ident)
        headers = {"filename": name, "type": "partial"}
        r = self._get(url, headers=headers)
        try:
            with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
                members = [n for n in zf.namelist()
                           if n.lower().endswith(".json")]
                if not members:
                    raise ApiError(f"No JSON inside {name}")
                return json.loads(zf.read(members[0]).decode("utf-8"))
        except (zipfile.BadZipFile, ValueError) as e:
            raise ApiError(f"Could not read {name}: {e}") from e

    def relation_nickname(self, vin):
        """Best-effort friendly vehicle name (e.g. 'ID.3'). None on failure."""
        url = (cfg["base_url"] +
               f"/proxy_api/vum/v2/users/me/relations/{vin}")
        try:
            rel = self.get_json(
                url, headers={"traceid": f"vehicle-relation-{uuid.uuid4()}"})
            return (rel.get("relation") or {}).get("vehicleNickname")
        except ApiError:
            return None
