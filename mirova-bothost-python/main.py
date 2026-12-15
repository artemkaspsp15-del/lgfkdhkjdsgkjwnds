"""Точка входа на BotHost и обычном VPS."""

import fcntl
import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from telegram_bot import ROOT, TOKEN_PATTERN, Bot, TelegramAPI, TelegramError, check_assets


@dataclass(frozen=True)
class Config:
    mode: str
    database: Path
    tester_ids: frozenset[int]
    admin_id: Optional[int]
    business_owner: Optional[int]
    missing: tuple[str, ...]

    @property
    def ready(self):
        return not self.missing

    @property
    def public(self):
        return self.mode == "direct"


def read_config(env):
    token = next((
        env[name].strip() for name in ("MIROVA_BOT_TOKEN", "BOT_TOKEN", "TELEGRAM_BOT_TOKEN")
        if env.get(name, "").strip()
    ), "")
    if not TOKEN_PATTERN.fullmatch(token):
        raise ValueError("Укажите токен в поле BotHost или в переменной BOT_TOKEN.")
    mode = env.get("MIROVA_MODE", "direct").strip()
    if mode not in ("business", "direct"):
        raise ValueError("MIROVA_MODE должен быть business или direct.")

    id_values = {}
    missing = []
    fields = ("MIROVA_ADMIN_ID",)
    if mode == "business":
        fields += ("MIROVA_TESTER_IDS", "MIROVA_BUSINESS_OWNER_ID")
    for field in fields:
        raw = env.get(field, "").strip()
        if not raw:
            missing.append(field)
            id_values[field] = []
            continue
        values = [value.strip() for value in raw.split(",")]
        if field != "MIROVA_TESTER_IDS" and len(values) != 1:
            raise ValueError(f"Укажите один числовой Telegram ID в {field}.")
        if not all(re.fullmatch(r"[1-9][0-9]{0,15}", value) and int(value) < 2**52 for value in values):
            raise ValueError(f"Укажите числовые Telegram ID в {field}.")
        id_values[field] = [int(value) for value in values]

    data_dir = Path(env.get("DATA_DIR") or ("/app/data" if env.get("BOT_ID") else ROOT / "data"))
    state_name = "mirova-direct-public.json" if mode == "direct" else "mirova-business.json"
    database = Path(env.get("MIROVA_STATE_FILE") or data_dir / state_name)
    return token, Config(
        mode=mode, database=database,
        tester_ids=frozenset(id_values.get("MIROVA_TESTER_IDS", [])),
        admin_id=next(iter(id_values["MIROVA_ADMIN_ID"]), None),
        business_owner=next(iter(id_values.get("MIROVA_BUSINESS_OWNER_ID", [])), None),
        missing=tuple(missing),
    )


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        token, config = read_config(os.environ)
        check_assets()
        config.database.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with config.database.with_suffix(config.database.suffix + ".lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError("Бот уже запущен с этим файлом состояния.") from None
            Bot(config, TelegramAPI(token)).run()
    except KeyboardInterrupt:
        return 0
    except (ValueError, OSError, TelegramError) as error:
        logging.error("%s", error)
        if isinstance(error, TelegramError) and error.code == 409:
            logging.error("Telegram не разрешает два сеанса опроса или одновременный webhook. Проверьте прежний запуск.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
