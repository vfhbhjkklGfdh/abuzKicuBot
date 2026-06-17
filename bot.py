import os
import asyncio
import logging
import random
from datetime import datetime
from zoneinfo import ZoneInfo
from dotenv import load_dotenv

from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, FSInputFile
from aiogram.filters import Command

from auth import AuthClient
from api_client import APIClient
from bot_simulator import BotSimulator
from settings_manager import SettingsManager
from log_manager import LogManager
from status_manager import StatusManager
import config
from supabase_client import SupabaseClient

# Завантаження .env
load_dotenv()

# Глобальні змінні Supabase
supabase_client = None
bot_username = None

# Константи
ALLOWED_USER_ID = 6133407632
TELEGRAM_BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')

# Глобальні об'єкти
auth_client = AuthClient()
api_client = APIClient(auth_client)
log_manager = LogManager()
status_manager = StatusManager()
settings_manager = SettingsManager()
simulator = None
current_task = None

async def init_supabase_and_username(bot: Bot):
    global supabase_client, bot_username

    try:
        me = await bot.get_me()
        bot_username = me.username or f"bot_{me.id}"
    except Exception as e:
        logger.error(f"Error getting bot username: {e}")
        bot_username = "unknown_bot"

    supabase_url = os.getenv('SUPABASE_URL')
    supabase_key = os.getenv('SUPABASE_KEY')

    if supabase_url and supabase_key:
        try:
            supabase_client = SupabaseClient(supabase_url, supabase_key)
            supabase_client.ensure_table_exists()
            
            # Отримуємо статистику з бази
            db_stats = supabase_client.get_or_create_bot(bot_username)
            
            # Якщо є статистика в БД, синхронізуємо її з локальним work_tracker.json
            if db_stats:
                # Відновлюємо налаштування з бази, якщо вони там встановлені та більші за 0
                db_min = db_stats.get('min_rotation_interval_ms')
                db_max = db_stats.get('max_rotation_interval_ms')
                db_prob = db_stats.get('auto_mode_click_probability')

                if db_min and db_min > 0:
                    config.MIN_ROTATION_INTERVAL_MS = db_min
                if db_max and db_max > 0:
                    config.MAX_ROTATION_INTERVAL_MS = db_max
                if db_prob is not None and db_prob > 0:
                    config.AUTO_MODE_CLICK_PROBABILITY = db_prob

                from work_tracker import WorkTracker
                tracker = WorkTracker()
                
                # Синхронізуємо накопичувальні значення з бази даних
                tracker.data['total_cycles'] = db_stats.get('total_cycles', 0)
                tracker.data['total_clicks'] = db_stats.get('total_clicks', 0)
                tracker.data['total_runtime_seconds'] = db_stats.get('total_runtime_seconds', 0.0)
                tracker.data['total_earned_usd'] = db_stats.get('total_earned_usd', 0.0)
                tracker.data['last_cent_cycles'] = db_stats.get('last_cent_cycles', 0)
                tracker.data['avg_cycles_per_cent'] = db_stats.get('avg_cycles_per_cent', 0.0)
                tracker.data['last_cent_seconds'] = db_stats.get('last_cent_seconds', 0.0)
                tracker.data['avg_seconds_per_cent'] = db_stats.get('avg_seconds_per_cent', 0.0)
                
                # Зберігаємо оновлені дані локально
                tracker._save()
                logger.info(f"Successfully restored local tracker stats and config from Supabase for bot: {bot_username}")
        except Exception as e:
            logger.error(f"Error initializing Supabase client or syncing stats/config: {e}")

# Logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)


def check_access(func):
    """Декоратор для перевірки доступу"""
    async def wrapper(message_or_query):
        if isinstance(message_or_query, Message):
            user_id = message_or_query.from_user.id
        else:
            user_id = message_or_query.from_user.id

        if user_id != ALLOWED_USER_ID:
            return
        return await func(message_or_query)
    return wrapper


def log_callback(message: str):
    """Callback для логування"""
    log_manager.add(message)


def get_main_keyboard() -> InlineKeyboardMarkup:
    """Головна клавіатура"""
    buttons = []

    # Стан будь-якої активної задачі
    if status_manager.is_active():
        status = status_manager.get_status()
        task_name = status.get('last_task', 'Task')
        buttons.append([InlineKeyboardButton(text=f"Stop {task_name}", callback_data="stop_task")])
    else:
        buttons.append([InlineKeyboardButton(text="Start AUTO MODE", callback_data="start_auto")])

    # Авторизація
    if auth_client.is_authenticated():
        buttons.append([
            InlineKeyboardButton(text="Re-auth", callback_data="reauth"),
            InlineKeyboardButton(text="Logout", callback_data="logout")
        ])
    else:
        buttons.append([InlineKeyboardButton(text="Login", callback_data="login")])

    # Симуляції
    buttons.append([
        InlineKeyboardButton(text="Sim: Views", callback_data="sim_views"),
        InlineKeyboardButton(text="Sim: Views+Clicks", callback_data="sim_clicks")
    ])

    # Налаштування та інфо
    buttons.append([
        InlineKeyboardButton(text="Settings", callback_data="settings"),
        InlineKeyboardButton(text="Stats", callback_data="stats")
    ])

    buttons.append([
        InlineKeyboardButton(text="Logs", callback_data="logs_0"),
        InlineKeyboardButton(text="Balance", callback_data="balance")
    ])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


async def get_balance_text() -> str:
    """Текст балансу"""
    try:
        balances = api_client.get_earnings()
        if balances:
            today = float(balances.get('today_usd', '0'))
            total = float(balances.get('lifetime_usd', '0'))
            return f"Today: ${today:.4f}\nTotal: ${total:.4f}"
        return "Balance unavailable"
    except:
        return "Balance error"


async def get_stats_text() -> str:
    """Текст статистики"""
    tracker = None
    if simulator:
        tracker = simulator.tracker
    else:
        try:
            from work_tracker import WorkTracker
            tracker = WorkTracker()
        except:
            pass

    if tracker:
        stats = tracker.get_stats()

        try:
            balances = api_client.get_earnings()
            current_balance = float(balances.get('today_usd', '0')) if balances else 0
        except:
            current_balance = 0

        rates = tracker.calculate_earnings_rate(current_balance)

        text = f"Runtime: {stats['runtime_hours']:.2f}h\n"
        text += f"Cycles: {stats['total_cycles']}\n"
        text += f"Clicks: {stats['total_clicks']}\n\n"

        text += f"$/hour: ${rates['per_hour']:.4f}\n"
        text += f"$/12hour: ${rates['per_12hour']:.2f}\n"
        text += f"$/day: ${rates['per_day']:.2f}\n"
        text += f"$/month: ${rates['per_month']:.2f}\n\n"

        if rates['avg_cycles_per_cent'] > 0:
            text += f"Avg cycles/$0.01: {rates['avg_cycles_per_cent']:.1f}\n"
        if rates['last_cent_cycles'] > 0:
            text += f"Last cycles/$0.01: {rates['last_cent_cycles']}\n"
            
        if rates['avg_seconds_per_cent'] > 0:
            text += f"Avg seconds/$0.01: {rates['avg_seconds_per_cent']:.1f}s\n"
        if rates['last_cent_seconds'] > 0:
            text += f"Last seconds/$0.01: {rates['last_cent_seconds']:.1f}s\n"

        return text
    return "No stats available"


@check_access
async def start_command(message: Message):
    """Команда /start"""
    # Завантажуємо налаштування
    settings_manager.load_settings()

    # Отримуємо баланс
    balance_text = await get_balance_text()

    # Формуємо повідомлення
    auth_status = "Authorized" if auth_client.is_authenticated() else "Not authorized"
    mode_status = "Active" if status_manager.is_active() else "Idle"

    text = f"Status: {mode_status}\n"
    text += f"Auth: {auth_status}\n\n"
    text += balance_text

    keyboard = get_main_keyboard()
    await message.answer(text, reply_markup=keyboard)


@check_access
async def status_command(message: Message):
    """Команда /status"""
    status = status_manager.get_status()

    text = "Status:\n\n"

    is_active = status.get('is_active')
    if is_active:
        text += "State: ACTIVE\n"
    else:
        text += "State: IDLE\n"

    if status.get('last_task'):
        text += f"Task: {status['last_task']}\n"

    kyiv_tz = ZoneInfo("Europe/Kyiv")

    if is_active:
        if status.get('last_started'):
            started = datetime.fromisoformat(status['last_started'])
            if started.tzinfo is None:
                started = started.replace(tzinfo=ZoneInfo("UTC")).astimezone(kyiv_tz)
            text += f"Started: {started.strftime('%Y-%m-%d %H:%M:%S')}\n"
            
            now = datetime.now(kyiv_tz)
            duration = now - started
            hours = duration.total_seconds() / 3600
            text += f"Duration: {hours:.2f}h\n"
    else:
        if status.get('last_started'):
            started = datetime.fromisoformat(status['last_started'])
            if started.tzinfo is None:
                started = started.replace(tzinfo=ZoneInfo("UTC")).astimezone(kyiv_tz)
            text += f"Started: {started.strftime('%Y-%m-%d %H:%M:%S')}\n"

        if status.get('last_stopped'):
            stopped = datetime.fromisoformat(status['last_stopped'])
            if stopped.tzinfo is None:
                stopped = stopped.replace(tzinfo=ZoneInfo("UTC")).astimezone(kyiv_tz)
            text += f"Stopped: {stopped.strftime('%Y-%m-%d %H:%M:%S')}\n"

            if status.get('last_started'):
                started = datetime.fromisoformat(status['last_started'])
                if started.tzinfo is None:
                    started = started.replace(tzinfo=ZoneInfo("UTC")).astimezone(kyiv_tz)
                duration = stopped - started
                hours = duration.total_seconds() / 3600
                text += f"Duration: {hours:.2f}h\n"

    text += f"\nCycles: {status.get('cycles_count', 0)}"
    text += f"\nClicks: {status.get('clicks_count', 0)}"

    await message.answer(text)


@check_access
async def balance_command(message: Message):
    """Команда /b - показує баланс"""
    if not auth_client.is_authenticated():
        await message.answer("Login required. Use /start")
        return

    balance_text = await get_balance_text()
    stats_text = await get_stats_text()

    timestamp = datetime.now(ZoneInfo("Europe/Kyiv")).strftime('%Y-%m-%d %H:%M:%S')
    text = f"Balance [{timestamp}]:\n\n{balance_text}\n\n{stats_text}"

    # Кнопка оновлення
    keyboard = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Refresh", callback_data="balance_refresh_cmd")]])

    await message.answer(text, reply_markup=keyboard)


@check_access
async def logs_command(message: Message):
    """Команда /logs - відправляє файл логів у форматі .txt"""
    try:
        from log_manager import LOGS_FILE
        import json
        import os

        if not LOGS_FILE.exists():
            await message.answer("Файл логів порожній або не існує.")
            return

        # Читаємо логи з JSON
        try:
            data = json.loads(LOGS_FILE.read_text(encoding='utf-8'))
            logs = data.get('logs', [])
        except Exception as e:
            await message.answer(f"Помилка читання JSON логів: {e}")
            return

        if not logs:
            await message.answer("Немає записів у логах.")
            return

        # Створюємо тимчасовий txt файл
        txt_path = LOGS_FILE.with_suffix('.txt')
        txt_path.write_text("\n".join(logs), encoding='utf-8')

        # Відправляємо файл користувачу
        document = FSInputFile(str(txt_path), filename="bot_logs.txt")
        await message.answer_document(document, caption=f"Всього логів: {len(logs)}")

        # Видаляємо тимчасовий txt файл
        try:
            if txt_path.exists():
                os.remove(txt_path)
        except:
            pass

    except Exception as e:
        await message.answer(f"Помилка при відправці логів: {e}")


@check_access
async def button_callback(query: CallbackQuery):
    """Обробка натискань кнопок"""
    # Спробуємо answer, якщо не вийде - ігноруємо
    try:
        await query.answer()
    except Exception:
        pass  # Query занадто старий, нічого страшного

    global simulator, current_task

    data = query.data

    # Функція для безпечного редагування або надсилання нового повідомлення
    async def safe_reply(text, reply_markup=None):
        try:
            await query.message.edit_text(text, reply_markup=reply_markup)
        except Exception:
            # Якщо не вдалося відредагувати (query старий), надсилаємо нове
            await query.message.answer(text, reply_markup=reply_markup)

    # AUTO MODE
    if data == "start_auto":
        if status_manager.is_active():
            await safe_reply("Task already running. Stop it first.")
            return

        if not auth_client.is_authenticated():
            await safe_reply("Login required")
            return

        # Створюємо симулятор
        simulator = BotSimulator(api_client, log_callback, supabase_client, bot_username, status_manager)
        status_manager.start_task("AUTO MODE")

        # Запускаємо в фоні
        current_task = asyncio.create_task(simulator.run_auto_mode_async())

        # Показуємо підтвердження
        await safe_reply("AUTO MODE started\n\nStarting first cycle...")

        # Через 2 секунди показуємо меню з балансом
        await asyncio.sleep(2)
        balance_text = await get_balance_text()
        text = f"Status: Active\nAuth: Authorized\n\n{balance_text}"
        keyboard = get_main_keyboard()
        await safe_reply(text, reply_markup=keyboard)

    elif data == "stop_task":
        if not status_manager.is_active():
            await safe_reply("No active task")
            return

        if simulator:
            simulator.stop()

        if current_task and not current_task.done():
            try:
                current_task.cancel()
            except:
                pass

        status_manager.stop_task()

        await safe_reply("Stopping task...")

        # Показуємо головне меню
        await asyncio.sleep(1)
        balance_text = await get_balance_text()
        keyboard = get_main_keyboard()
        await safe_reply(f"Status: Idle\n\n{balance_text}", reply_markup=keyboard)

    # Авторизація
    elif data == "login":
        try:
            url = auth_client.get_auth_url()
            keyboard = InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="Open auth", url=url),
                InlineKeyboardButton(text="Check", callback_data="check_auth")
            ], [InlineKeyboardButton(text="Back", callback_data="back")]])

            await safe_reply("Click 'Open auth' and authorize\nThen click 'Check'", reply_markup=keyboard)
        except Exception as e:
            await safe_reply(f"Error: {e}")

    elif data == "check_auth":
        try:
            if auth_client.poll_for_token():
                await safe_reply("Authorized successfully")
                await asyncio.sleep(1)
                balance_text = await get_balance_text()
                keyboard = get_main_keyboard()
                await safe_reply(f"Auth: Authorized\n\n{balance_text}", reply_markup=keyboard)
            else:
                await safe_reply("Not authorized yet")
        except Exception as e:
            await safe_reply(f"Error: {e}")

    elif data == "reauth":
        auth_client.sign_out()
        await safe_reply("Logged out. Use /start to login again")

    elif data == "logout":
        auth_client.sign_out()
        keyboard = get_main_keyboard()
        await safe_reply("Logged out", reply_markup=keyboard)

    # Налаштування
    elif data == "settings":
        prob_pct = config.AUTO_MODE_CLICK_PROBABILITY * 100
        text = f"Delays:\n"
        text += f"Min: {config.MIN_ROTATION_INTERVAL_MS / 1000:.0f}s\n"
        text += f"Max: {config.MAX_ROTATION_INTERVAL_MS / 1000:.0f}s\n\n"
        text += f"Click probability (AUTO): {prob_pct:.0f}%\n\n"
        text += "Use /set_delays <min> <max> to change delays\n"
        text += "Use /set_click_prob <percent> to change click probability"

        keyboard = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Back", callback_data="back")]])
        await safe_reply(text, reply_markup=keyboard)

    # Статистика
    elif data == "stats":
        text = await get_stats_text()
        keyboard = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Back", callback_data="back")]])
        await safe_reply(text, reply_markup=keyboard)

    # Баланс
    elif data == "balance":
        balance_text = await get_balance_text()
        stats_text = await get_stats_text()

        timestamp = datetime.now(ZoneInfo("Europe/Kyiv")).strftime('%Y-%m-%d %H:%M:%S')
        text = f"Balance [{timestamp}]:\n\n{balance_text}\n\n{stats_text}"

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Refresh", callback_data="balance_refresh_menu")],
            [InlineKeyboardButton(text="Back", callback_data="back")]
        ])
        await safe_reply(text, reply_markup=keyboard)

    # Refresh балансу (з меню - показуємо кнопку Назад)
    elif data == "balance_refresh_menu":
        balance_text = await get_balance_text()
        stats_text = await get_stats_text()

        timestamp = datetime.now(ZoneInfo("Europe/Kyiv")).strftime('%Y-%m-%d %H:%M:%S')
        text = f"Balance [{timestamp}]:\n\n{balance_text}\n\n{stats_text}"

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Refresh", callback_data="balance_refresh_menu")],
            [InlineKeyboardButton(text="Back", callback_data="back")]
        ])
        await safe_reply(text, reply_markup=keyboard)

    # Refresh балансу (з команди /b - без кнопки Назад)
    elif data == "balance_refresh_cmd":
        balance_text = await get_balance_text()
        stats_text = await get_stats_text()

        timestamp = datetime.now(ZoneInfo("Europe/Kyiv")).strftime('%Y-%m-%d %H:%M:%S')
        text = f"Balance [{timestamp}]:\n\n{balance_text}\n\n{stats_text}"

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Refresh", callback_data="balance_refresh_cmd")]
        ])
        await safe_reply(text, reply_markup=keyboard)

    # Логи
    elif data.startswith("logs_refresh_"):
        # Refresh логів
        page = int(data.split("_")[2])
        logs, total_pages = log_manager.get_page(page, per_page=15)

        if not logs:
            text = "No logs available"
        else:
            text = "\n".join(logs[-15:])

        buttons = []
        nav_buttons = []

        if page > 0:
            nav_buttons.append(InlineKeyboardButton(text="◀", callback_data=f"logs_{page - 1}"))

        nav_buttons.append(InlineKeyboardButton(text="Refresh", callback_data=f"logs_refresh_{page}"))

        if page < total_pages - 1:
            nav_buttons.append(InlineKeyboardButton(text="▶", callback_data=f"logs_{page + 1}"))

        buttons.append(nav_buttons)
        buttons.append([InlineKeyboardButton(text="Back", callback_data="back")])

        keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
        timestamp = datetime.now(ZoneInfo("Europe/Kyiv")).strftime('%H:%M:%S')

        await safe_reply(f"Logs (page {page + 1}/{total_pages}) [{timestamp}]:\n\n{text}", reply_markup=keyboard)

    elif data.startswith("logs_"):
        page = int(data.split("_")[1])
        logs, total_pages = log_manager.get_page(page, per_page=15)

        if not logs:
            text = "No logs available"
        else:
            text = "\n".join(logs[-15:])

        # Кнопки пагінації
        buttons = []
        nav_buttons = []

        if page > 0:
            nav_buttons.append(InlineKeyboardButton(text="◀", callback_data=f"logs_{page - 1}"))

        nav_buttons.append(InlineKeyboardButton(text="Refresh", callback_data=f"logs_refresh_{page}"))

        if page < total_pages - 1:
            nav_buttons.append(InlineKeyboardButton(text="▶", callback_data=f"logs_{page + 1}"))

        buttons.append(nav_buttons)
        buttons.append([InlineKeyboardButton(text="Back", callback_data="back")])

        keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
        timestamp = datetime.now(ZoneInfo("Europe/Kyiv")).strftime('%H:%M:%S')

        await safe_reply(f"Logs (page {page + 1}/{total_pages}) [{timestamp}]:\n\n{text}", reply_markup=keyboard)

    # Симуляції (заглушки - потребують діалогу)
    elif data == "sim_views":
        text = "Views simulation\n\nEnter: /sim_views <count>\nExample: /sim_views 10"
        keyboard = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Back", callback_data="back")]])
        await safe_reply(text, reply_markup=keyboard)

    elif data == "sim_clicks":
        text = "Views+Clicks simulation\n\nEnter: /sim_clicks <count> <probability>\nExample: /sim_clicks 10 90\n(90 = 90% clicks)"
        keyboard = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Back", callback_data="back")]])
        await safe_reply(text, reply_markup=keyboard)

    # Назад
    elif data == "back":
        balance_text = await get_balance_text()
        auth_status = "Authorized" if auth_client.is_authenticated() else "Not authorized"
        mode_status = "Active" if status_manager.is_active() else "Idle"

        text = f"Status: {mode_status}\n"
        text += f"Auth: {auth_status}\n\n"
        text += balance_text

        keyboard = get_main_keyboard()
        await safe_reply(text, reply_markup=keyboard)


@check_access
async def set_delays_command(message: Message):
    """Команда /set_delays <min> <max>"""
    try:
        parts = message.text.split()
        if len(parts) != 3:
            await message.answer("Usage: /set_delays <min_sec> <max_sec>\nExample: /set_delays 30 40")
            return

        min_sec = float(parts[1])
        max_sec = float(parts[2])

        if min_sec < 10 or max_sec > 600 or min_sec >= max_sec:
            await message.answer("Invalid values. Min >= 10, Max <= 600, Min < Max")
            return

        config.MIN_ROTATION_INTERVAL_MS = int(min_sec * 1000)
        config.MAX_ROTATION_INTERVAL_MS = int(max_sec * 1000)

        settings_manager.save_settings()

        # Зберігаємо в Supabase
        if supabase_client:
            try:
                supabase_client.update_stats(bot_username, {
                    'min_rotation_interval_ms': config.MIN_ROTATION_INTERVAL_MS,
                    'max_rotation_interval_ms': config.MAX_ROTATION_INTERVAL_MS
                })
            except Exception as e:
                logger.error(f"Error syncing delays to Supabase: {e}")

        await message.answer(f"Delays updated:\nMin: {min_sec}s\nMax: {max_sec}s")

    except ValueError:
        await message.answer("Invalid numbers")


@check_access
async def set_click_prob_command(message: Message):
    """Команда /set_click_prob <percent>"""
    try:
        parts = message.text.split()
        if len(parts) != 2:
            await message.answer("Usage: /set_click_prob <percent>\nExample: /set_click_prob 80 (for 80%)")
            return

        prob_val = float(parts[1])

        if prob_val < 0 or prob_val > 100:
            await message.answer("Click probability must be between 0 and 100")
            return

        config.AUTO_MODE_CLICK_PROBABILITY = prob_val / 100.0
        settings_manager.save_settings()

        # Зберігаємо в Supabase
        if supabase_client:
            try:
                supabase_client.update_stats(bot_username, {
                    'auto_mode_click_probability': config.AUTO_MODE_CLICK_PROBABILITY
                })
            except Exception as e:
                logger.error(f"Error syncing click prob to Supabase: {e}")

        await message.answer(f"Click probability updated to {prob_val:.0f}%")

    except ValueError:
        await message.answer("Invalid number")
    except Exception as e:
        await message.answer(f"Error: {e}")


@check_access
async def sim_views_command(message: Message):
    """Команда /sim_views <count>"""
    global simulator, current_task

    if status_manager.is_active():
        await message.answer("Task already running. Stop it first with /start -> Stop button")
        return

    if not auth_client.is_authenticated():
        await message.answer("Login required. Use /start")
        return

    try:
        parts = message.text.split()
        if len(parts) != 2:
            await message.answer("Usage: /sim_views <count>\nExample: /sim_views 10")
            return

        count = int(parts[1])
        if count <= 0 or count > 100:
            await message.answer("Count must be between 1 and 100")
            return

        # Створюємо симулятор
        simulator = BotSimulator(api_client, log_callback, supabase_client, bot_username, status_manager)
        status_manager.start_task(f"Simulation: {count} views")

        await message.answer(f"Starting {count} view cycles...")

        # Запускаємо симуляцію в фоні
        async def run_sim():
            try:
                balances = api_client.get_earnings()
                if balances:
                    initial_balance = float(balances.get('today_usd', '0'))
                    simulator.tracker.start_session(initial_balance)
            except:
                pass

            for i in range(count):
                if simulator.should_stop:
                    break

                if not simulator.fetch_ad():
                    await message.answer(f"Cycle {i+1}/{count}: No ads")
                    await asyncio.sleep(10)
                    continue

                success = simulator.simulate_impression()
                if success:
                    simulator.tracker.update_stats(cycles=1)
                    status_manager.update_counters(cycles=1)

                # Rotation delay
                if i < count - 1:
                    delay_ms = random.randint(config.MIN_ROTATION_INTERVAL_MS, config.MAX_ROTATION_INTERVAL_MS)
                    await asyncio.sleep(delay_ms / 1000.0)

            # Завершення
            try:
                balances = api_client.get_earnings()
                if balances:
                    final_balance = float(balances.get('today_usd', '0'))
                    simulator.tracker.end_session(final_balance)
            except:
                pass

            status_manager.stop_task()

            # Показуємо результат
            balance_text = await get_balance_text()
            stats_text = await get_stats_text()
            await message.answer(f"Simulation completed\n\n{balance_text}\n\n{stats_text}")

        current_task = asyncio.create_task(run_sim())

    except ValueError:
        await message.answer("Invalid count number")
    except Exception as e:
        await message.answer(f"Error: {e}")
        status_manager.stop_task()


@check_access
async def sim_clicks_command(message: Message):
    """Команда /sim_clicks <count> <probability>"""
    global simulator, current_task

    if status_manager.is_active():
        await message.answer("Task already running. Stop it first with /start -> Stop button")
        return

    if not auth_client.is_authenticated():
        await message.answer("Login required. Use /start")
        return

    try:
        parts = message.text.split()
        if len(parts) != 3:
            await message.answer("Usage: /sim_clicks <count> <probability>\nExample: /sim_clicks 10 90")
            return

        count = int(parts[1])
        probability = float(parts[2]) / 100.0

        if count <= 0 or count > 100:
            await message.answer("Count must be between 1 and 100")
            return

        if probability < 0 or probability > 1:
            await message.answer("Probability must be between 0 and 100")
            return

        # Створюємо симулятор
        simulator = BotSimulator(api_client, log_callback, supabase_client, bot_username, status_manager)
        status_manager.start_task(f"Simulation: {count} views+clicks")

        await message.answer(f"Starting {count} cycles with {probability*100:.0f}% clicks...")

        # Запускаємо симуляцію в фоні
        async def run_sim():
            try:
                balances = api_client.get_earnings()
                if balances:
                    initial_balance = float(balances.get('today_usd', '0'))
                    simulator.tracker.start_session(initial_balance)
            except:
                pass

            for i in range(count):
                if simulator.should_stop:
                    break

                if not simulator.fetch_ad():
                    await message.answer(f"Cycle {i+1}/{count}: No ads")
                    await asyncio.sleep(10)
                    continue

                success = simulator.simulate_impression()
                if success:
                    simulator.tracker.update_stats(cycles=1)
                    status_manager.update_counters(cycles=1)

                    # Клік з ймовірністю
                    if random.random() < probability:
                        await asyncio.sleep(random.uniform(0.5, 2.0))
                        clicked = simulator.simulate_click(open_url=True)
                        if clicked:
                            simulator.tracker.update_stats(clicks=1)
                            status_manager.update_counters(clicks=1)

                # Rotation delay
                if i < count - 1:
                    delay_ms = random.randint(config.MIN_ROTATION_INTERVAL_MS, config.MAX_ROTATION_INTERVAL_MS)
                    await asyncio.sleep(delay_ms / 1000.0)

            # Завершення
            try:
                balances = api_client.get_earnings()
                if balances:
                    final_balance = float(balances.get('today_usd', '0'))
                    simulator.tracker.end_session(final_balance)
            except:
                pass

            status_manager.stop_task()

            # Показуємо результат
            balance_text = await get_balance_text()
            stats_text = await get_stats_text()
            await message.answer(f"Simulation completed\n\n{balance_text}\n\n{stats_text}")

        current_task = asyncio.create_task(run_sim())

    except ValueError:
        await message.answer("Invalid numbers")
    except Exception as e:
        await message.answer(f"Error: {e}")
        status_manager.stop_task()


def main():
    """Головна функція"""
    if not TELEGRAM_BOT_TOKEN:
        print("ERROR: TELEGRAM_BOT_TOKEN not set in .env")
        return

    # Створюємо додаток
    application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    # Реєструємо обробники
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("status", status_command))
    application.add_handler(CommandHandler("set_delays", set_delays_command))
    application.add_handler(CallbackQueryHandler(button_callback))

    # Запускаємо бота
    print("Bot started")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
