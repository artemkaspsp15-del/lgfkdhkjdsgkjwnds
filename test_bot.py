"""Локальная проверка без реального токена и сетевого доступа."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from main import read_config
from scenario import ROOT, SERVICES, advance, view
from telegram_bot import Bot, TelegramError, valid_link, check_assets, multipart

URL = "https://dikidi.net/example?source=tg&src=studio"


class API:
    def __init__(self):
        self.calls = []
        self.visible = {}
        self.notices = []
        self.fail_once = None

    def __call__(self, method, params, files=()):
        self.calls.append(method)
        if self.fail_once == method:
            self.fail_once = None
            raise TelegramError(method, 400, "message to edit not found")
        if method == "answerCallbackQuery":
            return True
        if method == "sendMessage":
            self.notices.append(params)
            return {"message_id": 300}
        if method == "deleteMessage":
            self.visible.pop(params["message_id"], None)
            return True
        if method == "sendPhoto":
            mid = len(self.calls) + 100
        else:
            mid = params["message_id"]
            assert mid in self.visible
        self.visible[mid] = params["reply_markup"]["inline_keyboard"]
        assert method in ("sendPhoto", "editMessageCaption", "editMessageMedia")
        if files:
            assert len(files) == 1
            body, _ = multipart(params, files)
            assert b"attach://image0" in body and b'name="image0"' in body
        return {"message_id": mid, "photo": [{"file_id": "id" + str(mid)}]}


class Flow(unittest.TestCase):
    def setUp(self):
        self.dir = TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.api = API()
        self.env = {"BOT_TOKEN":"1:example", "DATA_DIR": self.dir.name, "MIROVA_ADMIN_ID":"42"}
        self.config = read_config(self.env)[1]
        self.bot = Bot(self.config, self.api)
        self.i = 0

    def update(self, **kw):
        self.i += 1
        self.bot.process_update(dict(kw, update_id=self.i))
        self.bot.flush()

    def say(self, text, chat=71):
        self.update(message={"chat":{"type":"private", "id":chat}, "from":{"id":chat}, "text":text})

    @property
    def data(self):
        return self.bot.state["chats"]["direct:71"]

    def tap(self, *actions):
        for action in actions:
            mid = self.data["mid"]
            buttons = self.api.visible[mid]
            value = next(b["callback_data"] for row in buttons for b in row
                         if b.get("callback_data", "").split(":", 2)[-1] == action)
            query = {"id":str(self.i), "from":{"id":71}, "data":value,
                     "message":{"message_id":mid,"chat":{"id":71}}}
            self.update(callback_query=query)
            self.assertEqual(len(self.api.visible), 1)
        return query

    def test_gallery_and_restart(self):
        self.say("/start")
        mid = self.data["mid"]
        self.tap("price", "next", "next", "next", "prev", "back", "portfolio", "bio:ira", "works")
        self.tap(*(["next"] * 9))
        self.bot = Bot(self.config, self.api)
        self.tap("prev", "book", "brows", "color", "back", "back", "back")
        self.assertEqual(self.data["state"]["page"], 8)
        self.tap("back", "bio:alina", "works", "next", "book", "sets", "set5", "menu")
        self.assertEqual(self.data["mid"], mid)
        self.assertEqual(self.api.calls.count("sendPhoto"), 1)
        self.assertIn("editMessageCaption", self.api.calls)
        self.assertIn("editMessageMedia", self.api.calls)
        self.say("/start")
        self.assertEqual(len(self.api.visible), 1)

    def test_link_permissions(self):
        self.say("/dikidi " + URL)
        self.assertFalse(self.bot.link)
        self.say("/dikidi " + URL, 42)
        self.bot = Bot(self.config, self.api)
        self.assertEqual(self.bot.link, URL)
        self.say("/start")
        self.tap("book", "lashes", "both")
        self.assertEqual(self.api.visible[self.data["mid"]][0][0]["url"], URL)
        self.say("/dikidi off", 42)
        self.assertFalse(self.bot.link)
        self.tap("back", "upper", "manual")
        self.say("Во вторник вечером")
        self.say("abc")
        self.assertEqual(self.data["state"]["step"], "contact")
        self.say("@client")
        self.assertIn("Во вторник вечером", self.api.notices[-1]["text"])
        self.assertIn("Алина", self.api.notices[-1]["text"])
        self.assertEqual(len(self.api.visible), 1)

    def test_wait_and_replay(self):
        self.say("/start")
        self.tap("book", "permanent", "yes")
        self.say("123")
        self.assertEqual(self.data["state"]["step"], "phone")
        self.say("+7 900 000 00 01")
        query = self.tap("skip")
        self.update(callback_query=query)
        self.assertEqual(len(self.api.notices), 1)
        self.assertIn("+79000000001", self.api.notices[0]["text"])
        self.assertNotIn("7900", str(self.data))
        self.tap("menu", "admin")
        self.say("Есть парковка?")
        self.say("@name_test")
        self.assertIn("парковка", self.api.notices[-1]["text"])

    def test_deleted_card(self):
        self.say("/start")
        self.api.fail_once = "editMessageCaption"
        self.tap("book", "brows", "shape", "ira")
        self.assertEqual(self.api.calls.count("sendPhoto"), 2)

    def test_valid_config(self):
        for url in ("javascript:evil", "http://dikidi.net/", "https://dikidi.net.evil.example",
                    "https://user@dikidi.net", "https://dikidi.net/a b", "https://["):
            self.assertFalse(valid_link(url))
        self.assertEqual(read_config(dict(self.env, DIKIDI_URL=URL))[1].dikidi, URL)
        self.assertFalse(read_config(dict(self.env, MIROVA_ADMIN_ID=""))[1].admin_id)
        self.assertTrue(valid_link("https://beauty.dikidi.net/123"))

    def test_all_screens(self):
        check_assets()
        for link in ("", URL):
            for admin in (True, False):
                queue = [ROOT]
                seen = set()
                services = set()
                photos = set()
                while queue:
                    state = queue.pop()
                    key = str(sorted((k,v) for k,v in state.items() if k != "history"))
                    if key in seen:
                        continue
                    seen.add(key)
                    photo, text, rows = view(state, link, admin)
                    self.assertTrue((Path(__file__).parent/photo).is_file())
                    photos.add(photo)
                    self.assertLessEqual(len(text.encode("utf-16-le")) // 2, 1024)
                    self.assertTrue(rows)
                    if state["step"] == "booking":
                        services.add(state["service"])
                        self.assertEqual(rows[0][0][0]=="url", bool(link))
                    for row in rows:
                        for action, *_ in row:
                            if action == "url":
                                continue
                            self.assertLessEqual(len(action.encode())+11, 64)
                            res, _ = advance(state, action=action, link=link, admin=admin)
                            queue.append(res)
                self.assertEqual(set(SERVICES.values()), services)
                self.assertEqual(len(photos), 24)


if __name__ == "__main__":
    unittest.main()
