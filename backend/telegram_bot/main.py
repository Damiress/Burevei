import asyncio
import os
import sys
from pathlib import Path
import json
from typing import Any, Dict, Optional, Tuple

# Добавляем backend в PYTHONPATH
backend_path = Path(__file__).parent.parent
sys.path.insert(0, str(backend_path))

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)
from loguru import logger
import httpx

from app.core.config import settings

# ==================== КОНСТАНТЫ ====================

API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000/api/v1")

(
    WAITING_USERNAME,
    WAITING_PASSWORD,
    WAITING_PROFILE_DATA,
    WAITING_CITY,
    WAITING_SPECIAL_MARK,
) = range(5)

# ==================== HELPERS ====================

def _pretty_error(data: Any) -> str:
    """
    Превращает любые ошибки (str/dict/list) в читабельный текст.
    """
    if data is None:
        return "Unknown error"

    # FastAPI часто возвращает {"detail": ...}
    if isinstance(data, dict):
        if "detail" in data:
            return _pretty_error(data["detail"])
        # твой Octo ошибки/валидации могут быть вложенными
        try:
            return json.dumps(data, ensure_ascii=False, indent=2)
        except Exception:
            return str(data)

    if isinstance(data, list):
        try:
            return json.dumps(data, ensure_ascii=False, indent=2)
        except Exception:
            return str(data)

    return str(data)

async def api_request(
    method: str,
    endpoint: str,
    token: Optional[str] = None,
    json_data: Optional[dict] = None,
) -> Tuple[bool, Any]:
    """
    HTTP запрос к нашему API.
    Возвращает (success, data_or_error)
    """
    headers: Dict[str, str] = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    url = f"{API_BASE_URL}{endpoint}"

    logger.info("API Request: {} {}", method, url)
    if json_data is not None:
        logger.debug("Request JSON: {}", json.dumps(json_data, ensure_ascii=False))

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            if method == "GET":
                response = await client.get(url, headers=headers)
            elif method == "POST":
                response = await client.post(url, json=json_data, headers=headers)
            elif method == "PATCH":
                response = await client.patch(url, json=json_data, headers=headers)
            elif method == "DELETE":
                response = await client.delete(url, headers=headers)
            else:
                return False, {"detail": f"Unsupported HTTP method: {method}"}

            logger.info("API Response: {}", response.status_code)

            response.raise_for_status()

            # Иногда ответы пустые
            if not response.text:
                return True, None

            # JSON / не JSON
            try:
                return True, response.json()
            except Exception:
                return True, response.text

        except httpx.HTTPStatusError as e:
            # пробуем разобрать JSON ошибки
            try:
                err = e.response.json()
            except Exception:
                err = {"detail": e.response.text}

            logger.error("API HTTP error: {} - {}", e.response.status_code, _pretty_error(err))
            return False, err

        except Exception as e:
            logger.exception("Request error: {}", e)
            return False, {"detail": str(e)}

# ==================== КОМАНДЫ ====================

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    keyboard = [
        [InlineKeyboardButton("🔐 Войти", callback_data="login")],
        [InlineKeyboardButton("ℹ️ Помощь", callback_data="help")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    await update.message.reply_html(
        f"👋 Привет, <b>{user.first_name}</b>!\n\n"
        f"Я бот системы управления браузерными профилями.\n\n"
        f"Выбери действие:",
        reply_markup=reply_markup,
    )

async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "📖 <b>Доступные команды:</b>\n\n"
        "/start - Главное меню\n"
        "/help - Эта справка\n\n"
        "После входа появятся кнопки:\n"
        "• Создать профиль\n"
        "• Мои профили\n"
        "• Настройки\n"
    )
    await update.message.reply_html(text)

# ==================== АВТОРИЗАЦИЯ ====================

async def start_login(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    await query.message.reply_text(
        "🔐 <b>Вход в систему</b>\n\nВведите ваш username:",
        parse_mode="HTML",
    )
    return WAITING_USERNAME

async def receive_username(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username = update.message.text.strip()
    context.user_data["login_username"] = username
    await update.message.reply_text("Введите пароль:")
    return WAITING_PASSWORD

async def receive_password(update: Update, context: ContextTypes.DEFAULT_TYPE):
    password = update.message.text.strip()
    username = context.user_data.get("login_username")

    success, data = await api_request(
        "POST",
        "/auth/login",
        json_data={"username": username, "password": password},
    )

    if not success:
        await update.message.reply_text(f"❌ Ошибка входа:\n{_pretty_error(data)}")
        return ConversationHandler.END

    access_token = (data or {}).get("access_token")
    if not access_token:
        await update.message.reply_text("❌ Не получил access_token от API")
        return ConversationHandler.END

    context.user_data["access_token"] = access_token
    context.user_data["username"] = username

    success, user_data = await api_request("GET", "/auth/me", token=access_token)
    if not success:
        await update.message.reply_text(f"❌ Не удалось получить данные пользователя:\n{_pretty_error(user_data)}")
        return ConversationHandler.END

    role = (user_data or {}).get("role", "user")
    context.user_data["role"] = role

    keyboard = [
        [InlineKeyboardButton("🌐 Создать профиль", callback_data="create_profile")],
        [InlineKeyboardButton("📋 Мои профили", callback_data="my_profiles")],
        [InlineKeyboardButton("⚙️ Настройки", callback_data="settings")],
    ]
    if role in ("owner", "super_admin", "admin", "head"):
        keyboard.append([InlineKeyboardButton("👥 Управление", callback_data="management")])

    reply_markup = InlineKeyboardMarkup(keyboard)

    await update.message.reply_html(
        f"✅ <b>Добро пожаловать, {username}!</b>\n\n"
        f"Роль: <code>{role}</code>\n\n"
        f"Выберите действие:",
        reply_markup=reply_markup,
    )
    return ConversationHandler.END

# ==================== СОЗДАНИЕ ПРОФИЛЯ ====================

async def start_create_profile(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    token = context.user_data.get("access_token")
    if not token:
        await query.message.reply_text("❌ Сначала войдите в систему: /start → Войти")
        return ConversationHandler.END

    success, data = await api_request("GET", "/settings/naming/my-mode", token=token)
    if not success:
        await query.message.reply_text(f"❌ Ошибка получения настроек:\n{_pretty_error(data)}")
        return ConversationHandler.END

    naming_mode = (data or {}).get("naming_mode")
    enforced = (data or {}).get("enforced")

    context.user_data["naming_mode"] = naming_mode
    context.user_data["enforced"] = enforced

    mode_text = {
        "pc_hostname": "По сетевому имени ПК",
        "db_with_pc": "БД + сетевое имя",
        "db_only": "Только БД (Имя_Город_№_Пометка)",
    }.get(naming_mode, naming_mode)

    if enforced:
        await query.message.reply_html(
            f"🌐 <b>Создание профиля</b>\n\n"
            f"Режим нейминга: <code>{mode_text}</code> (установлен администратором)\n\n"
            f"Введите имя для профиля (например: Vasiliy865):"
        )
    else:
        await query.message.reply_html(
            f"🌐 <b>Создание профиля</b>\n\n"
            f"Текущий режим: <code>{mode_text}</code>\n\n"
            f"Введите имя для профиля:"
        )

    return WAITING_PROFILE_DATA

async def receive_profile_username(update: Update, context: ContextTypes.DEFAULT_TYPE):
    profile_username = update.message.text.strip()
    context.user_data["profile_username"] = profile_username

    await update.message.reply_text(
        "🏙 Введите город (любой формат: Москва / msk / Saint Petersburg / London):\n"
        "Система сама определит координаты, язык и таймзону."
    )
    return WAITING_CITY

async def receive_city(update: Update, context: ContextTypes.DEFAULT_TYPE):
    city = update.message.text.strip()
    context.user_data["city"] = city

    await update.message.reply_text("🏷 Введите особую пометку (или '-' для пропуска):")
    return WAITING_SPECIAL_MARK

async def receive_special_mark(update: Update, context: ContextTypes.DEFAULT_TYPE):
    special_mark = update.message.text.strip()
    if special_mark == "-":
        special_mark = None
    context.user_data["special_mark"] = special_mark

    token = context.user_data.get("access_token")
    if not token:
        await update.message.reply_text("❌ Нет токена. Войдите заново: /start")
        return ConversationHandler.END

    profile_data = {
        "naming_mode": context.user_data.get("naming_mode", "db_only"),
        "profile_username": context.user_data.get("profile_username"),
        "city": context.user_data.get("city"),
        "special_mark": special_mark,

        # прокси (как у тебя было)
        "auto_buy_proxy": True,
        "proxy_country": "RU",

        # важно: для бекенда
        "browser_type": "octo",

        # можно оставить пустыми/убрать
        "notes": None,
        "tags": None,
    }

    msg = await update.message.reply_text("⏳ Создаю профиль Octo Browser...")

    logger.info("Creating profile with data: {}", json.dumps(profile_data, ensure_ascii=False))

    success, data = await api_request("POST", "/profiles/", token=token, json_data=profile_data)

    if success and isinstance(data, dict):
        profile_name = data.get("name")
        profile_id = data.get("id")
        external_id = data.get("external_id")

        await msg.edit_text(
            f"✅ <b>Профиль создан!</b>\n\n"
            f"Название: <code>{profile_name}</code>\n"
            f"ID: <code>{profile_id}</code>\n"
            f"Octo UUID: <code>{external_id}</code>\n\n"
            f"Город: <code>{context.user_data.get('city')}</code>\n"
            f"Профиль готов к использованию в Octo Browser!",
            parse_mode="HTML",
        )
    else:
        err_text = _pretty_error(data)
        logger.error("Profile creation failed: {}", err_text)
        await msg.edit_text(
            f"❌ <b>Ошибка создания профиля</b>\n\n"
            f"<code>{err_text[:1200]}</code>",
            parse_mode="HTML",
        )

    return ConversationHandler.END

# ==================== МОИ ПРОФИЛИ ====================

async def show_my_profiles(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    token = context.user_data.get("access_token")
    if not token:
        await query.message.reply_text("❌ Сначала войдите: /start → Войти")
        return

    success, data = await api_request("GET", "/profiles", token=token)

    if not success:
        await query.message.reply_text(f"❌ Ошибка получения профилей:\n{_pretty_error(data)}")
        return

    if not isinstance(data, list):
        await query.message.reply_text(f"❌ Неожиданный формат ответа:\n{_pretty_error(data)}")
        return

    if not data:
        await query.message.reply_text("📋 У вас пока нет профилей")
        return

    text = "📋 <b>Ваши профили:</b>\n\n"
    for profile in data[:10]:
        name = profile.get("name")
        status = profile.get("status")
        external_id = profile.get("external_id")

        text += f"• <b>{name}</b>\n"
        text += f"  Статус: <code>{status}</code>\n"
        text += f"  Octo UUID: <code>{external_id}</code>\n\n"

    await query.message.reply_html(text)

# ==================== MAIN ====================

def main():
    if not settings.TELEGRAM_BOT_TOKEN:
        logger.error("TELEGRAM_BOT_TOKEN not set!")
        return

    logger.info("Starting Telegram bot... API_BASE_URL={}", API_BASE_URL)

    application = Application.builder().token(settings.TELEGRAM_BOT_TOKEN).build()

    application.add_handler(CommandHandler("start", cmd_start))
    application.add_handler(CommandHandler("help", cmd_help))

    login_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(start_login, pattern="^login$")],
        states={
            WAITING_USERNAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_username)],
            WAITING_PASSWORD: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_password)],
        },
        fallbacks=[CommandHandler("cancel", lambda u, c: ConversationHandler.END)],
    )
    application.add_handler(login_conv)

    profile_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(start_create_profile, pattern="^create_profile$")],
        states={
            WAITING_PROFILE_DATA: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_profile_username)],
            WAITING_CITY: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_city)],
            WAITING_SPECIAL_MARK: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_special_mark)],
        },
        fallbacks=[CommandHandler("cancel", lambda u, c: ConversationHandler.END)],
    )
    application.add_handler(profile_conv)

    application.add_handler(CallbackQueryHandler(show_my_profiles, pattern="^my_profiles$"))
    application.add_handler(CallbackQueryHandler(cmd_help, pattern="^help$"))

    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
