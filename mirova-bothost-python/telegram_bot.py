"""Доставка обновлений и сообщений через официальный Telegram Bot API."""

import json
import logging
import os
import re
import secrets
import tempfile
import time
from datetime import datetime, timezone
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from scenario import MASTERS, PRICE_CARDS, advance, demo_slots, event_text, portfolio_photos

ROOT = Path(__file__).resolve().parent
ALLOWED_UPDATES = ["message", "callback_query", "business_connection", "business_message"]
LOG = logging.getLogger("mirova")
TOKEN_PATTERN = re.compile(r"[0-9]+:[A-Za-z0-9_-]+")


class TelegramError(Exception):
    def __init__(self, method, code, description="", retry_after=None):
        safe_description = TOKEN_PATTERN.sub("[токен скрыт]", description)
        detail = f" — {safe_description}" if safe_description else ""
        super().__init__(f"Telegram {method} ({code}){detail}")
        self.code = code
        self.retry_after = retry_after


def asset_file(name):
    asset = (ROOT / name).resolve()
    if not asset.is_relative_to(ROOT / "assets"):
        raise ValueError(f"Недопустимый путь к фотографии: {name}")
    return asset


def check_assets():
    items = list(PRICE_CARDS)
    for profile in MASTERS:
        portrait, works = portfolio_photos(profile)
        items.extend(portrait + works)
    for name, _ in items:
        if not asset_file(name).is_file():
            raise ValueError(f"В архиве отсутствует фотография {name}.")


def multipart(params, files):
    boundary = secrets.token_hex(16)
    body = bytearray()

    def part(headers, content):
        body.extend(f"--{boundary}\r\n{headers}\r\n\r\n".encode("ascii"))
        body.extend(content)
        body.extend(b"\r\n")

    for key, value in params.items():
        field = json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list, bool)) else str(value)
        part(f'Content-Disposition: form-data; name="{key}"', field.encode("utf-8"))
    for index, name in enumerate(files):
        asset = asset_file(name)
        part(
            f'Content-Disposition: form-data; name="image{index}"; filename="{asset.name}"\r\n'
            "Content-Type: image/jpeg",
            asset.read_bytes(),
        )
    body.extend(f"--{boundary}--\r\n".encode("ascii"))
    return bytes(body), f"multipart/form-data; boundary={boundary}"


class TelegramAPI:
    def __init__(self, token):
        self.base_url = f"https://api.telegram.org/bot{token}/"

    def __call__(self, method, params=None, files=()):
        params = {key: value for key, value in (params or {}).items() if value is not None}
        if files:
            body, content_type = multipart(params, files)
        else:
            body = json.dumps(params, ensure_ascii=False).encode("utf-8")
            content_type = "application/json"

        request = Request(self.base_url + method, data=body, headers={"Content-Type": content_type})
        timeout = 45 if files else (35 if method == "getUpdates" else 12)
        try:
            with urlopen(request, timeout=timeout) as response:
                status, raw = response.status, response.read()
        except HTTPError as error:
            status = error.code
            with error:
                raw = error.read()
        except (URLError, OSError, HTTPException) as error:
            reason = error.reason if isinstance(error, URLError) else error
            raise TelegramError(method, "сеть", type(reason).__name__) from None

        try:
            reply = json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            raise TelegramError(method, status, "не удалось прочитать ответ API") from None
        if not reply.get("ok"):
            raise TelegramError(
                method, reply.get("error_code", status), reply.get("description", ""),
                reply.get("parameters", {}).get("retry_after"),
            )
        return reply["result"]


def load_state(path):
    try:
        with path.open(encoding="utf-8") as file:
            return json.load(file)
    except FileNotFoundError:
        return {"chats": {}, "events": [], "pending": []}


def save_state(path, state):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False,
        ) as file:
            temporary = Path(file.name)
            json.dump(state, file, ensure_ascii=False, indent=2)
            file.flush()
            os.fsync(file.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def photo_delivery(address, items, caption=None):
    if len(items) == 1:
        return {
            "method": "sendPhoto", "files": [items[0][0]],
            "params": dict(address, photo="attach://image0", caption=caption or items[0][1]),
        }
    return {
        "method": "sendMediaGroup", "files": [name for name, _ in items],
        "params": dict(address, media=[
            {"type": "photo", "media": f"attach://image{index}",
             "caption": caption if index == 0 and caption else label}
            for index, (_, label) in enumerate(items)
        ]),
    }


def receipt_type(message):
    if message.get("photo"):
        return "Фото в диалоге"
    if (message.get("document") or {}).get("mime_type") == "application/pdf":
        return "PDF в диалоге"
    return None


class Bot:
    def __init__(self, config, api, now=None):
        self.config = config
        self.api = api
        self.now = now or (lambda: datetime.now(timezone.utc))
        self.state = load_state(config.database)
        self.connections = {}

    def persist(self):
        save_state(self.config.database, self.state)

    def can_reply_on_connection(self, connection_id):
        if not connection_id:
            return False
        if connection_id not in self.connections:
            try:
                self.connections[connection_id] = self.api(
                    "getBusinessConnection", {"business_connection_id": connection_id},
                )
            except TelegramError as error:
                if error.code not in (400, 403):
                    raise
                LOG.warning("%s", error)
                return False
        connection = self.connections[connection_id]
        return bool(
            connection.get("is_enabled")
            and connection["user"]["id"] == self.config.business_owner
            and (connection.get("rights") or {}).get("can_reply")
        )

    def apply_input(self, key, chat, user, connection_id, **input_data):
        chats = self.state["chats"]
        pending = self.state["pending"]
        first_delivery = len(pending)
        current = chats.get(key)
        if current and bool(current.get("public")) != self.config.public:
            current = None
        now = self.now()
        slots = [] if self.config.public else demo_slots(now)
        result = advance(
            current["state"] if current else None, slots, public=self.config.public,
            has_username=bool(user.get("username")), **input_data,
        )
        if result is None:
            return False

        nonce = secrets.token_urlsafe(6)
        chats[key] = {
            "chat": chat, "businessId": connection_id, "nonce": nonce,
            "state": result["state"], "public": self.config.public,
        }
        if result["event"]:
            event = dict(result["event"], chat=chat, at=now.isoformat())
            self.state["events"].append(event)
            username = user.get("username")
            dialog = f"@{username} (ID {chat})" if username else f"ID {chat}"
            title = "mirova.studio · новая заявка" if self.config.public else "mirova.studio · тестовая заявка"
            parts = [title, f"Диалог — {dialog}", event_text(event), event.get("receipt")]
            notification = {"chat_id": self.config.admin_id, "text": "\n".join(filter(None, parts))}
            if username:
                notification["reply_markup"] = {
                    "inline_keyboard": [[{"text": "Открыть диалог", "url": f"https://t.me/{username}"}]],
                }
            pending.append(notification)

        address = {"chat_id": chat, "business_connection_id": connection_id}
        media = result["media"]
        if media.get("before"):
            caption = result["text"] if media.get("after") else None
            pending.append(photo_delivery(address, media["before"], caption))
        if media.get("after"):
            pending.append(photo_delivery(address, media["after"], media["album_title"]))
        text = media.get("prompt", result["text"])
        if not current and not self.config.public:
            text += "\n\nТестовый режим. Используйте вымышленные данные."
        message = dict(address, text=text, link_preview_options={"is_disabled": True})
        if result["choices"]:
            message["reply_markup"] = {"inline_keyboard": [
                [{"text": label, "callback_data": f"m:{nonce}:{action}"}]
                for action, label, *_ in result["choices"]
            ]}
        pending.append(message)
        for delivery in pending[first_delivery:]:
            delivery["public"] = self.config.public
        return True

    def handle_message(self, message):
        user = message.get("from") or {}
        chat = message["chat"]["id"]
        connection = message.get("business_connection_id")
        if (
            message["chat"]["type"] != "private" or user.get("id") != chat
            or user.get("is_bot") or message.get("sender_business_bot")
        ):
            return
        text = message.get("text", "")
        pending = self.state["pending"]
        if not connection and text == "/id":
            pending.append({"chat_id": chat, "text": f"Ваш Telegram ID — {chat}", "setup": True})
            return
        if not self.config.ready:
            return
        if not connection and chat == self.config.admin_id and text == "/start" and not self.config.public:
            pending.append({"chat_id": chat, "text": "Уведомления mirova.studio будут приходить сюда."})
            return
        if not self.config.public and chat not in self.config.tester_ids:
            return
        if bool(connection) != (self.config.mode == "business"):
            return
        if connection and not self.can_reply_on_connection(connection):
            return
        key = f"{connection or 'direct'}:{chat}"
        if text == "/reset":
            self.state["chats"].pop(key, None)
            dialog = "Диалог" if self.config.public else "Тестовый диалог"
            pending.append({
                "chat_id": chat, "business_connection_id": connection,
                "text": f"{dialog} сброшен. Напишите любое сообщение, чтобы начать заново.",
                "public": self.config.public,
            })
            return
        if self.config.public and text == "/start":
            self.state["chats"].pop(key, None)
        self.apply_input(key, chat, user, connection, text=text[:500], receipt=receipt_type(message))

    def handle_callback(self, query):
        match = re.fullmatch(r"m:([A-Za-z0-9_-]{8}):(.+)", query.get("data", ""))
        message = query.get("message") or {}
        chat = (message.get("chat") or {}).get("id")
        user = query["from"]
        if not self.config.ready or not match or chat is None or chat != user["id"]:
            return False
        if not self.config.public and chat not in self.config.tester_ids:
            return False

        nonce, action = match.groups()
        for key, chat_data in self.state["chats"].items():
            if chat_data["chat"] != chat or chat_data["nonce"] != nonce:
                continue
            if bool(chat_data.get("public")) != self.config.public:
                continue
            connection = chat_data.get("businessId")
            if self.config.mode == "business":
                message_connection = message.get("business_connection_id")
                if message_connection and message_connection != connection:
                    return False
                if not self.can_reply_on_connection(connection):
                    return False
            elif connection:
                return False
            return self.apply_input(
                key, chat, user, connection, action=action, revision=chat_data["state"]["rev"],
            )
        return False

    def process_update(self, update):
        update_id = update["update_id"]
        if self.state.get("lastUpdate") == update_id:
            return
        callback_answer = None
        if "business_connection" in update:
            connection = update["business_connection"]
            self.connections[connection["id"]] = connection
        elif "callback_query" in update:
            query = update["callback_query"]
            accepted = self.handle_callback(query)
            callback_answer = {"callback_query_id": query["id"]}
            if not accepted:
                callback_answer["text"] = "Выберите вариант в последнем сообщении."
        else:
            message = update.get("business_message") or update.get("message")
            if message:
                self.handle_message(message)
        self.state["lastUpdate"] = update_id
        self.persist()
        if callback_answer:
            try:
                self.api("answerCallbackQuery", callback_answer)
            except TelegramError as error:
                if error.code != 400:
                    LOG.warning("%s", error)

    def flush(self):
        # A blocked administrator must not prevent replies to the tester.
        pending = self.state["pending"]
        for delivery in list(pending):
            if not self.config.ready and not delivery.get("setup"):
                continue
            if not delivery.get("setup") and bool(delivery.get("public")) != self.config.public:
                continue
            if delivery.get("retryAt", 0) > time.time():
                continue
            params = delivery.get("params")
            if params is None:
                params = {key: value for key, value in delivery.items() if key not in ("retryAt", "setup", "public")}
            try:
                self.api(delivery.get("method", "sendMessage"), params, delivery.get("files", ()))
            except TelegramError as error:
                if error.code not in (400, 403):
                    raise
                LOG.warning("%s. Повтор отправки через 60 секунд.", error)
                delivery["retryAt"] = time.time() + 60
            else:
                pending.remove(delivery)
            self.persist()

    def run(self):
        while True:
            try:
                bot = self.api("getMe")
                break
            except TelegramError as error:
                if error.code not in ("сеть", 429) and not (isinstance(error.code, int) and error.code >= 500):
                    raise
                LOG.warning("%s", error)
                time.sleep(error.retry_after or 3)
        if self.state.get("botId", bot["id"]) != bot["id"]:
            raise ValueError("Этот файл состояния принадлежит другому боту. Укажите новый путь MIROVA_STATE_FILE.")
        self.state["botId"] = bot["id"]
        self.persist()
        LOG.info("Telegram подтвердил подключение @%s. Режим %s.", bot["username"], self.config.mode)
        if not self.config.ready:
            LOG.info("Для настройки отправьте боту /id. Нужны переменные %s.", ", ".join(self.config.missing))
        elif self.config.public:
            LOG.info("Меню доступно всем, кто напишет боту в личный чат.")
        if self.config.mode == "business" and not bot.get("can_connect_to_business"):
            LOG.warning("Поддержка бизнес-аккаунта выключена в BotFather. Команда /id доступна.")

        last_update = self.state.get("lastUpdate")
        offset = last_update + 1 if last_update is not None else None
        while True:
            try:
                self.flush()
                updates = self.api("getUpdates", {
                    "offset": offset, "timeout": 25, "allowed_updates": ALLOWED_UPDATES,
                })
                for update in updates:
                    self.process_update(update)
                    offset = update["update_id"] + 1
                    self.flush()
            except TelegramError as error:
                if error.code in (401, 409):
                    raise
                LOG.warning("%s", error)
                time.sleep(error.retry_after or 3)
