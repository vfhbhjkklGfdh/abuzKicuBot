"""
Main entry point - запускає бота та HTTP сервер разом
"""
import os
import asyncio
import logging
from dotenv import load_dotenv

from aiogram import Bot, Dispatcher
from aiogram.filters import Command

from http_server import start_http_server
import bot

load_dotenv()

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)


async def main():
    """Головна функція - запускає HTTP сервер та бота"""

    # Запускаємо HTTP сервер
    await start_http_server()

    # Скидаємо стан при старті (якщо були активні задачі - вони вже не працюють)
    bot.status_manager.stop_task()

    # Створюємо Telegram бота
    TELEGRAM_BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
    if not TELEGRAM_BOT_TOKEN:
        print("ERROR: TELEGRAM_BOT_TOKEN not set")
        return

    telegram_bot = Bot(token=TELEGRAM_BOT_TOKEN)
    await bot.init_supabase_and_username(telegram_bot)
    dp = Dispatcher()

    # Реєструємо обробники
    dp.message.register(bot.start_command, Command("start"))
    dp.message.register(bot.status_command, Command("status"))
    dp.message.register(bot.balance_command, Command("b"))
    dp.message.register(bot.logs_command, Command("logs"))
    dp.message.register(bot.set_delays_command, Command("set_delays"))
    dp.message.register(bot.set_click_prob_command, Command("set_click_prob"))
    dp.message.register(bot.sim_views_command, Command("sim_views"))
    dp.message.register(bot.sim_clicks_command, Command("sim_clicks"))
    dp.callback_query.register(bot.button_callback)

    # Запускаємо бота
    print("Bot started")
    await dp.start_polling(telegram_bot)


if __name__ == "__main__":
    asyncio.run(main())
