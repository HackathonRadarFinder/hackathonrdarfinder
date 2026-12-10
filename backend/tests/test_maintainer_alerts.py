import json


def test_failure_alert_sends_only_sanitized_codes(monkeypatch):
    from app.services import maintainer_alerts

    monkeypatch.setenv('MAINTAINER_ALERT_WEBHOOK_URL', 'https://hooks.example.net/secret-token')
    requests = []

    class Response:
        status = 204

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    def fake_urlopen(request, timeout):
        requests.append((request, timeout))
        return Response()

    monkeypatch.setattr(maintainer_alerts, 'urlopen', fake_urlopen)
    assert maintainer_alerts.send_discovery_failure_alert(['provider_rate_limited', 'raw token: secret'])
    request, timeout = requests[0]
    payload = json.loads(request.data)
    assert request.full_url.endswith('/secret-token')
    assert timeout == 5
    assert payload['error_codes'] == ['provider_rate_limited']
    assert 'secret-token' not in request.data.decode()


def test_failure_alert_rejects_non_https_webhook(monkeypatch):
    from app.services import maintainer_alerts

    monkeypatch.setenv('MAINTAINER_ALERT_WEBHOOK_URL', 'http://hooks.example.net/token')
    assert not maintainer_alerts.send_discovery_failure_alert(['worker_failed'])


def test_failure_alert_is_optional_when_webhook_is_not_configured(monkeypatch):
    from app.services import maintainer_alerts

    monkeypatch.delenv('MAINTAINER_ALERT_WEBHOOK_URL', raising=False)
    assert not maintainer_alerts.send_discovery_failure_alert(['worker_failed'])