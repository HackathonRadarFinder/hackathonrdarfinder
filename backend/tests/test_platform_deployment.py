from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from prepare_deployment import validate_platform


def platform_environment():
    return {
        'RENDER_BACKEND_URL': 'https://radar-api.onrender.com',
        'CLOUDFLARE_FRONTEND_URL': 'https://radar.example.net',
        'DATABASE_URL': 'postgresql+psycopg://user:password@db.abc123.supabase.co:5432/postgres?sslmode=require',
        'SECRET_KEY': 's' * 40,
        'ENVIRONMENT': 'production',
        'DEBUG': 'false',
        'DISCOVERY_ENABLED': 'true',
        'COLLECTOR_RAW_DATA_DIR': '/app/collector-data/raw',
        'INGESTION_INTERVAL_SECONDS': '3600',
        'WORKER_MAX_AGE_SECONDS': '7200',
        'MAINTAINER_ALERT_WEBHOOK_URL': 'https://hooks.example.net/token',
    }


def test_platform_validation_requires_secure_webhook_for_maintainer_alerts():
    result = validate_platform(platform_environment())
    assert result['platform_configuration_valid']
    assert result['maintainer_alerts_configured']
    assert 'token' not in str(result)

    environment = platform_environment()
    environment['MAINTAINER_ALERT_WEBHOOK_URL'] = 'http://hooks.example.net/token'
    with pytest.raises(ValueError, match='MAINTAINER_ALERT_WEBHOOK_URL'):
        validate_platform(environment)


def test_platform_validation_rejects_missing_webhook():
    environment = platform_environment()
    del environment['MAINTAINER_ALERT_WEBHOOK_URL']
    with pytest.raises(ValueError, match='MAINTAINER_ALERT_WEBHOOK_URL'):
        validate_platform(environment)