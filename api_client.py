"""
API клієнт для взаємодії з Kickbacks Backend
Імітує MetricsClient та PortfolioClient з розширення
"""
import json
import uuid
import requests
from typing import Optional, Dict, Any, List
from datetime import datetime

from config import (
    BACKEND_BASE,
    EXTENSION_VERSION,
    CLAUDE_CODE_VERSION,
    USER_AGENT,
    REQUEST_TIMEOUT
)


def generate_event_uuid() -> str:
    """Генерує UUID для метрик події"""
    return str(uuid.uuid4())


class APIClient:
    """Клієнт для роботи з Kickbacks API"""

    def __init__(self, auth_client):
        self.auth = auth_client
        self.base_url = BACKEND_BASE
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': USER_AGENT,
            'Content-Type': 'application/json'
        })

    def _get_headers(self, include_auth: bool = True) -> Dict[str, str]:
        """Повертає заголовки для запиту"""
        headers = {}
        if include_auth:
            headers.update(self.auth.get_auth_headers())
        return headers

    def fetch_portfolio(self, campaign_id: str = "") -> Optional[Dict[str, Any]]:
        """
        Отримує portfolio (активну рекламу)
        Відповідає /v1/portfolio endpoint
        """
        try:
            url = f"{self.base_url}/v1/portfolio"
            params = {
                'claude_code_version': CLAUDE_CODE_VERSION
            }
            if campaign_id:
                params['campaign'] = campaign_id

            response = self.session.get(
                url,
                params=params,
                headers=self._get_headers(),
                timeout=REQUEST_TIMEOUT
            )

            if not response.ok:
                print(f"⚠️  Помилка отримання portfolio: {response.status_code}")
                return None

            data = response.json()

            # Парсимо відповідь як в extension.js
            ads = []
            for a in data.get('ads', []):
                ads.append({
                    'ad_id': a.get('ad_id'),
                    'campaign_id': a.get('campaign_id'),
                    'title_text': a.get('title_text'),
                    'click_url': a.get('click_url'),
                    'session_token': a.get('session_token', ''),
                    'icon_ref': a.get('icon_ref'),
                    'icon_url': a.get('icon_url', ''),
                })

            result = {
                'ads': ads,
                'balances': data.get('balances'),
                'view_threshold_seconds': data.get('view_threshold_seconds', 15),
                'kill': data.get('kill')
            }

            return result

        except Exception as e:
            print(f"❌ Помилка fetch_portfolio: {e}")
            return None

    def send_metric(
        self,
        event_type: str,
        ad_id: str,
        campaign_id: str,
        session_token: str = "",
        surface: str = "statusline",
        visible_ms: Optional[int] = None,
        session_nonce: Optional[str] = None,
        viewable: Optional[bool] = None,
        view_pct: Optional[int] = None,
        view_ms: Optional[int] = None,
        corr: Optional[str] = None
    ) -> Optional[int]:
        """
        Відправляє метрику на сервер
        Відповідає MetricsClient.send() з extension.js

        Returns:
            HTTP status code або None якщо помилка
        """
        try:
            event_uuid = generate_event_uuid()

            # Формуємо body як в extension.js:2067-2083
            body = {
                'event_type': event_type,
                'ad_id': ad_id,
                'campaign_id': campaign_id,
                'client_id': self.auth.client_id,
                'ts': datetime.utcnow().isoformat() + 'Z',
                'claude_code_version': CLAUDE_CODE_VERSION,
                'extension_version': EXTENSION_VERSION,
                'nonce': event_uuid
            }

            if surface:
                body['surface'] = surface

            if visible_ms is not None:
                body['visible_ms'] = visible_ms

            if session_nonce:
                body['session_nonce'] = session_nonce

            if viewable is not None:
                body['viewable'] = viewable

            if view_pct is not None:
                body['view_pct'] = view_pct

            if view_ms is not None:
                body['view_ms'] = view_ms

            if session_token:
                body['session_token'] = session_token

            # Визначаємо endpoint
            token = self.auth.get_access_token()
            path = "/v1/metrics" if token else "/v1/metrics/demo"

            if not token:
                body['ext'] = {
                    'demo': True
                }

            # Формуємо заголовки
            headers = self._get_headers()
            if corr:
                headers['X-Kickbacks-Corr'] = corr
                headers['X-Vibe-Corr'] = corr  # legacy

            # Відправляємо
            response = self.session.post(
                f"{self.base_url}{path}",
                json=body,
                headers=headers,
                timeout=REQUEST_TIMEOUT
            )

            if not response.ok:
                print(f"⚠️  Метрика {event_type} не відправлена: {response.status_code}")

            return response.status_code

        except Exception as e:
            print(f"❌ Помилка send_metric ({event_type}): {e}")
            return None

    def get_earnings(self) -> Optional[Dict[str, Any]]:
        """Отримує баланс користувача (якщо є endpoint)"""
        # Цей метод можна розширити якщо є окремий endpoint для earnings
        # Зараз earnings приходять в portfolio response
        portfolio = self.fetch_portfolio()
        if portfolio:
            return portfolio.get('balances')
        return None
