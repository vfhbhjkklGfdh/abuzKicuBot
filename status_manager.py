"""
Менеджер стану для відстеження роботи AUTO MODE
"""
import json
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from typing import Optional, Dict, Any
from config import STORAGE_DIR

STATUS_FILE = STORAGE_DIR / "bot_status.json"


class StatusManager:
    """Менеджер стану роботи"""

    def __init__(self):
        self.data = self._load()

    def _load(self) -> Dict[str, Any]:
        """Завантажує стан з файлу"""
        if STATUS_FILE.exists():
            try:
                return json.loads(STATUS_FILE.read_text(encoding='utf-8'))
            except:
                pass

        return {
            'last_task': None,
            'last_started': None,
            'last_stopped': None,
            'is_active': False,
            'cycles_count': 0,
            'clicks_count': 0
        }

    def _save(self):
        """Зберігає стан у файл"""
        try:
            STATUS_FILE.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding='utf-8')
        except Exception as e:
            print(f"Status save error: {e}")

    def start_task(self, task_name: str):
        """Початок задачі"""
        self.data['last_task'] = task_name
        self.data['last_started'] = datetime.now(ZoneInfo("Europe/Kyiv")).isoformat()
        self.data['is_active'] = True
        self.data['cycles_count'] = 0
        self.data['clicks_count'] = 0
        self._save()

    def stop_task(self):
        """Зупинка задачі"""
        self.data['last_stopped'] = datetime.now(ZoneInfo("Europe/Kyiv")).isoformat()
        self.data['is_active'] = False
        self._save()

    def update_counters(self, cycles: int = 0, clicks: int = 0):
        """Оновлення лічильників"""
        if cycles > 0:
            self.data['cycles_count'] = self.data.get('cycles_count', 0) + cycles
        if clicks > 0:
            self.data['clicks_count'] = self.data.get('clicks_count', 0) + clicks
        self._save()

    def get_status(self) -> Dict[str, Any]:
        """Повертає поточний стан"""
        return self.data.copy()

    def is_active(self) -> bool:
        """Чи активна задача"""
        return self.data.get('is_active', False)
