import asyncio
import logging
import os
from datetime import datetime, timedelta

import aiohttp
from aiogram import Bot, Dispatcher, types
from aiogram.contrib.middlewares.logging import LoggingMiddleware
from aiogram.utils import executor
from dotenv import load_dotenv

# Загрузка переменных окружения
load_dotenv()

# ==================== КОНФИГУРАЦИЯ ====================
BOT_TOKEN = os.getenv("BOT_TOKEN")

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN не найден в .env файле!")

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

# Инициализация бота
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(bot)
dp.middleware.setup(LoggingMiddleware())

# Строка-подпись
SIGNATURE = "\n\nДля обмена писать: @crypto_boss2012"

# Список ID чатов для рассылки (вручную добавьте ID нужных чатов)
# Для получения ID чата напишите боту любое сообщение, бот покажет ID в логах
subscribers = [
    # Добавьте сюда ID чатов, например:
    # 123456789,
    # -1001234567890,  # для группы
]

# ==================== ФУНКЦИИ ПОЛУЧЕНИЯ ДАННЫХ ====================

async def get_crypto_prices():
    """Получает цены BTC, TON, ETH в USDT с Binance"""
    url = "https://api.binance.com/api/v3/ticker/price"
    symbols = ["BTCUSDT", "ETHUSDT", "TONUSDT"]
    
    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(url, timeout=10) as response:
                if response.status != 200:
                    logging.error(f"Binance API error: {response.status}")
                    return None
                
                data = await response.json()
                prices = {}
                for item in data:
                    if item["symbol"] in symbols:
                        symbol = item["symbol"].replace("USDT", "")
                        prices[symbol] = float(item["price"])
                
                # Проверяем, что все валюты получены
                expected = set(["BTC", "ETH", "TON"])
                if set(prices.keys()) != expected:
                    logging.warning(f"Не все валюты получены: {prices.keys()}")
                
                return prices
        except asyncio.TimeoutError:
            logging.error("Таймаут при запросе к Binance")
            return None
        except Exception as e:
            logging.error(f"Ошибка получения криптовалют: {e}")
            return None


async def get_fiat_rates():
    """Получает курсы USD, EUR и 100 RUB -> BYN"""
    async with aiohttp.ClientSession() as session:
        try:
            # Получаем курсы USD/RUB и EUR/RUB
            url1 = "https://api.exchangerate.host/latest?base=RUB&symbols=USD,EUR"
            async with session.get(url1, timeout=10) as response:
                if response.status != 200:
                    logging.error(f"Exchangerate API error: {response.status}")
                    return None
                data = await response.json()
                
                if not data.get("success", True):
                    logging.error(f"Exchangerate API error: {data}")
                    return None
                
                usd_rub = data["rates"]["USD"]
                eur_rub = data["rates"]["EUR"]
            
            # Получаем курс RUB/BYN
            url2 = "https://api.exchangerate.host/latest?base=RUB&symbols=BYN"
            async with session.get(url2, timeout=10) as response:
                if response.status != 200:
                    logging.error(f"Exchangerate API error: {response.status}")
                    return None
                data = await response.json()
                
                if not data.get("success", True):
                    logging.error(f"Exchangerate API error: {data}")
                    return None
                
                rub_byn = data["rates"]["BYN"]
            
            # 100 RUB в BYN
            hundred_rub_to_byn = 100 * rub_byn
            
            return {
                "USD": round(1 / usd_rub, 4),  # 1 USD в RUB
                "EUR": round(1 / eur_rub, 4),  # 1 EUR в RUB
                "100RUB_to_BYN": round(hundred_rub_to_byn, 4)
            }
        except asyncio.TimeoutError:
            logging.error("Таймаут при запросе к Exchangerate API")
            return None
        except Exception as e:
            logging.error(f"Ошибка получения курсов валют: {e}")
            return None

# ==================== ФОРМИРОВАНИЕ СООБЩЕНИЙ ====================

def format_crypto_message(prices):
    """Форматирует сообщение с криптовалютами"""
    if not prices:
        return "❌ Не удалось получить цены криптовалют. Попробуйте позже." + SIGNATURE
    
    text = "📊 <b>Курсы криптовалют (в USDT):</b>\n"
    text += "━━━━━━━━━━━━━━━━━━━━━\n"
    for symbol, price in prices.items():
        text += f"🪙 {symbol}: <code>{price:.2f}</code> USDT\n"
    text += "━━━━━━━━━━━━━━━━━━━━━"
    text += f"\n🕐 Обновлено: {datetime.now().strftime('%d.%m.%Y %H:%M')}"
    return text + SIGNATURE


def format_full_message(crypto_prices, fiat_rates):
    """Форматирует полное сообщение с криптовалютами и валютами"""
    text = "📊 <b>Ежедневный обзор курсов:</b>\n"
    text += "═══════════════════════\n\n"
    
    # Криптовалюты
    if crypto_prices:
        text += "🪙 <b>Криптовалюты (в USDT):</b>\n"
        for symbol, price in crypto_prices.items():
            text += f"  • {symbol}: <code>{price:.2f}</code> USDT\n"
    else:
        text += "❌ Криптовалюты: данные недоступны\n"
    
    text += "\n"
    
    # Валюты
    if fiat_rates:
        text += "💵 <b>Курсы валют:</b>\n"
        text += f"  • USD: <code>{fiat_rates['USD']:.2f}</code> RUB\n"
        text += f"  • EUR: <code>{fiat_rates['EUR']:.2f}</code> RUB\n"
        text += f"  • 100 RUB = <code>{fiat_rates['100RUB_to_BYN']:.2f}</code> BYN\n"
    else:
        text += "❌ Валюты: данные недоступны\n"
    
    text += "\n═══════════════════════"
    text += f"\n🕐 Обновлено: {datetime.now().strftime('%d.%m.%Y %H:%M')}"
    return text + SIGNATURE

# ==================== ОТПРАВКА ПОДПИСЧИКАМ ====================

async def send_to_subscribers(text):
    """Отправляет сообщение всем подписанным чатам"""
    if not subscribers:
        logging.info("Нет подписчиков для рассылки")
        return
    
    sent_count = 0
    failed_chats = []
    
    for chat_id in subscribers:
        try:
            await bot.send_message(chat_id, text, parse_mode="HTML")
            sent_count += 1
            await asyncio.sleep(0.05)  # Небольшая задержка чтобы не флудить
        except Exception as e:
            logging.error(f"Не удалось отправить сообщение в чат {chat_id}: {e}")
            failed_chats.append(chat_id)
    
    # Удаляем чаты, в которые не удалось отправить
    for chat_id in failed_chats:
        if chat_id in subscribers:
            subscribers.remove(chat_id)
    
    logging.info(f"Рассылка выполнена: отправлено {sent_count} сообщений")

# ==================== ПЕРИОДИЧЕСКИЕ ЗАДАЧИ ====================

async def hourly_crypto_task():
    """Задача, выполняемая каждый час - только криптовалюты"""
    await asyncio.sleep(10)  # Небольшая задержка при старте
    
    while True:
        now = datetime.now()
        # Ждём до следующего полного часа
        next_hour = (now + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
        wait_seconds = (next_hour - now).total_seconds()
        
        logging.info(f"⏰ Следующий часовой отчёт в {next_hour.strftime('%H:%M')}")
        await asyncio.sleep(wait_seconds)
        
        logging.info("🔄 Отправка часового отчёта по криптовалютам")
        prices = await get_crypto_prices()
        text = format_crypto_message(prices)
        await send_to_subscribers(text)


async def twelve_hour_full_task():
    """Задача, выполняемая каждые 12 часов - криптовалюты + валюты"""
    await asyncio.sleep(5)  # Небольшая задержка при старте
    
    while True:
        now = datetime.now()
        # Вычисляем время до следующего 00:00 или 12:00
        if now.hour < 12:
            next_time = now.replace(hour=12, minute=0, second=0, microsecond=0)
        else:
            next_time = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        
        wait_seconds = (next_time - now).total_seconds()
        
        logging.info(f"⏰ Следующий полный отчёт в {next_time.strftime('%H:%M')}")
        await asyncio.sleep(wait_seconds)
        
        logging.info("🔄 Отправка полного отчёта (криптовалюты + валюты)")
        # Получаем данные параллельно
        crypto_task = get_crypto_prices()
        fiat_task = get_fiat_rates()
        
        crypto_prices, fiat_rates = await asyncio.gather(crypto_task, fiat_task)
        
        text = format_full_message(crypto_prices, fiat_rates)
        await send_to_subscribers(text)

# ==================== КОМАНДЫ БОТА ====================

@dp.message_handler(commands=['start'])
async def cmd_start(message: types.Message):
    # Добавляем пользователя в подписчики автоматически
    chat_id = message.chat.id
    if chat_id not in subscribers:
        subscribers.append(chat_id)
        logging.info(f"Новый подписчик: {chat_id}")
    
    await message.answer(
        "👋 <b>Привет! Я бот для отслеживания курсов!</b>\n\n"
        "📌 <b>Доступные команды:</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━\n"
        "/start - Показать это сообщение\n"
        "/crypto - Получить курсы BTC, TON, ETH в USDT\n"
        "/fiat - Получить курсы USD, EUR и 100 RUB в BYN\n"
        "/full - Получить полный отчёт (криптовалюты + валюты)\n"
        "━━━━━━━━━━━━━━━━━━━━━\n\n"
        "⏰ <b>Расписание уведомлений:</b>\n"
        "• Каждый час — криптовалюты 📊\n"
        "• В 00:00 и 12:00 — криптовалюты + валюты 💵📊\n\n"
        "✅ Вы автоматически подписаны на все уведомления!",
        parse_mode="HTML"
    )


@dp.message_handler(commands=['crypto'])
async def cmd_crypto(message: types.Message):
    # Отправляем уведомление о загрузке
    loading_msg = await message.answer("⏳ Загрузка курсов криптовалют...")
    
    prices = await get_crypto_prices()
    text = format_crypto_message(prices)
    
    await loading_msg.delete()
    await message.answer(text, parse_mode="HTML")


@dp.message_handler(commands=['fiat'])
async def cmd_fiat(message: types.Message):
    # Отправляем уведомление о загрузке
    loading_msg = await message.answer("⏳ Загрузка курсов валют...")
    
    rates = await get_fiat_rates()
    if rates:
        text = "💵 <b>Курсы валют:</b>\n"
        text += "━━━━━━━━━━━━━━━━━━━━━\n"
        text += f"🇺🇸 USD: <code>{rates['USD']:.2f}</code> RUB\n"
        text += f"🇪🇺 EUR: <code>{rates['EUR']:.2f}</code> RUB\n"
        text += f"🇧🇾 100 RUB = <code>{rates['100RUB_to_BYN']:.2f}</code> BYN\n"
        text += "━━━━━━━━━━━━━━━━━━━━━"
        text += f"\n🕐 Обновлено: {datetime.now().strftime('%d.%m.%Y %H:%M')}"
        text += SIGNATURE
    else:
        text = "❌ Не удалось получить курсы валют. Попробуйте позже." + SIGNATURE
    
    await loading_msg.delete()
    await message.answer(text, parse_mode="HTML")


@dp.message_handler(commands=['full'])
async def cmd_full(message: types.Message):
    # Отправляем уведомление о загрузке
    loading_msg = await message.answer("⏳ Загрузка полного отчёта...")
    
    # Получаем данные параллельно
    crypto_task = get_crypto_prices()
    fiat_task = get_fiat_rates()
    
    crypto_prices, fiat_rates = await asyncio.gather(crypto_task, fiat_task)
    
    text = format_full_message(crypto_prices, fiat_rates)
    
    await loading_msg.delete()
    await message.answer(text, parse_mode="HTML")


@dp.message_handler()
async def handle_unknown(message: types.Message):
    """Обработка неизвестных команд"""
    # Добавляем пользователя в подписчики, если его нет
    chat_id = message.chat.id
    if chat_id not in subscribers:
        subscribers.append(chat_id)
        logging.info(f"Новый подписчик (из неизвестной команды): {chat_id}")
    
    await message.answer(
        "❓ Неизвестная команда.\n"
        "Используйте /start для списка доступных команд.",
        parse_mode="HTML"
    )

# ==================== ЗАПУСК БОТА ====================

async def on_startup(dp):
    """Действия при запуске бота"""
    logging.info("=" * 60)
    logging.info("🤖 ЗАПУСК КРИПТО-БОТА")
    logging.info("=" * 60)
    logging.info(f"👥 Количество подписчиков: {len(subscribers)}")
    if subscribers:
        logging.info(f"📋 ID чатов: {subscribers}")
    logging.info("=" * 60)
    
    # Запускаем фоновые задачи
    asyncio.create_task(hourly_crypto_task())
    asyncio.create_task(twelve_hour_full_task())
    
    logging.info("✅ Бот успешно запущен и готов к работе!")
    logging.info("📊 Часовые отчёты по криптовалютам активированы")
    logging.info("📊💵 12-часовые отчёты (криптовалюты + валюты) активированы")
    logging.info("=" * 60)


async def on_shutdown(dp):
    """Действия при остановке бота"""
    logging.info("🛑 Бот останавливается...")
    await bot.close()
    logging.info("✅ Бот остановлен")


if __name__ == '__main__':
    executor.start_polling(
        dp,
        skip_updates=True,
        on_startup=on_startup,
        on_shutdown=on_shutdown
    )
