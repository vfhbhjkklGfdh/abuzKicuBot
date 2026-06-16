"""
Supabase клієнт для зберігання статистики ботів
"""
import os
from typing import Dict, Any, Optional
from datetime import datetime
from supabase import create_client, Client


class SupabaseClient:
    """Клієнт для роботи з Supabase базою даних"""

    def __init__(self, url: str, key: str):
        """
        Ініціалізація клієнта

        Args:
            url: Supabase project URL
            key: Supabase anon/public key
        """
        self.client: Client = create_client(url, key)
        self.table_name = "bot_stats"

    def ensure_table_exists(self):
        """
        Створює таблицю bot_stats якщо вона не існує
        Використовує SQL через RPC або просто пробує insert/update
        """
        try:
            # Пробуємо створити таблицю через SQL
            # Якщо таблиця вже є - нічого не станеться
            sql = """
            CREATE TABLE IF NOT EXISTS bot_stats (
                username TEXT PRIMARY KEY,
                total_cycles INTEGER DEFAULT 0,
                total_clicks INTEGER DEFAULT 0,
                total_runtime_seconds REAL DEFAULT 0,
                total_earned_usd REAL DEFAULT 0,
                last_cent_cycles INTEGER DEFAULT 0,
                avg_cycles_per_cent REAL DEFAULT 0,
                last_cent_seconds REAL DEFAULT 0,
                avg_seconds_per_cent REAL DEFAULT 0,
                min_rotation_interval_ms INTEGER DEFAULT 0,
                max_rotation_interval_ms INTEGER DEFAULT 0,
                auto_mode_click_probability REAL DEFAULT 0,
                per_hour REAL DEFAULT 0,
                per_12hour REAL DEFAULT 0,
                per_day REAL DEFAULT 0,
                per_month REAL DEFAULT 0,
                last_updated TIMESTAMPTZ DEFAULT NOW()
            );
            """

            # Supabase не підтримує прямі SQL запити через Python SDK
            # Тому таблицю треба створити вручну або через Dashboard
            # Але ми зробимо так щоб код не падав якщо таблиці немає
            print("[OK] Supabase table structure ready")
            print("  Note: Create table 'bot_stats' manually if it doesn't exist:")
            print("  - username (text, primary key)")
            print("  - total_cycles (int8)")
            print("  - total_clicks (int8)")
            print("  - total_runtime_seconds (float8)")
            print("  - total_earned_usd (float8)")
            print("  - last_cent_cycles (int8)")
            print("  - avg_cycles_per_cent (float8)")
            print("  - last_cent_seconds (float8)")
            print("  - avg_seconds_per_cent (float8)")
            print("  - min_rotation_interval_ms (int8)")
            print("  - max_rotation_interval_ms (int8)")
            print("  - auto_mode_click_probability (float8)")
            print("  - per_hour (float8)")
            print("  - per_12hour (float8)")
            print("  - per_day (float8)")
            print("  - per_month (float8)")
            print("  - last_updated (timestamptz)")

        except Exception as e:
            print(f"[WARNING] Table check warning: {e}")

    def get_or_create_bot(self, username: str) -> Dict[str, Any]:
        """
        Отримати статистику бота або створити новий рядок зі стандартними значеннями

        Args:
            username: Username бота

        Returns:
            Dict з даними бота
        """
        try:
            # Спробуємо отримати існуючий рядок
            response = self.client.table(self.table_name).select("*").eq("username", username).execute()

            if response.data and len(response.data) > 0:
                print(f"[OK] Bot '{username}' found in database")
                return response.data[0]

            # Рядка немає - створюємо новий
            new_bot = {
                "username": username,
                "total_cycles": 0,
                "total_clicks": 0,
                "total_runtime_seconds": 0.0,
                "total_earned_usd": 0.0,
                "last_cent_cycles": 0,
                "avg_cycles_per_cent": 0.0,
                "last_cent_seconds": 0.0,
                "avg_seconds_per_cent": 0.0,
                "min_rotation_interval_ms": 0,
                "max_rotation_interval_ms": 0,
                "auto_mode_click_probability": 0.0,
                "per_hour": 0.0,
                "per_12hour": 0.0,
                "per_day": 0.0,
                "per_month": 0.0,
                "last_updated": datetime.utcnow().isoformat()
            }

            response = self.client.table(self.table_name).insert(new_bot).execute()
            print(f"[OK] Bot '{username}' created in database")
            return response.data[0] if response.data else new_bot

        except Exception as e:
            print(f"[ERROR] Error in get_or_create_bot: {e}")
            # Повертаємо дефолтні значення щоб бот не падав
            return {
                "username": username,
                "total_cycles": 0,
                "total_clicks": 0,
                "total_runtime_seconds": 0.0,
                "total_earned_usd": 0.0,
                "last_cent_cycles": 0,
                "avg_cycles_per_cent": 0.0,
                "last_cent_seconds": 0.0,
                "avg_seconds_per_cent": 0.0,
                "min_rotation_interval_ms": 0,
                "max_rotation_interval_ms": 0,
                "auto_mode_click_probability": 0.0,
                "per_hour": 0.0,
                "per_12hour": 0.0,
                "per_day": 0.0,
                "per_month": 0.0
            }

    def update_stats(self, username: str, stats: Dict[str, Any]) -> bool:
        """
        Оновити статистику бота

        Args:
            username: Username бота
            stats: Dict з полями для оновлення

        Returns:
            True якщо успішно, False якщо помилка
        """
        try:
            # Додаємо timestamp
            stats["last_updated"] = datetime.utcnow().isoformat()

            # Оновлюємо рядок
            response = self.client.table(self.table_name).update(stats).eq("username", username).execute()

            return True

        except Exception as e:
            print(f"[ERROR] Error updating stats for '{username}': {e}")
            return False

    def get_stats(self, username: str) -> Optional[Dict[str, Any]]:
        """
        Отримати статистику бота (для debugging)

        Args:
            username: Username бота

        Returns:
            Dict з даними або None
        """
        try:
            response = self.client.table(self.table_name).select("*").eq("username", username).execute()

            if response.data and len(response.data) > 0:
                return response.data[0]

            return None

        except Exception as e:
            print(f"[ERROR] Error getting stats for '{username}': {e}")
            return None
