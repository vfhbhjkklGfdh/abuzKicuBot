"""
HTTP Keep-alive сервер для Render
Простий HTTP сервер щоб Render не засинав
"""
import os
import asyncio
from aiohttp import web
from dotenv import load_dotenv

load_dotenv()

PORT = int(os.getenv('PORT', 10000))


async def health_check(request):
    """Health check endpoint"""
    return web.Response(text="OK", status=200)


async def root(request):
    """Root endpoint"""
    return web.Response(text="Kickbacks Bot Running", status=200)


async def start_http_server():
    """Запуск HTTP сервера"""
    app = web.Application()
    app.router.add_get('/', root)
    app.router.add_get('/health', health_check)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, '0.0.0.0', PORT)
    await site.start()

    print(f"HTTP server started on port {PORT}")


if __name__ == "__main__":
    loop = asyncio.get_event_loop()
    loop.run_until_complete(start_http_server())
    loop.run_forever()
