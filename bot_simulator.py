"""
Simulator для Telegram бота
Адаптована версія simulator.py для роботи в фоні
"""
import time
import uuid
import random
import requests
import asyncio
from typing import Optional, Dict, Any
from datetime import datetime
from zoneinfo import ZoneInfo

import config
from api_client import APIClient
from work_tracker import WorkTracker

MOBILE_USER_AGENTS = [
    'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1',
    'Mozilla/5.0 (Linux; Android 13; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36',
    'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36',
    'Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1'
]


def generate_session_nonce() -> str:
    return str(uuid.uuid4())[:16]


class BotSimulator:
    """Simulator для роботи в фоновому режимі через бота"""

    def __init__(self, api_client: APIClient, log_callback=None, supabase_client=None, bot_username=None, status_manager=None):
        self.api = api_client
        self.log_callback = log_callback
        self.supabase = supabase_client
        self.bot_username = bot_username
        self.status_manager = status_manager
        self.current_ad: Optional[Dict[str, Any]] = None
        self.stats = {
            'total_sessions': 0,
            'impressions_rendered': 0,
            'impressions_viewable': 0,
            'view_ticks': 0,
            'view_thresholds_met': 0,
            'clicks': 0,
            'errors': 0
        }
        self.tracker = WorkTracker()
        self.is_running = False
        self.should_stop = False
        self.session_cycles_for_prob = 0
        self.session_clicks_for_prob = 0

    def log(self, message: str):
        """Логування з callback"""
        timestamp = datetime.now(ZoneInfo("Europe/Kyiv")).strftime('%Y-%m-%d %H:%M:%S')
        log_line = f"[{timestamp}] {message}"
        if self.log_callback:
            self.log_callback(log_line)
        print(log_line)

    def _should_click(self) -> bool:
        """Повертає True з ймовірністю config.AUTO_MODE_CLICK_PROBABILITY з алгоритмом стабілізації"""
        import config
        target_prob = getattr(config, 'AUTO_MODE_CLICK_PROBABILITY', 1.0)
        
        self.session_cycles_for_prob += 1
        expected_clicks = self.session_cycles_for_prob * target_prob
        debt = expected_clicks - self.session_clicks_for_prob
        
        # Коригуємо ймовірність на основі боргу (відхилення від ідеалу)
        adjusted_prob = target_prob + debt
        adjusted_prob = max(0.0, min(1.0, adjusted_prob))
        
        clicked = random.random() < adjusted_prob
        if clicked:
            self.session_clicks_for_prob += 1
            
        return clicked

    def fetch_ad(self) -> bool:
        self.log("Calling API fetch_portfolio...")
        portfolio = self.api.fetch_portfolio()
        if not portfolio:
            self.log("API Error: Failed to fetch portfolio")
            return False

        self.log(f"API Response: view_threshold_seconds={portfolio.get('view_threshold_seconds')}, kill={portfolio.get('kill')}, balances={portfolio.get('balances')}")
        
        ads = portfolio.get('ads', [])
        if not ads:
            self.log("API Response: Portfolio has no ads")
            return False

        self.current_ad = ads[0]
        self.log(f"Ad fetched successfully: ID={self.current_ad.get('ad_id')}, Title='{self.current_ad.get('title_text')}', ClickURL='{self.current_ad.get('click_url')}', SessionToken='{self.current_ad.get('session_token')[:15]}...'")
        return True

    def simulate_impression(self, surface: str = "statusline") -> bool:
        if not self.current_ad:
            self.log("Error: No current ad set for impression")
            return False

        ad_id = self.current_ad['ad_id']
        campaign_id = self.current_ad['campaign_id']
        session_token = self.current_ad.get('session_token', '')
        session_nonce = generate_session_nonce()
        corr = f"bot.{ad_id}.{int(time.time())}"

        self.log(f"Starting impression simulation: ad_id={ad_id}, campaign_id={campaign_id}, session_nonce={session_nonce}, corr={corr}")

        try:
            # impression_rendered
            self.log("Sending metric: impression_rendered...")
            status = self.api.send_metric(
                event_type='impression_rendered',
                ad_id=ad_id,
                campaign_id=campaign_id,
                session_token=session_token,
                surface=surface,
                session_nonce=session_nonce,
                corr=corr
            )
            self.log(f"Metric [impression_rendered] response status: {status}")

            if status and 200 <= status < 300:
                self.stats['impressions_rendered'] += 1
            else:
                self.stats['errors'] += 1
                self.log(f"Error: impression_rendered failed with status {status}")
                return False

            time.sleep(0.5)

            # impression_viewable
            self.log("Sending metric: impression_viewable...")
            status = self.api.send_metric(
                event_type='impression_viewable',
                ad_id=ad_id,
                campaign_id=campaign_id,
                session_token=session_token,
                surface=surface,
                session_nonce=session_nonce,
                viewable=True,
                view_pct=100,
                corr=corr
            )
            self.log(f"Metric [impression_viewable] response status: {status}")

            if status and 200 <= status < 300:
                self.stats['impressions_viewable'] += 1
            else:
                self.stats['errors'] += 1
                self.log(f"Warning: impression_viewable failed with status {status}")

            # view_tick cycles
            elapsed_ms = 0
            tick_count = 0

            while elapsed_ms < config.VIEW_THRESHOLD_MS:
                if self.should_stop:
                    self.log("Stop requested during view ticks")
                    return False

                time.sleep(config.VIEW_TICK_INTERVAL_MS / 1000.0)
                elapsed_ms += config.VIEW_TICK_INTERVAL_MS
                tick_count += 1

                self.log(f"Sending metric: view_tick ({elapsed_ms}ms)...")
                status = self.api.send_metric(
                    event_type='view_tick',
                    ad_id=ad_id,
                    campaign_id=campaign_id,
                    session_token=session_token,
                    surface=surface,
                    session_nonce=session_nonce,
                    visible_ms=elapsed_ms,
                    corr=corr
                )
                self.log(f"Metric [view_tick] ({elapsed_ms}ms) response status: {status}")

                if status and 200 <= status < 300:
                    self.stats['view_ticks'] += 1

            # view_threshold_met
            self.log("Sending metric: view_threshold_met...")
            status = self.api.send_metric(
                event_type='view_threshold_met',
                ad_id=ad_id,
                campaign_id=campaign_id,
                session_token=session_token,
                surface=surface,
                session_nonce=session_nonce,
                visible_ms=config.VIEW_THRESHOLD_MS,
                viewable=True,
                view_pct=100,
                view_ms=config.VIEW_THRESHOLD_MS,
                corr=corr
            )
            self.log(f"Metric [view_threshold_met] response status: {status}")

            if status and 200 <= status < 300:
                self.stats['view_thresholds_met'] += 1
                self.log("Credits earned successfully")
            else:
                self.stats['errors'] += 1
                self.log(f"Error: view_threshold_met failed with status {status}")

            self.stats['total_sessions'] += 1
            return True

        except Exception as e:
            self.log(f"Error during impression: {e}")
            self.stats['errors'] += 1
            return False

    def simulate_click(self, surface: str = "statusline", visible_ms: Optional[int] = None, open_url: bool = True) -> bool:
        if not self.current_ad:
            self.log("Error: No current ad set for click simulation")
            return False

        ad_id = self.current_ad['ad_id']
        campaign_id = self.current_ad['campaign_id']
        session_token = self.current_ad.get('session_token', '')
        click_url = self.current_ad.get('click_url', '')
        corr = f"bot.click.{ad_id}.{int(time.time())}"

        if visible_ms is None:
            visible_ms = random.randint(config.DEBUG_CLICK_THRESHOLD_MS, 20000)

        self.log(f"Starting click simulation: ad_id={ad_id}, campaign_id={campaign_id}, visible_ms={visible_ms}, url={click_url}")

        try:
            self.log("Sending metric: click...")
            status = self.api.send_metric(
                event_type='click',
                ad_id=ad_id,
                campaign_id=campaign_id,
                session_token=session_token,
                surface=surface,
                visible_ms=visible_ms,
                corr=corr
            )
            self.log(f"Metric [click] response status: {status}")

            if status and 200 <= status < 300:
                self.stats['clicks'] += 1
                self.log("Click metric sent successfully")

                if open_url and click_url:
                    self.log(f"Opening click URL: {click_url}")
                    self._open_click_url(click_url)

                return True
            else:
                self.stats['errors'] += 1
                self.log(f"Error: click metric failed with status {status}")
                return False

        except Exception as e:
            self.log(f"Error during click: {e}")
            self.stats['errors'] += 1
            return False

    def _open_click_url(self, url: str):
        try:
            user_agent = random.choice(MOBILE_USER_AGENTS)
            response = requests.get(
                url,
                headers={
                    'User-Agent': user_agent,
                    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                    'Accept-Language': 'en-US,en;q=0.9',
                    'Accept-Encoding': 'gzip, deflate, br',
                    'DNT': '1',
                    'Connection': 'keep-alive',
                    'Upgrade-Insecure-Requests': '1'
                },
                timeout=10,
                allow_redirects=True
            )
            self.log(f"URL opened: {response.status_code}")
        except Exception as e:
            self.log(f"URL open error: {e}")

    async def run_auto_mode_async(self):
        """AUTO MODE async для бота"""
        self.is_running = True
        self.should_stop = False

        self.log("AUTO MODE started (100% clicks)")

        initial_balance = 0
        try:
            balances = self.api.get_earnings()
            if balances:
                initial_balance = float(balances.get('today_usd', '0'))
        except:
            pass

        self.tracker.start_session(initial_balance)

        cycle = 0
        try:
            while not self.should_stop:
                cycle += 1
                self.log(f"Cycle #{cycle}")

                if not self.fetch_ad():
                    self.log("No ads, waiting 30s")
                    await asyncio.sleep(30)
                    continue

                success = self.simulate_impression()
                if success:
                    self.tracker.update_stats(cycles=1)
                    if self.status_manager:
                        self.status_manager.update_counters(cycles=1)

                    # Отримуємо баланс та синхронізуємо з Supabase
                    try:
                        balances = self.api.get_earnings()
                        if balances:
                            current_balance = float(balances.get('today_usd', '0'))
                            lifetime_balance = float(balances.get('lifetime_usd', '0'))

                            # Отримуємо старі значення для логування
                            old_today_start = self.tracker.data.get('today_start_balance', 0.0)
                            old_today_earned = self.tracker.data.get('today_earned_usd', 0.0)
                            old_total_earned = self.tracker.data.get('total_earned_usd', 0.0)

                            # Оновлюємо tracker з балансом (для трекінгу центів)
                            self.tracker.update_stats(cycles=0, clicks=0, current_balance=current_balance)

                            new_today_start = self.tracker.data.get('today_start_balance', 0.0)
                            new_today_earned = self.tracker.data.get('today_earned_usd', 0.0)
                            new_total_earned = self.tracker.data.get('total_earned_usd', 0.0)

                            self.log(f"Balance updated. API: today_usd={current_balance}, lifetime_usd={lifetime_balance}. "
                                     f"Tracker details: today_start_balance ({old_today_start} -> {new_today_start}), "
                                     f"today_earned_usd ({old_today_earned} -> {new_today_earned}), "
                                     f"total_earned_usd ({old_total_earned} -> {new_total_earned})")

                            # Синхронізуємо з Supabase
                            if self.supabase and self.bot_username:
                                db_stats = self.tracker.get_db_stats(current_balance)
                                self.log(f"Syncing stats to Supabase: {db_stats}")
                                self.supabase.update_stats(self.bot_username, db_stats)
                    except Exception as e:
                        self.log(f"Balance/sync error: {e}")

                    should_click = self._should_click()
                    if should_click:
                        await asyncio.sleep(random.uniform(0.5, 2.0))
                        clicked = self.simulate_click(open_url=True)
                        if clicked:
                            self.tracker.update_stats(clicks=1)
                            if self.status_manager:
                                self.status_manager.update_counters(clicks=1)

                            # Оновлюємо в БД
                            try:
                                if self.supabase and self.bot_username:
                                    balances = self.api.get_earnings()
                                    if balances:
                                        current_balance = float(balances.get('today_usd', '0'))
                                        db_stats = self.tracker.get_db_stats(current_balance)
                                        self.log(f"Syncing stats to Supabase after click: {db_stats}")
                                        self.supabase.update_stats(self.bot_username, db_stats)
                            except Exception as e:
                                self.log(f"Sync error after click: {e}")

                rotation_delay_ms = random.randint(config.MIN_ROTATION_INTERVAL_MS, config.MAX_ROTATION_INTERVAL_MS)
                delay_sec = rotation_delay_ms / 1000.0

                self.log(f"Waiting {delay_sec:.1f}s")

                # Sleep з перевіркою should_stop
                for _ in range(int(delay_sec)):
                    if self.should_stop:
                        break
                    await asyncio.sleep(1)

        except Exception as e:
            self.log(f"AUTO MODE error: {e}")
        finally:
            try:
                balances = self.api.get_earnings()
                if balances:
                    final_balance = float(balances.get('today_usd', '0'))
                    self.tracker.end_session(final_balance)
            except:
                pass

            self.is_running = False
            self.log(f"AUTO MODE stopped. Total cycles: {cycle}")

    def stop(self):
        """Зупинити AUTO MODE"""
        self.should_stop = True
        self.log("Stop requested")
