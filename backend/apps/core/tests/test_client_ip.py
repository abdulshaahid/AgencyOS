"""Client IPs behind our reverse proxy: a caller must not be able to choose its own address by sending
X-Forwarded-For (which would forge audit entries and dodge per-IP rate limits)."""

from django.test import RequestFactory, SimpleTestCase, override_settings
from rest_framework.request import Request
from rest_framework.settings import api_settings
from rest_framework.throttling import AnonRateThrottle

from apps.core.middleware import client_ip


class ClientIpTests(SimpleTestCase):
    rf = RequestFactory()

    def req(self, xff=None):
        extra = {"REMOTE_ADDR": "10.0.0.2"}
        if xff is not None:
            extra["HTTP_X_FORWARDED_FOR"] = xff
        return self.rf.get("/api/health", **extra)

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_one_proxy_uses_the_hop_it_added_not_the_forged_ones(self):
        self.assertEqual(client_ip(self.req("6.6.6.6, 203.0.113.9")), "203.0.113.9")
        self.assertEqual(client_ip(self.req("203.0.113.9")), "203.0.113.9")

    @override_settings(TRUSTED_PROXY_COUNT=2)
    def test_two_proxies(self):
        self.assertEqual(client_ip(self.req("6.6.6.6, 203.0.113.9, 172.18.0.5")), "203.0.113.9")

    @override_settings(TRUSTED_PROXY_COUNT=0)
    def test_no_proxy_ignores_the_header(self):
        self.assertEqual(client_ip(self.req("6.6.6.6")), "10.0.0.2")

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_no_header_falls_back_to_the_socket(self):
        self.assertEqual(client_ip(self.req()), "10.0.0.2")

    def test_rate_limit_identity_ignores_forged_hops(self):
        # Configured from TRUSTED_PROXY_COUNT; with NUM_PROXIES unset DRF would key on the whole header,
        # letting a client get a fresh limit per request by changing the forged part.
        self.assertIsNotNone(api_settings.NUM_PROXIES)
        throttle = AnonRateThrottle()
        a = throttle.get_ident(Request(self.req("1.1.1.1, 203.0.113.9")))
        b = throttle.get_ident(Request(self.req("2.2.2.2, 203.0.113.9")))
        self.assertEqual(a, b)
