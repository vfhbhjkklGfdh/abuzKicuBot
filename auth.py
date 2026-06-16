"""
Модуль авторизації для Kickbacks Backend Simulator
Імітує логіку авторизації з розширення VS Code
"""
import json
import time
import uuid
import hashlib
import secrets
import webbrowser
from pathlib import Path
from typing import Optional, Dict, Any
from urllib.parse import urlparse, parse_qs
import requests

from config import (
    BACKEND_BASE,
    TOKEN_FILE,
    CLIENT_ID_FILE,
    REQUEST_TIMEOUT,
    POLL_TIMEOUT,
    POLL_INTERVAL,
    EXTENSION_VERSION
)


class AuthClient:
    """Клієнт авторизації для Kickbacks"""

    def __init__(self):
        self.base_url = BACKEND_BASE
        self.client_id = self._load_or_create_client_id()
        self.tokens: Optional[Dict[str, Any]] = self._load_tokens()

    def _load_or_create_client_id(self) -> str:
        """Завантажує або створює стабільний client_id"""
        if CLIENT_ID_FILE.exists():
            return CLIENT_ID_FILE.read_text().strip()

        # Генеруємо стабільний client_id (імітація device ID)
        client_id = str(uuid.uuid4())
        CLIENT_ID_FILE.write_text(client_id)
        return client_id

    def _load_tokens(self) -> Optional[Dict[str, Any]]:
        """Завантажує токени з файлу"""
        if TOKEN_FILE.exists():
            try:
                return json.loads(TOKEN_FILE.read_text())
            except:
                return None
        return None

    def _save_tokens(self, tokens: Dict[str, Any]):
        """Зберігає токени у файл"""
        self.tokens = tokens
        TOKEN_FILE.write_text(json.dumps(tokens, indent=2))

    def _clear_tokens(self):
        """Видаляє токени"""
        self.tokens = None
        if TOKEN_FILE.exists():
            TOKEN_FILE.unlink()

    def get_access_token(self) -> Optional[str]:
        """Повертає поточний access token"""
        if not self.tokens:
            return None

        # Перевіряємо чи не протермінувався токен
        if 'expires_at' in self.tokens:
            if time.time() >= self.tokens['expires_at']:
                # Спробуємо оновити токен
                if self.refresh_token():
                    return self.tokens.get('access_token')
                return None

        return self.tokens.get('access_token')

    def is_authenticated(self) -> bool:
        """Перевіряє чи авторизований користувач"""
        return self.get_access_token() is not None

    def get_auth_url(self) -> str:
        """
        Отримує URL для авторизації (без відкриття браузера)
        Для використання в Telegram боті

        Returns:
            URL авторизації з state параметром
        """
        start_response = requests.get(
            f"{self.base_url}/v1/auth/extension/start",
            allow_redirects=False,
            timeout=REQUEST_TIMEOUT
        )

        if not (300 <= start_response.status_code < 400):
            raise Exception(f"Auth start failed: {start_response.status_code}")

        auth_url = start_response.headers.get('Location')
        if not auth_url:
            raise Exception("No Location header")

        # Зберігаємо state для polling
        parsed_url = urlparse(auth_url)
        query_params = parse_qs(parsed_url.query)
        self._current_state = query_params.get('state', [None])[0]

        if not self._current_state:
            raise Exception("No state in auth URL")

        return auth_url

    def poll_for_token(self, timeout: int = 10) -> bool:
        """
        Перевіряє чи користувач авторизувався (single poll)

        Returns:
            True якщо авторизація успішна
        """
        if not hasattr(self, '_current_state') or not self._current_state:
            return False

        try:
            poll_response = requests.get(
                f"{self.base_url}/v1/auth/extension/poll",
                params={"state": self._current_state},
                timeout=timeout
            )

            poll_data = poll_response.json()

            if poll_data.get('access_token'):
                tokens = {
                    'access_token': poll_data.get('access_token'),
                    'refresh_token': poll_data.get('refresh_token'),
                    'expires_in': poll_data.get('expires_in', 3600),
                    'expires_at': time.time() + poll_data.get('expires_in', 3600)
                }
                self._save_tokens(tokens)
                delattr(self, '_current_state')
                return True

            return False

        except Exception:
            return False

    def sign_in(self) -> bool:
        """
        Інтерактивна авторизація через браузер
        Імітує логіку з extension.js _signIn()
        """
        try:
            # Крок 1: GET /v1/auth/extension/start (повертає 302 redirect)
            print("\n🔐 Починаємо авторизацію...")

            start_response = requests.get(
                f"{self.base_url}/v1/auth/extension/start",
                allow_redirects=False,  # Не слідуємо redirect автоматично
                timeout=REQUEST_TIMEOUT
            )

            # Очікуємо 3xx redirect (302, 307, 308)
            if not (300 <= start_response.status_code < 400):
                print(f"❌ Помилка початку авторизації: {start_response.status_code}")
                print(f"   Очікувався 3xx redirect, отримано {start_response.status_code}")
                return False

            # Отримуємо Location header з URL авторизації
            auth_url = start_response.headers.get('Location')
            if not auth_url:
                print("❌ Не отримано Location header від сервера")
                return False

            # Витягуємо state з URL
            parsed_url = urlparse(auth_url)
            query_params = parse_qs(parsed_url.query)
            state = query_params.get('state', [None])[0]

            if not state:
                print("❌ Не знайдено state в URL авторизації")
                return False

            print(f"\n📱 Відкриваю браузер для авторизації...")
            print(f"URL: {auth_url}\n")

            # Відкриваємо браузер
            webbrowser.open(auth_url)

            # Крок 2: Polling /v1/auth/extension/poll
            print("⏳ Очікую підтвердження авторизації в браузері...")
            print("   (натисніть Ctrl+C для скасування)\n")

            start_time = time.time()
            poll_count = 0
            max_polls = 120  # як в extension.js

            while poll_count < max_polls:
                try:
                    poll_response = requests.get(
                        f"{self.base_url}/v1/auth/extension/poll",
                        params={"state": state},
                        timeout=REQUEST_TIMEOUT
                    )

                    poll_data = poll_response.json()

                    # Перевіряємо чи є access_token
                    if poll_data.get('access_token'):
                        # Авторизація успішна
                        tokens = {
                            'access_token': poll_data.get('access_token'),
                            'refresh_token': poll_data.get('refresh_token'),
                            'expires_in': poll_data.get('expires_in', 3600),
                            'expires_at': time.time() + poll_data.get('expires_in', 3600)
                        }

                        self._save_tokens(tokens)
                        print("✅ Авторизація успішна!")
                        return True

                    # Ще не авторизовано, продовжуємо polling
                    time.sleep(POLL_INTERVAL)
                    poll_count += 1

                except KeyboardInterrupt:
                    print("\n\n⚠️  Авторизацію скасовано користувачем")
                    return False
                except Exception as e:
                    print(f"⚠️  Помилка polling: {e}")
                    time.sleep(POLL_INTERVAL)
                    poll_count += 1

            print("\n❌ Тайм-аут авторизації (polling завершено)")
            return False

        except Exception as e:
            print(f"❌ Помилка авторизації: {e}")
            return False

    def refresh_token(self) -> bool:
        """Оновлює access token використовуючи refresh token"""
        if not self.tokens or 'refresh_token' not in self.tokens:
            return False

        try:
            response = requests.post(
                f"{self.base_url}/v1/auth/refresh",
                json={
                    "refresh_token": self.tokens['refresh_token'],
                    "client_id": self.client_id
                },
                timeout=REQUEST_TIMEOUT
            )

            if response.ok:
                data = response.json()
                tokens = {
                    'access_token': data.get('access_token'),
                    'refresh_token': data.get('refresh_token', self.tokens['refresh_token']),
                    'expires_in': data.get('expires_in', 3600),
                    'expires_at': time.time() + data.get('expires_in', 3600)
                }
                self._save_tokens(tokens)
                return True

            return False

        except Exception as e:
            print(f"⚠️  Помилка оновлення токена: {e}")
            return False

    def sign_out(self) -> bool:
        """Вихід з акаунту"""
        if not self.tokens:
            print("⚠️  Ви не авторизовані")
            return False

        try:
            # Спробуємо відкликати токен на сервері
            if 'access_token' in self.tokens:
                requests.post(
                    f"{self.base_url}/v1/auth/signout",
                    headers={"Authorization": f"Bearer {self.tokens['access_token']}"},
                    timeout=REQUEST_TIMEOUT
                )

            self._clear_tokens()
            print("✅ Вихід виконано успішно")
            return True

        except Exception as e:
            # Все одно видаляємо локальні токени
            self._clear_tokens()
            print(f"⚠️  Локальний вихід виконано (помилка сервера: {e})")
            return True

    def get_auth_headers(self) -> Dict[str, str]:
        """Повертає заголовки авторизації для запитів"""
        token = self.get_access_token()
        if token:
            return {"Authorization": f"Bearer {token}"}
        return {}
