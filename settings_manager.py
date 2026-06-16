"""
Менеджер збереження та завантаження налаштувань
"""
import json
from pathlib import Path
from typing import Optional, Dict, Any
import config


class SettingsManager:
    """Менеджер для збереження налаштувань у файл"""

    def __init__(self, settings_file: Path = None):
        self.settings_file = settings_file or config.SETTINGS_FILE

    def load_settings(self) -> bool:
        """
        Завантажує налаштування з файлу і застосовує їх до config

        Returns:
            True якщо налаштування завантажено успішно
        """
        if not self.settings_file.exists():
            return False

        try:
            with open(self.settings_file, 'r', encoding='utf-8') as f:
                settings = json.load(f)

            # Застосовуємо налаштування до config
            if 'min_rotation_interval_ms' in settings:
                config.MIN_ROTATION_INTERVAL_MS = settings['min_rotation_interval_ms']

            if 'max_rotation_interval_ms' in settings:
                config.MAX_ROTATION_INTERVAL_MS = settings['max_rotation_interval_ms']

            if 'auto_mode_click_probability' in settings:
                config.AUTO_MODE_CLICK_PROBABILITY = settings['auto_mode_click_probability']

            return True

        except Exception as e:
            print(f"⚠️  Помилка завантаження налаштувань: {e}")
            return False

    def save_settings(self) -> bool:
        """
        Зберігає поточні налаштування з config у файл

        Returns:
            True якщо налаштування збережено успішно
        """
        try:
            settings = {
                'min_rotation_interval_ms': config.MIN_ROTATION_INTERVAL_MS,
                'max_rotation_interval_ms': config.MAX_ROTATION_INTERVAL_MS,
                'auto_mode_click_probability': config.AUTO_MODE_CLICK_PROBABILITY,
                'version': '1.0'
            }

            with open(self.settings_file, 'w', encoding='utf-8') as f:
                json.dump(settings, f, indent=2, ensure_ascii=False)

            return True

        except Exception as e:
            print(f"⚠️  Помилка збереження налаштувань: {e}")
            return False

    def get_current_settings(self) -> Dict[str, Any]:
        """Повертає поточні налаштування"""
        return {
            'min_rotation_interval_ms': config.MIN_ROTATION_INTERVAL_MS,
            'max_rotation_interval_ms': config.MAX_ROTATION_INTERVAL_MS,
            'auto_mode_click_probability': config.AUTO_MODE_CLICK_PROBABILITY
        }

    def reset_to_defaults(self) -> bool:
        """
        Скидає налаштування до значень за замовчуванням

        Returns:
            True якщо налаштування скинуто успішно
        """
        try:
            config.MIN_ROTATION_INTERVAL_MS = 75000  # 1:15
            config.MAX_ROTATION_INTERVAL_MS = 90000  # 1:30
            config.AUTO_MODE_CLICK_PROBABILITY = 0.9  # 90%

            # Видаляємо файл налаштувань
            if self.settings_file.exists():
                self.settings_file.unlink()

            return True

        except Exception as e:
            print(f"⚠️  Помилка скидання налаштувань: {e}")
            return False
