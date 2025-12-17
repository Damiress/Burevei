import asyncio
import httpx
import json
import sys
import os

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from typing import Any, Dict, Optional, Tuple
from app.core.config import settings
from loguru import logger
from pathlib import Path
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

# Добавляем backend в PYTHONPATH
backend_path = Path(__file__).parent.parent
sys.path.insert(0, str(backend_path))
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

    success, data = await api_request("GET", "/profiles/", token=token)

    if not success:
        await query.message.reply_text(f"❌ Ошибка получения профилей:\n{_pretty_error(data)}")
        return

    if not isinstance(data, list):
        await query.message.reply_text(f"❌ Неожиданный формат ответа:\n{_pretty_error(data)}")
        return

    if not data:
        keyboard = [[InlineKeyboardButton("➕ Создать профиль", callback_data="create_profile")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.message.reply_text(
            "📋 <b>У вас пока нет профилей</b>\n\n"
            "Создайте первый профиль для начала работы!",
            parse_mode="HTML",
            reply_markup=reply_markup
        )
        return

    # Сохраняем список профилей для пагинации
    context.user_data["profiles_list"] = data
    
    # Показываем первую страницу (5 профилей)
    await show_profiles_page(query.message, context, page=0)


async def show_profiles_page(message, context: ContextTypes.DEFAULT_TYPE, page: int = 0):
    """Показать страницу со списком профилей"""
    profiles = context.user_data.get("profiles_list", [])
    
    if not profiles:
        return
    
    # Пагинация: по 5 профилей на страницу
    page_size = 5
    total_pages = (len(profiles) + page_size - 1) // page_size
    page = max(0, min(page, total_pages - 1))
    
    start_idx = page * page_size
    end_idx = start_idx + page_size
    page_profiles = profiles[start_idx:end_idx]
    
    text = f"📋 <b>Ваши профили</b> (стр. {page + 1}/{total_pages})\n\n"
    
    keyboard = []
    
    for profile in page_profiles:
        name = profile.get("name", "Unknown")
        status = profile.get("status", "unknown")
        profile_id = profile.get("id")
        
        # Эмодзи для статуса
        status_emoji = {
            "active": "✅",
            "creating": "🔄",
            "paused": "⏸",
            "banned": "🚫",
            "error": "❌",
            "running": "🟢"
        }.get(status, "❓")
        
        # Кнопка для каждого профиля
        button_text = f"{status_emoji} {name}"
        keyboard.append([InlineKeyboardButton(button_text, callback_data=f"profile_{profile_id}")])
    
    # Кнопки навигации
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton("◀️ Назад", callback_data=f"profiles_page_{page-1}"))
    if page < total_pages - 1:
        nav_buttons.append(InlineKeyboardButton("Вперёд ▶️", callback_data=f"profiles_page_{page+1}"))
    
    if nav_buttons:
        keyboard.append(nav_buttons)
    
    # Кнопки действий
    keyboard.append([
        InlineKeyboardButton("➕ Создать", callback_data="create_profile"),
        InlineKeyboardButton("🔄 Обновить", callback_data="my_profiles")
    ])
    keyboard.append([InlineKeyboardButton("◀️ Главное меню", callback_data="main_menu")])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    text += f"\n<i>Всего профилей: {len(profiles)}</i>"
    
    await message.edit_text(text, parse_mode="HTML", reply_markup=reply_markup)


async def show_profiles_page_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик перелистывания страниц"""
    query = update.callback_query
    await query.answer()
    
    # Извлекаем номер страницы из callback_data
    page = int(query.data.split("_")[-1])
    
    await show_profiles_page(query.message, context, page)


# === ДЕТАЛЬНЫЙ ПРОСМОТР ПРОФИЛЯ ===

async def show_profile_details(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показать детальную информацию о профиле"""
    query = update.callback_query
    await query.answer()
    
    # Извлекаем profile_id из callback_data (формат: "profile_123")
    profile_id = int(query.data.split("_")[-1])
    
    token = context.user_data.get("access_token")
    if not token:
        await query.message.reply_text("❌ Сессия истекла. Войдите заново: /start")
        return
    
    # Показываем индикатор загрузки
    await query.message.edit_text("⏳ Загружаю информацию о профиле...")
    
    # Синхронизируем статус с Octo
    sync_success, sync_data = await api_request(
        "POST", f"/profiles/{profile_id}/sync-status", token=token
    )
    
    # Получаем детальную информацию
    success, data = await api_request("GET", f"/profiles/{profile_id}/details", token=token)
    
    if not success:
        await query.message.edit_text(f"❌ Ошибка:\n{_pretty_error(data)}")
        return
    
    # Формируем сообщение
    name = data.get("name", "Unknown")
    status = data.get("status", "unknown")
    browser = data.get("browser_type", "octo")
    external_id = data.get("external_id", "N/A")
    
    # Эмодзи для статуса
    status_emoji = {
        "active": "✅",
        "running": "🟢",
        "creating": "🔄",
        "paused": "⏸",
        "banned": "🚫",
        "error": "❌",
        "deleted": "🗑"
    }.get(status, "❓")
    
    text = f"🌐 <b>{name}</b>\n\n"
    text += f"📊 <b>Статус:</b> {status_emoji} {status.upper()}\n"
    text += f"🖥 <b>Браузер:</b> {browser.upper()}\n"
    text += f"🔑 <b>UUID:</b> <code>{external_id}</code>\n\n"
    
    # Нейминг компоненты
    text += f"👤 <b>Username:</b> {data.get('profile_username')}\n"
    text += f"🏙 <b>Город:</b> {data.get('city')}\n"
    text += f"🔢 <b>Номер:</b> {data.get('city_sequence_number')}\n"
    if data.get("special_mark"):
        text += f"🏷 <b>Пометка:</b> {data.get('special_mark')}\n"
    
    # Прокси
    proxy = data.get("proxy")
    if proxy:
        text += f"\n🔌 <b>Прокси:</b>\n"
        text += f"   • {proxy['type'].upper()} {proxy['host']}:{proxy['port']}\n"
        if proxy.get("country"):
            text += f"   • 🌍 {proxy['country']}"
            if proxy.get("city"):
                text += f" / {proxy['city']}"
            text += "\n"
        if proxy.get("provider"):
            text += f"   • 📦 {proxy['provider']}\n"
        text += f"   • 📊 {proxy['status']}\n"
    
    # Fingerprint (кратко)
    fp = data.get("fingerprint")
    if fp:
        text += f"\n🎭 <b>Fingerprint:</b>\n"
        text += f"   • 📺 {fp['screen']}\n"
        text += f"   • 🌍 {fp['timezone']}\n"
        text += f"   • 🗣 {fp['languages']}\n"
    
    # Статистика
    text += f"\n📈 <b>Статистика:</b>\n"
    text += f"   • Запусков: {data.get('launch_count', 0)}\n"
    
    last_used = data.get("last_used_at")
    if last_used:
        text += f"   • Последнее использование: {last_used[:10]}\n"
    
    if data.get("notes"):
        text += f"\n📝 <b>Заметки:</b> {data['notes'][:100]}\n"
    
    # Кнопки действий
    keyboard = []
    
    # Действия зависят от статуса
    if status == "running":
        keyboard.append([InlineKeyboardButton("⏹ Остановить", callback_data=f"stop_{profile_id}")])
    elif status == "active":
        keyboard.append([InlineKeyboardButton("▶️ Запустить", callback_data=f"start_{profile_id}")])
    
    if status not in ("deleted", "error"):
        keyboard.append([
            InlineKeyboardButton("🔄 Обновить", callback_data=f"profile_{profile_id}"),
            InlineKeyboardButton("🗑 Удалить", callback_data=f"delete_{profile_id}")
        ])
    
    keyboard.append([InlineKeyboardButton("◀️ К списку", callback_data="my_profiles")])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.message.edit_text(text, parse_mode="HTML", reply_markup=reply_markup)


# === УПРАВЛЕНИЕ ПРОФИЛЕМ ===

async def start_profile(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Запустить профиль"""
    query = update.callback_query
    await query.answer()
    
    profile_id = int(query.data.split("_")[-1])
    token = context.user_data.get("access_token")
    
    await query.message.edit_text(f"⏳ Запускаю профиль...")
    
    success, data = await api_request("POST", f"/profiles/{profile_id}/start", token=token)
    
    if success:
        ws = data.get("ws_endpoint", "N/A")
        port = data.get("debug_port", "N/A")
        
        await query.message.edit_text(
            f"✅ <b>Профиль запущен!</b>\n\n"
            f"🔗 <b>WebSocket:</b>\n<code>{ws}</code>\n\n"
            f"🔌 <b>Debug Port:</b> <code>{port}</code>\n\n"
            f"<i>Профиль открылся в Octo Browser</i>",
            parse_mode="HTML"
        )
        
        # Через 3 секунды показываем детали профиля
        await asyncio.sleep(3)
        context.bot_data["temp_callback"] = f"profile_{profile_id}"
        await show_profile_details(update, context)
    else:
        await query.message.edit_text(
            f"❌ <b>Ошибка запуска</b>\n\n{_pretty_error(data)}",
            parse_mode="HTML"
        )


async def stop_profile(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Остановить профиль"""
    query = update.callback_query
    await query.answer()
    
    profile_id = int(query.data.split("_")[-1])
    token = context.user_data.get("access_token")
    
    await query.message.edit_text(f"⏳ Останавливаю профиль...")
    
    success, data = await api_request("POST", f"/profiles/{profile_id}/stop", token=token)
    
    if success:
        await query.message.edit_text(
            f"✅ <b>Профиль остановлен</b>\n\n"
            f"Браузер закрыт.",
            parse_mode="HTML"
        )
        
        await asyncio.sleep(2)
        # Возвращаемся к деталям профиля
        context.bot_data["temp_callback"] = f"profile_{profile_id}"
        await show_profile_details(update, context)
    else:
        await query.message.edit_text(
            f"❌ <b>Ошибка остановки</b>\n\n{_pretty_error(data)}",
            parse_mode="HTML"
        )


async def delete_profile_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Подтверждение удаления профиля"""
    query = update.callback_query
    await query.answer()
    
    profile_id = int(query.data.split("_")[-1])
    
    # Получаем название профиля из списка
    profiles = context.user_data.get("profiles_list", [])
    profile_name = "профиль"
    for p in profiles:
        if p.get("id") == profile_id:
            profile_name = p.get("name", "профиль")
            break
    
    keyboard = [
        [
            InlineKeyboardButton("✅ Да, удалить", callback_data=f"delete_confirmed_{profile_id}"),
            InlineKeyboardButton("❌ Отмена", callback_data=f"profile_{profile_id}")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.message.edit_text(
        f"⚠️ <b>Подтверждение удаления</b>\n\n"
        f"Вы действительно хотите удалить профиль:\n"
        f"<code>{profile_name}</code>?\n\n"
        f"<b>Это действие необратимо!</b>\n"
        f"Профиль будет удален из Octo Browser и базы данных.",
        parse_mode="HTML",
        reply_markup=reply_markup
    )


async def delete_profile_confirmed(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Удалить профиль (подтверждено)"""
    query = update.callback_query
    await query.answer()
    
    profile_id = int(query.data.split("_")[-1])
    token = context.user_data.get("access_token")
    
    await query.message.edit_text(f"⏳ Удаляю профиль...")
    
    success, data = await api_request("DELETE", f"/profiles/{profile_id}", token=token)
    
    if success:
        await query.message.edit_text(
            f"✅ <b>Профиль удален</b>\n\n"
            f"Профиль удален из Octo Browser и базы данных.",
            parse_mode="HTML"
        )
        
        # Обновляем список профилей
        context.user_data.pop("profiles_list", None)
        
        await asyncio.sleep(2)
        # Возвращаемся к списку
        await show_my_profiles(update, context)
    else:
        await query.message.edit_text(
            f"❌ <b>Ошибка удаления</b>\n\n{_pretty_error(data)}",
            parse_mode="HTML"
        )



async def show_main_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Главное меню после авторизации"""
    query = update.callback_query
    await query.answer()
    
    username = context.user_data.get("username", "User")
    role = context.user_data.get("role", "user")
    
    keyboard = [
        [InlineKeyboardButton("🌐 Создать профиль", callback_data="create_profile")],
        [InlineKeyboardButton("📋 Мои профили", callback_data="my_profiles")],
        [InlineKeyboardButton("⚙️ Настройки", callback_data="settings")],
    ]
    
    if role in ("owner", "super_admin", "admin", "head"):
        keyboard.append([InlineKeyboardButton("👥 Управление", callback_data="management")])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.message.reply_html(
        f"👤 <b>{username}</b>\n"
        f"🎭 Роль: <code>{role}</code>\n\n"
        f"Выберите действие:",
        reply_markup=reply_markup
    )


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
    application.add_handler(CallbackQueryHandler(show_main_menu, pattern="^main_menu$"))
    
        # Обработчики профилей
    application.add_handler(CallbackQueryHandler(show_profiles_page_callback, pattern="^profiles_page_\d+$"))
    application.add_handler(CallbackQueryHandler(show_profile_details, pattern="^profile_\d+$"))
    
    # Управление профилями
    application.add_handler(CallbackQueryHandler(start_profile, pattern="^start_\d+$"))
    application.add_handler(CallbackQueryHandler(stop_profile, pattern="^stop_\d+$"))
    application.add_handler(CallbackQueryHandler(delete_profile_confirm, pattern="^delete_\d+$"))
    application.add_handler(CallbackQueryHandler(delete_profile_confirmed, pattern="^delete_confirmed_\d+$"))
if __name__ == "__main__":
    main()
