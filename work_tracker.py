"""
Трекер часу роботи та статистики заробітку
"""
import json
import time
from pathlib import Path
from typing import Optional, Dict, Any
from datetime import datetime

from config import STORAGE_DIR

TRACKER_FILE = STORAGE_DIR / "work_tracker.json"


class WorkTracker:
    """Відстежує час роботи та розраховує прибуток"""

    def __init__(self):
        self.data = self._load()
        self.session_start_time = time.time()
        self.session_start_balance = None

    def _load(self) -> Dict[str, Any]:
        """Завантажує дані з файлу"""
        if TRACKER_FILE.exists():
            try:
                return json.loads(TRACKER_FILE.read_text())
            except:
                pass

        # Дефолтна структура
        return {
            'total_runtime_seconds': 0,  # Загальний час роботи
            'total_cycles': 0,           # Всього циклів
            'total_clicks': 0,           # Всього кліків
            'total_earned_usd': 0.0,     # Загальний заробіток за весь час
            'today_date': None,          # Дата поточного дня (для скидання today_earned)
            'today_earned_usd': 0.0,     # Заробіток сьогодні
            'today_start_balance': 0.0,  # Баланс на початок дня
            'last_session_start': None,
            'sessions': [],              # Історія сесій
            'last_balance_check': 0.0,   # Останній перевірений баланс для трекінгу центів
            'cycles_since_last_cent': 0, # Лічильник циклів з останнього центу
            'last_cent_cycles': 0,       # Скільки циклів зайняло заробити останній цент
            'cycles_per_cent_history': [],  # Історія значень для середнього
            'avg_cycles_per_cent': 0.0,   # Середнє значення циклів на цент
            'runtime_at_last_cent': 0.0,  # Загальний час роботи при заробітку останнього центу
            'last_cent_seconds': 0.0,     # Скільки секунд зайняло заробити останній цент
            'seconds_per_cent_history': [], # Історія часу на цент
            'avg_seconds_per_cent': 0.0   # Середній час на цент
        }

    def _save(self):
        """Зберігає дані у файл"""
        try:
            TRACKER_FILE.write_text(json.dumps(self.data, indent=2))
        except Exception as e:
            print(f"⚠️  Помилка збереження tracker: {e}")

    def _check_day_change(self, current_balance: float):
        """Перевіряє зміну дня або скидання балансу в API"""
        # Автоматичне виправлення залишків старого багу (від'ємного накопиченого балансу)
        if self.data.get('total_earned_usd', 0.0) < 0:
            self.data['total_earned_usd'] = current_balance
            self._save()

        today = datetime.utcnow().strftime('%Y-%m-%d')
        day_changed = self.data.get('today_date') != today
        balance_reset = current_balance < self.data.get('today_start_balance', 0.0)

        if day_changed or balance_reset:
            # Зберігаємо накопичений за день заробіток в загальний
            if self.data.get('today_earned_usd', 0.0) > 0:
                self.data['total_earned_usd'] = self.data.get('total_earned_usd', 0.0) + self.data.get('today_earned_usd', 0.0)
            
            self.data['today_date'] = today
            self.data['today_start_balance'] = current_balance
            self.data['today_earned_usd'] = 0.0
            self._save()
        else:
            if 'today_start_balance' not in self.data:
                self.data['today_start_balance'] = current_balance
            self.data['today_earned_usd'] = current_balance - self.data['today_start_balance']

    def start_session(self, current_balance: float):
        """Початок нової сесії"""
        self.session_start_time = time.time()
        self.session_start_balance = current_balance

        self._check_day_change(current_balance)

        self.data['last_session_start'] = datetime.utcnow().isoformat()
        self._save()

    def update_stats(self, cycles: int = 0, clicks: int = 0, current_balance: float = 0):
        """Оновлює статистику"""
        if cycles > 0:
            self.data['total_cycles'] += cycles
            self.data['cycles_since_last_cent'] = self.data.get('cycles_since_last_cent', 0) + cycles
        if clicks > 0:
            self.data['total_clicks'] += clicks

        # Трекінг балансу для визначення заробітку центів
        if current_balance > 0:
            self._check_day_change(current_balance)
            if 'last_balance_check' not in self.data or self.data['last_balance_check'] == 0:
                self.data['last_balance_check'] = current_balance
                self.data['runtime_at_last_cent'] = self.get_total_runtime_seconds()
            else:
                # Скільки центів заробили з останньої перевірки
                cents_earned = int((current_balance - self.data['last_balance_check']) * 100)

                if cents_earned >= 1:
                    # Заробили мінімум 1 цент!
                    cycles_for_cent = self.data.get('cycles_since_last_cent', 0)
                    self.data['last_cent_cycles'] = cycles_for_cent

                    # Додаємо в історію
                    if 'cycles_per_cent_history' not in self.data:
                        self.data['cycles_per_cent_history'] = []
                    self.data['cycles_per_cent_history'].append(cycles_for_cent)

                    # Тримаємо останні 100
                    if len(self.data['cycles_per_cent_history']) > 100:
                        self.data['cycles_per_cent_history'] = self.data['cycles_per_cent_history'][-100:]

                    # Середнє циклів
                    self.data['avg_cycles_per_cent'] = sum(self.data['cycles_per_cent_history']) / len(self.data['cycles_per_cent_history'])

                    # Розрахунок часу в секундах
                    current_runtime = self.get_total_runtime_seconds()
                    runtime_at_last = self.data.get('runtime_at_last_cent', 0.0)
                    if runtime_at_last == 0.0:
                        runtime_at_last = self.data.get('total_runtime_seconds', 0.0)
                    
                    seconds_for_cent = current_runtime - runtime_at_last
                    if seconds_for_cent < 0:
                        seconds_for_cent = 0.0
                    self.data['last_cent_seconds'] = seconds_for_cent

                    if 'seconds_per_cent_history' not in self.data:
                        self.data['seconds_per_cent_history'] = []
                    self.data['seconds_per_cent_history'].append(seconds_for_cent)

                    if len(self.data['seconds_per_cent_history']) > 100:
                        self.data['seconds_per_cent_history'] = self.data['seconds_per_cent_history'][-100:]

                    # Середнє секунд
                    self.data['avg_seconds_per_cent'] = sum(self.data['seconds_per_cent_history']) / len(self.data['seconds_per_cent_history'])

                    # Оновлюємо баланс, час та скидаємо лічильник
                    self.data['last_balance_check'] = current_balance
                    self.data['runtime_at_last_cent'] = current_runtime
                    self.data['cycles_since_last_cent'] = 0

        self._save()

    def end_session(self, final_balance: float):
        """Завершення сесії"""
        session_duration = time.time() - self.session_start_time
        self.data['total_runtime_seconds'] += session_duration

        # Скільки заробили за цю сесію
        session_earned = final_balance - (self.session_start_balance or 0)

        # Оновлюємо денний заробіток (відносно today_start_balance)
        today_start = self.data.get('today_start_balance', 0.0)
        self.data['today_earned_usd'] = final_balance - today_start

        # Зберігаємо сесію
        session = {
            'start': self.data['last_session_start'],
            'duration_seconds': session_duration,
            'start_balance': self.session_start_balance,
            'end_balance': final_balance,
            'earned': session_earned
        }

        self.data['sessions'].append(session)

        # Тримаємо тільки останні 100 сесій
        if len(self.data['sessions']) > 100:
            self.data['sessions'] = self.data['sessions'][-100:]

        self._save()

    def get_total_runtime_seconds(self) -> float:
        """Повертає загальний час роботи в секундах"""
        current_session = time.time() - self.session_start_time
        return self.data['total_runtime_seconds'] + current_session

    def get_runtime_hours(self) -> float:
        """Повертає загальний час роботи в годинах"""
        return self.get_total_runtime_seconds() / 3600.0

    def calculate_earnings_rate(self, current_balance: float) -> Dict[str, float]:
        """
        Розраховує швидкість заробітку

        Returns:
            {
                'per_hour': float,
                'per_12hour': float,
                'per_day': float,
                'per_month': float,
                'total_earned': float,
                'runtime_hours': float,
                'last_cent_cycles': int,
                'avg_cycles_per_cent': float
            }
        """
        if current_balance > 0:
            self._check_day_change(current_balance)

        runtime_hours = self.get_runtime_hours()

        if runtime_hours < 0.01:
            return {
                'per_hour': 0.0,
                'per_12hour': 0.0,
                'per_day': 0.0,
                'per_month': 0.0,
                'total_earned': 0.0,
                'runtime_hours': 0.0,
                'last_cent_cycles': 0,
                'avg_cycles_per_cent': 0.0,
                'last_cent_seconds': 0.0,
                'avg_seconds_per_cent': 0.0
            }

        # Розрахунок total_earned
        today_start = self.data.get('today_start_balance', 0.0)
        today_earned = current_balance - today_start
        total_earned = self.data.get('total_earned_usd', 0.0) + today_earned

        if total_earned <= 0:
            total_earned = today_earned

        # Розрахунок ставок
        per_hour = total_earned / runtime_hours if runtime_hours > 0 else 0
        per_12hour = per_hour * 12
        per_day = per_hour * 24
        per_month = per_day * 30

        return {
            'per_hour': per_hour,
            'per_12hour': per_12hour,
            'per_day': per_day,
            'per_month': per_month,
            'total_earned': total_earned,
            'runtime_hours': runtime_hours,
            'last_cent_cycles': self.data.get('last_cent_cycles', 0),
            'avg_cycles_per_cent': self.data.get('avg_cycles_per_cent', 0.0),
            'last_cent_seconds': self.data.get('last_cent_seconds', 0.0),
            'avg_seconds_per_cent': self.data.get('avg_seconds_per_cent', 0.0)
        }

    def get_db_stats(self, current_balance: float) -> Dict[str, Any]:
        """Повертає дані готові для запису в Supabase"""
        rates = self.calculate_earnings_rate(current_balance)

        return {
            'total_cycles': self.data['total_cycles'],
            'total_clicks': self.data['total_clicks'],
            'total_runtime_seconds': self.get_total_runtime_seconds(),
            'total_earned_usd': rates['total_earned'],
            'last_cent_cycles': rates['last_cent_cycles'],
            'avg_cycles_per_cent': rates['avg_cycles_per_cent'],
            'last_cent_seconds': rates['last_cent_seconds'],
            'avg_seconds_per_cent': rates['avg_seconds_per_cent'],
            'per_hour': rates['per_hour'],
            'per_12hour': rates['per_12hour'],
            'per_day': rates['per_day'],
            'per_month': rates['per_month']
        }

    def get_stats(self) -> Dict[str, Any]:
        """Повертає статистику"""
        return {
            'total_cycles': self.data['total_cycles'],
            'total_clicks': self.data['total_clicks'],
            'runtime_hours': self.get_runtime_hours(),
            'sessions_count': len(self.data.get('sessions', [])),
            'total_earned_usd': self.data.get('total_earned_usd', 0.0),
            'today_earned_usd': self.data.get('today_earned_usd', 0.0)
        }

    def reset_stats(self):
        """Скидає всю статистику"""
        self.data = {
            'total_runtime_seconds': 0,
            'total_cycles': 0,
            'total_clicks': 0,
            'total_earned_usd': 0.0,
            'today_date': None,
            'today_earned_usd': 0.0,
            'today_start_balance': 0.0,
            'last_session_start': None,
            'sessions': [],
            'last_balance_check': 0.0,
            'cycles_since_last_cent': 0,
            'last_cent_cycles': 0,
            'cycles_per_cent_history': [],
            'avg_cycles_per_cent': 0.0,
            'runtime_at_last_cent': 0.0,
            'last_cent_seconds': 0.0,
            'seconds_per_cent_history': [],
            'avg_seconds_per_cent': 0.0
        }
        self._save()
