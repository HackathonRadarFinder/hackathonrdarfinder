"""Send sanitized discovery-worker failure alerts to an optional webhook."""
import json
import logging
import os
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

logger = logging.getLogger(__name__)


def send_discovery_failure_alert(error_codes):
    endpoint = os.environ.get('MAINTAINER_ALERT_WEBHOOK_URL', '').strip()
    if not endpoint:
        return False
    parsed = urlsplit(endpoint)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password:
        logger.error('Maintainer alert skipped: webhook URL must be HTTPS without credentials')
        return False

    codes = sorted({
        value for value in error_codes
        if isinstance(value, str) and re.fullmatch(r'[a-z0-9_]{1,64}', value)
    })
    payload = json.dumps({
        'alert': 'discovery_worker_failed',
        'service': 'discovery-worker',
        'error_codes': codes or ['unknown_failure'],
        'occurred_at': datetime.now(timezone.utc).isoformat(),
    }).encode('utf-8')
    request = Request(endpoint, data=payload, headers={'Content-Type': 'application/json'}, method='POST')
    try:
        with urlopen(request, timeout=5) as response:
            if not 200 <= response.status < 300:
                raise OSError('Webhook returned a non-success status')
    except Exception:
        logger.warning('Maintainer alert delivery failed')
        return False
    return True