"""
Менеджер логів для Telegram бота
"""
import json
from pathlib import Path
from datetime import datetime
from typing import List
from config import STORAGE_DIR

LOGS_FILE = STORAGE_DIR / "bot_logs.json"


class LogManager:
    """Менеджер для збереження та читання логів"""

    def __init__(self, max_logs: int = 1000):
        self.max_logs = max_logs
        self.logs = self._load()

    def _load(self) -> List[str]:
        """Завантажує логи з файлу"""
        if LOGS_FILE.exists():
            try:
                data = json.loads(LOGS_FILE.read_text(encoding='utf-8'))
                return data.get('logs', [])
            except:
                pass
        return []

    def _save(self):
        """Зберігає логи у файл"""
        try:
            data = {'logs': self.logs}
            LOGS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
        except Exception as e:
            print(f"Log save error: {e}")

    def add(self, message: str):
        """Додає новий лог"""
        self.logs.append(message)

        # Обрізаємо старі логи
        if len(self.logs) > self.max_logs:
            self.logs = self.logs[-self.max_logs:]

        self._save()

    def get_recent(self, count: int = 50) -> List[str]:
        """Повертає останні N логів"""
        return self.logs[-count:]

    def get_page(self, page: int = 0, per_page: int = 20) -> tuple[List[str], int]:
        """
        Повертає сторінку логів

        Returns:
            (logs, total_pages)
        """
        total = len(self.logs)
        total_pages = (total + per_page - 1) // per_page if total > 0 else 1

        if page < 0:
            page = 0
        if page >= total_pages:
            page = total_pages - 1

        start = total - (page + 1) * per_page
        end = total - page * per_page

        if start < 0:
            start = 0

        return self.logs[start:end], total_pages

    def clear(self):
        """Очищує всі логи"""
        self.logs = []
        self._save()
