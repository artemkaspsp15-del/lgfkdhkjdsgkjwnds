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
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from scenario import MASTERS, PRICE_CARDS, HEADER, advance, view, event_text, portfolio_photos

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
    items = list(PRICE_CARDS) + [(HEADER, "")]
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
        return {"chats": {}, "pending": []}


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


def valid_link(url):
    try:
        split = urlsplit(url)
        host = split.hostname or ""
        return (split.scheme == "https" and not split.username and not split.password
                and split.port in (None, 443) and "@" not in split.netloc
                and len(url) <= 1024 and not re.search(r"[\s\x00-\x1f\\]", url)
                and any(host == d or host.endswith("." + d)
                        for d in ("dikidi.net", "dikidi.ru", "dikidi.online", "dikidi.app")))
    except ValueError:
        return False


class Bot:
    def __init__(self, config, api, now=None):
        self.config = config
        self.api = api
        self.now = now or (lambda: datetime.now(timezone.utc))
        self.state = load_state(config.database)
        self.connections = {}
        self.files = {}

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

    @property
    def link(self):
        return self.state.get("dikidi", self.config.dikidi)

    def notify(self, chat, text, username=None):
        params = {"chat_id": chat, "text": text, "link_preview_options": {"is_disabled": True}}
        if username:
            params["reply_markup"] = {"inline_keyboard": [[
                {"text": "Открыть диалог", "url": "https://t.me/" + username}
            ]]}
        self.state["pending"].append({"params": params})

    def set_link(self, chat, text):
        value = text.partition(" ")[2].strip()
        if value == "off":
            self.state["dikidi"] = ""
            reply = "Ссылка отключена. Клиентам доступна запись через Валерию."
        elif valid_link(value):
            self.state["dikidi"] = value
            reply = "Ссылка сохранена 🤍 Откройте запись заново, чтобы увидеть кнопку DIKIDI."
        else:
            reply = ("Текущая ссылка — " + (self.link or "не задана") +
                     "\n\nПришлите /dikidi и через пробел полную HTTPS-ссылку на запись в DIKIDI. "
                     "Чтобы убрать кнопку, отправьте /dikidi off.")
        self.notify(chat, reply)

    def apply_input(self, key, chat, user, connection_id, **input_data):
        current = self.state["chats"].get(key, {})
        username = user.get("username", "")
        result = advance(current.get("state"), username=username, link=self.link,
                         admin=bool(self.config.admin_id), **input_data)
        if not result:
            return False
        state, event = result
        data = dict(current, chat=chat, businessId=connection_id, nonce=secrets.token_urlsafe(6), state=state)
        self.state["chats"][key] = data
        # Храним только последний ещё не показанный экран каждого клиента.
        pending = self.state["pending"]
        pending[:] = [task for task in pending if task.get("screen") != key]
        if event:
            dialog = f"@{username} (ID {chat})" if username else f"ID {chat}"
            self.notify(self.config.admin_id, event_text(event) + "\nДиалог — " + dialog, username)
        pending.append({"screen": key, "new": not input_data.get("action")})
        return True

    def handle_message(self, message):
        user = message.get("from") or {}
        chat = message["chat"]["id"]
        connection = message.get("business_connection_id")
        if (message["chat"]["type"] != "private" or user.get("id") != chat
                or user.get("is_bot") or message.get("sender_business_bot")):
            return
        text = message.get("text", "").strip()
        if not connection and text == "/id":
            self.notify(chat, f"Ваш Telegram ID — {chat}")
            return
        if not connection and text.split(" ", 1)[0] == "/dikidi":
            if chat == self.config.admin_id:
                self.set_link(chat, text)
            return
        if not self.config.ready:
            return
        if not self.config.public:
            if not connection and chat == self.config.admin_id and text == "/start":
                self.notify(chat, "Уведомления mirova.studio будут приходить сюда.")
                return
            if chat not in self.config.tester_ids or not self.can_reply_on_connection(connection):
                return
        elif connection:
            return
        key = f"{connection or 'direct'}:{chat}"
        self.apply_input(key, chat, user, connection, text=text)

    def handle_callback(self, query):
        match = re.fullmatch(r"m:([A-Za-z0-9_-]{8}):(.+)", query.get("data", ""))
        message = query.get("message") or {}
        chat = (message.get("chat") or {}).get("id")
        user = query["from"]
        if not self.config.ready or not match or chat is None or chat != user["id"]:
            return False
        connection = message.get("business_connection_id")
        if not self.config.public:
            if chat not in self.config.tester_ids or not self.can_reply_on_connection(connection):
                return False
        elif connection:
            return False
        key = f"{connection or 'direct'}:{chat}"
        data = self.state["chats"].get(key)
        nonce, action = match.groups()
        if (not data or data["nonce"] != nonce or not data.get("mid")
                or message.get("message_id") != data["mid"]):
            return False
        return self.apply_input(key, chat, user, connection, action=action)

    def render(self, task):
        data = self.state["chats"][task["screen"]]
        photo, text, rows = view(data["state"], self.link, bool(self.config.admin_id))
        def button(b):
            if b[0] == "url":
                return {"text": b[1], "url": b[2]}
            return {"text": b[1], "callback_data": f'm:{data["nonce"]}:{b[0]}'}
        address = {"chat_id": data["chat"]}
        connection = data["businessId"]
        if connection:
            address["business_connection_id"] = connection
        markup = {"inline_keyboard": [[button(b) for b in row] for row in rows]}
        old = data.get("mid")
        caption = {"caption": text, "parse_mode": "HTML"}
        fresh = task.get("new") or not old
        # Переходы по кнопкам всегда редактируют одну карточку, включая альбом и прайс.
        while True:
            cached = self.files.get(photo)
            media = cached or "attach://image0"
            files = () if cached else [photo]
            if fresh:
                method = "sendPhoto"
                params = dict(address, **caption, photo=media, reply_markup=markup)
            elif photo == data.get("photo"):
                method = "editMessageCaption"
                params = dict(address, **caption, message_id=old, reply_markup=markup)
                files = ()
            else:
                method = "editMessageMedia"
                params = dict(address, message_id=old, reply_markup=markup,
                              media=dict(caption, type="photo", media=media))
            try:
                reply = self.api(method, params, files)
                break
            except TelegramError as error:
                reason = str(error).lower()
                if error.code == 400 and not fresh and "message is not modified" in reason:
                    return
                if error.code == 400 and cached and "file" in reason and method != "editMessageCaption":
                    self.files.pop(photo, None)
                    continue
                if error.code == 400 and not fresh and any(word in reason for word in (
                        "message to edit not found", "message can't be edited", "message_id_invalid",
                        "message identifier is not specified", "message cannot be edited")):
                    fresh = True
                    continue
                raise
        if reply.get("photo"):
            self.files[photo] = reply["photo"][-1]["file_id"]
        data.update(mid=reply["message_id"], photo=photo)
        if old and old != data["mid"]:
            if connection:
                cleanup = {"method": "deleteBusinessMessages",
                           "params": {"business_connection_id": connection, "message_ids": [old]}}
            else:
                cleanup = {"method": "deleteMessage", "params": dict(address, message_id=old)}
            self.state["pending"].append(cleanup)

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
                callback_answer["text"] = "Меню обновилось. Откройте последнюю карточку или отправьте /start."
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
        pending = self.state["pending"]
        for task in list(pending):
            if task.get("retryAt", 0) > time.time():
                continue
            try:
                if "screen" in task:
                    self.render(task)
                else:
                    self.api(task.get("method", "sendMessage"), task["params"])
            except TelegramError as error:
                if error.code in (401, 409):
                    raise
                LOG.warning("%s", error)
                if error.code not in (400, 403) or task.get("params", {}).get("chat_id") == self.config.admin_id and not task.get("method"):
                    task["retryAt"] = time.time() + (error.retry_after or (300 if error.code in (400,403) else 4))
                    self.persist()
                    continue
            pending.remove(task)
            self.persist()
        # Удалить заменённое меню сразу после успешного sendPhoto.
        if any(t.get("method") and not t.get("retryAt") for t in pending):
            self.flush()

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
                    "offset": offset, "timeout": 3 if self.state["pending"] else 25, "allowed_updates": ALLOWED_UPDATES,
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
