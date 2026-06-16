"""
Конфігурація для тестового додатку Kickbacks Backend Simulator
"""
import os
from pathlib import Path

# Backend URL
BACKEND_BASE = os.getenv("KICKBACKS_BACKEND_BASE", "https://kickbacks-backend-gmdaqm2c7q-uw.a.run.app")

# Client info
EXTENSION_VERSION = "0.3.177"
CLAUDE_CODE_VERSION = "test-simulator-1.0.0"

# Timing configurations (в мілісекундах)
VIEW_THRESHOLD_MS = 15000  # 15 секунд до view_threshold_met
VIEW_TICK_INTERVAL_MS = 5000  # 5 секунд між view_tick
DEBUG_CLICK_THRESHOLD_MS = 500  # мінімальний час перед кліком

# Rotation interval - пауза між новими рекламами
# За замовчуванням: 1:15 - 1:30
MIN_ROTATION_INTERVAL_MS = 75000   # 1:15
MAX_ROTATION_INTERVAL_MS = 90000   # 1:30
# Випадкова пауза між мін та макс значенням

# Session info
SESSION_NONCE_LENGTH = 16

# Auto mode settings
AUTO_MODE_CLICK_PROBABILITY = 1.0  # 100% ймовірність кліку за замовчуванням
AUTO_MODE_RUNS_FOREVER = True  # Працює безкінечно

# Storage
APP_DIR = Path(__file__).parent
STORAGE_DIR = APP_DIR / "storage"
STORAGE_DIR.mkdir(exist_ok=True)

TOKEN_FILE = STORAGE_DIR / "token.json"
CLIENT_ID_FILE = STORAGE_DIR / "client_id.txt"
SETTINGS_FILE = STORAGE_DIR / "settings.json"

# User Agent
USER_AGENT = f"KicbacksSimulator/{EXTENSION_VERSION}"

# Timeouts
REQUEST_TIMEOUT = 30  # секунди
POLL_TIMEOUT = 300  # 5 хвилин для polling авторизації
POLL_INTERVAL = 2  # інтервал перевірки авторизації

# Симуляція
DEFAULT_SIMULATION_COUNT = 10  # кількість циклів за замовчуванням
DELAY_BETWEEN_SESSIONS_MS = 2000  # пауза між сесіями для уникнення бану
