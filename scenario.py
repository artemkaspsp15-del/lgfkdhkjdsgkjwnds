"""Экраны студии. История хранит выбор клиента, но не тексты Telegram-сообщений."""
import re
from html import escape

HEADER = "assets/header.jpg"
ADMIN = ("admin", "💬 Написать Валерии", "позвать администратора", "админ", "администратор", "валерия")
BOOK = ("book", "✨ Записаться", "запись", "хочу записаться")
MENU = ("menu", "В меню", "главное меню", "меню")
BACK = ("back", "‹ Назад", "вернуться")
MASTERS = {
    "ira": {
        "name": "Ирина", "dative": "Ирине", "genitive": "Ирины",
        "bio": (
            "Привет! Я Ира, основатель студии и топ-мастер по бровям с опытом более 6 лет 🤍\n\n"
            "Работаю с любыми исходниками и обожаю нестандартные запросы. Делаю как натуральные брови, так и графику.\n\n"
            "Я люблю не просто делать красивые брови, а возвращать веру в бровистов после неудачного опыта 💔\n\n"
            "Со мной можно не бояться экспериментов, рассказывать о своих пожеланиях, довериться процессу и кайфануть!"
        ),
    },
    "alina": {
        "name": "Алина", "dative": "Алине", "genitive": "Алины",
        "bio": (
            "Привет! Я Алина, мастер бровей и ресниц. В этой сфере уже третий год 🤍\n\n"
            "В работе больше всего люблю натуральные техники и эффект «брови из бровей». "
            "С графикой тоже на ты и подстроюсь под ваши пожелания и настроение.\n\n"
            "Отдельная любовь — ламинирование ресниц. Делаю яркие завитки, даже если ресницы короткие и смотрят вниз.\n\n"
            "Буду рада видеть тебя у себя на процедуре!"
        ),
    },
}
BROWS = [
    ("color", "Окрашивание и коррекция бровей"),
    ("style", "Долговременная укладка и коррекция бровей", "укладка"),
    ("full", "Укладка или осветление, окрашивание и коррекция", "укладка с окрашиванием", "осветление"),
    ("shape", "Коррекция бровей", "коррекция"),
]
SETS = [
    "Коррекция бровей + ламинирование ресниц",
    "Окрашивание и коррекция бровей + ламинирование ресниц",
    "Долговременная укладка и коррекция бровей + ламинирование ресниц",
    "Укладка, окрашивание и коррекция бровей + ламинирование ресниц",
    "Осветление, окрашивание и коррекция бровей + ламинирование ресниц",
]
CATEGORIES = [
    ("brows", "Оформление бровей", "брови"),
    ("lashes", "Ламинирование ресниц", "ресницы", "ламинирование"),
    ("sets", "Комплекс брови и ресницы", "комплекс", "комплекс брови&ресницы"),
    ("permanent", "Перманент бровей", "перманент"),
]
PRICE_CARDS = [
    ("assets/price/brows-lashes.jpg", "Брови и ресницы"),
    ("assets/price/sets.jpg", "Комплексы"),
    ("assets/price/permanent.jpg", "Перманент бровей"),
]


def portfolio_photos(profile):
    master = MASTERS[profile]
    portrait = (f"assets/{profile}/portrait.jpg", f"Портрет · {master['name']}")
    works = [
        (f"assets/{profile}/work-{index:02}.jpg", f"Работа {master['genitive']} · {index}")
        for index in range(1, 10)
    ]
    return [portrait], works


SHORT = ["Окрашивание + коррекция", "Укладка + коррекция", "Укладка или осветление + цвет", "Только коррекция"]
SERVICES = {key: title for key, title, *_ in BROWS}
SERVICES.update({f"set{i}": name for i, name in enumerate(SETS, 1)})
LASHES = [("upper", "Верхние ресницы"), ("lower", "Нижние ресницы"), ("both", "Верхние и нижние ресницы")]
SERVICES.update({"upper": "Ламинирование верхних ресниц", "lower": "Ламинирование нижних ресниц",
                 "both": "Ламинирование верхних и нижних ресниц"})
ROOT = {"step": "menu"}


def chosen(s):
    title = MASTERS[s["master"]]["name"] if s.get("master") else "Любой свободный мастер"
    return f'{s["service"]}\n<i>{title}</i>'


def view(s, link="", admin=True):
    """Каждый экран — одна фотография, подпись и ряды кнопок."""
    step = s["step"]
    photo = HEADER
    help_row = [[ADMIN]] if admin else []
    rows = []
    if step == "menu":
        text = ("<b>Добро пожаловать в mirova.studio 🤍</b>\n\n"
                "Я помогу выбрать процедуру, познакомлю с мастерами и подскажу, как записаться.")
        rows = [[BOOK], [("price", "Прайс", "цены", "стоимость"),
                         ("portfolio", "Мастера", "работы мастеров", "портфолио")]] + help_row
    elif step == "price":
        i = s.get("page", 0)
        photo, name = PRICE_CARDS[i]
        text = f"<b>{name}</b>  ·  {i+1} из 3\n<i>Прайс mirova.studio</i>"
        rows = [[("prev", "‹ Листать"), ("next", "Листать ›")],
                [BOOK if i != 2 else ("permanent", "🤍 Лист ожидания")]] + help_row
    elif step == "portfolio":
        text = ("<b>Мастера студии</b>\n\n"
                "Ирина  ·  основатель студии, топ-мастер по бровям\n"
                "Алина  ·  мастер по бровям и ресницам\n\n"
                "С кем познакомимся поближе? 🤍")
        rows = [[("bio:ira", "Ирина", "ира"), ("bio:alina", "Алина")]]
    elif step in ("bio", "works"):
        key = s["profile"]
        m = MASTERS[key]
        other = "alina" if key == "ira" else "ira"
        cover, works = portfolio_photos(key)
        if step == "bio":
            photo = cover[0][0]
            text = f'<b>{m["name"]}  ·  mirova.studio</b>\n\n{m["bio"]}'
            rows = [[("works", "Смотреть работы  ›")]]
        else:
            i = s.get("page", 0)
            photo = works[i][0]
            text = f'<b>Работы {m["genitive"]}</b>  ·  {i+1} из {len(works)}'
            rows = [[("prev", "‹ Предыдущая"), ("next", "Следующая ›")]]
        rows += [[("book", f'Записаться к {m["dative"]} 🤍', "записаться")],
                 [(f"bio:{other}", f'О мастере  ·  {MASTERS[other]["name"]}')]]
    elif step == "category":
        subtitle = f'Вы выбрали мастера — {MASTERS[s["master"]]["name"]}.\n' if s.get("master") else ""
        text = f"<b>Запись в студию</b>\n\n{subtitle}Какую процедуру подберём для вас? ✨"
        rows = [[c] for c in CATEGORIES if not s.get("master") or c[0] != "permanent"]
        if s.get("master") == "ira":
            rows = [[CATEGORIES[0]], [("switch", "Другие услуги у Алины")]]
    elif step == "lashes":
        text = "<b>Ламинирование ресниц</b>\n\nВыберите вариант процедуры у Алины 🤍"
        rows = [[option] for option in LASHES] + help_row
    elif step == "brows":
        text = ("<b>Оформление бровей</b>\n\nВыберите процедуру 🤍\n\n"
                "<i>В стоимость укладки или осветления с окрашиванием входит коррекция.</i>")
        rows = [[(b[0], title, *b[1:])] for b, title in zip(BROWS, SHORT)] + help_row
    elif step == "sets":
        text = "<b>Комплексы студии</b>\n\n" + "\n\n".join(
            f"<b>{i}</b>  ·  {name}" for i, name in enumerate(SETS, 1))
        rows = [[(f"set{i}", f"{i}", f"сет {i}") for i in range(1, 6)]] + help_row
    elif step == "master":
        text = f'<b>{s["service"]}</b>\n\nК кому хотите записаться? 🤍'
        rows = [[("ira", "Ирина", "ира", "к ирине"), ("alina", "Алина", "к алине")],
                [("any", "Любой свободный мастер", "любой", "без разницы")]]
    elif step == "booking":
        text = f"<b>Ваш выбор 🤍</b>\n\n{chosen(s)}\n\n"
        if link:
            text += ("Откройте DIKIDI, выберите услугу и мастера, а затем удобное время. "
                     "Подтвердите запись на странице студии.")
            rows = [[("url", "Выбрать время в DIKIDI ↗", link)]]
        elif admin:
            text += "Пока онлайн-запись недоступна, Валерия поможет подобрать удобное время."
        else:
            text += "Онлайн-запись пока недоступна. Загляните чуть позже 🌷"
        if admin:
            rows += [[("manual", "Написать Валерии")]]
    elif step == "manual":
        text = f"<b>Подберём время</b>\n\n{chosen(s)}\n\nНапишите, в какие дни и часы вам удобно прийти 🌿"
    elif step == "admin":
        text = "<b>Связаться с Валерией</b>\n\nНапишите ваш вопрос одним сообщением. Я передам его администратору 🤍"
    elif step == "contact":
        text = "<b>Как с вами связаться?</b>\n\nОставьте номер телефона или @username в Telegram."
    elif step == "wait":
        text = ("<b>Перманент бровей</b>\n\nСейчас ведём лист ожидания. "
                "Ориентировочный срок — 2–2,5 месяца.\n\nХотите оставить заявку? 🤍")
        rows = [[("yes", "Да, хочу", "да"), ("no", "Не сейчас", "нет")]] if admin else []
        if not admin:
            text = "<b>Перманент бровей</b>\n\nПриём заявок в лист ожидания пока недоступен."
    elif step == "no":
        text = "Хорошо 🤍 Посмотрим другие процедуры?"
        rows = [[("book", "Выбрать процедуру", "да")]]
    elif step == "phone":
        text = "<b>Лист ожидания  ·  1 из 2</b>\n\nПришлите номер телефона, по которому мы сможем с вами связаться."
    elif step == "instagram":
        text = "<b>Лист ожидания  ·  2 из 2</b>\n\nЕсли удобно, пришлите ваш ник в Instagram. Этот шаг можно пропустить 🤍"
        rows = [[("skip", "Пропустить", "нет instagram", "нет")]]
    elif step == "done":
        text = "<b>Спасибо! 🤍</b>\n\n" + {
            "manual": "Заявка на подбор времени принята. Дождитесь подтверждения от Валерии.",
            "admin": "Ваш вопрос принят. Валерия свяжется с вами.",
            "wait": "Заявка в лист ожидания принята. Каждого 10-го числа мы распределяем окошки. Когда подойдёт ваша очередь, мы свяжемся с вами.",
        }[s["kind"]]
    else:
        raise ValueError(f"Неизвестный экран {step}")
    if s.get("hint"):
        text += "\n\n" + escape(s["hint"])
    if step != "menu":
        rows.append(([BACK] if s.get("history") else []) + [MENU])
    return photo, text, rows


def norm(value):
    return " ".join(re.sub(r"[^а-яa-z0-9]+", " ", value.lower().replace("ё","е")).split())


def advance(old, *, action=None, text="", username="", link="", admin=True):
    raw = text.strip()
    if not old or raw.split(" ", 1)[0].lower() in ("/start", "/menu", "/reset"):
        return dict(ROOT), None
    s = dict(old)
    s.pop("hint", None)
    history = s.pop("history", [])
    step = s["step"]
    buttons = [b for row in view(old, link, admin)[2] for b in row if b[0] != "url"]
    if action and action not in {b[0] for b in buttons}:
        return None
    if not action and norm(raw):
        action = next((b[0] for b in buttons + [MENU] if norm(raw) in map(norm, b[1:])), None)

    def push(page, **data):
        return dict(data, step=page, history=[*history[-18:], s]), None

    def stay(hint):
        return dict(s, history=history, hint=hint), None

    def submit(kind, **fields):
        return {"step": "done", "kind": kind}, dict(kind=kind, **fields)

    context = {k: s[k] for k in ("master", "service") if k in s}
    if action == "menu":
        return dict(ROOT), None
    if action == "back":
        return dict(history[-1], history=history[:-1]), None
    if action in ("prev", "next"):
        size = len(PRICE_CARDS) if step == "price" else len(portfolio_photos(s["profile"])[1])
        page = (s.get("page", 0) + (1 if action == "next" else -1)) % size
        return dict(s, history=history, page=page), None
    if action == "book":
        return push("category", master=s.get("profile"))
    if action == "switch":
        return push("category", master="alina")
    if action in ("sets", "lashes"):
        return push(action, master="alina")
    if action in ("admin", "manual", "brows"):
        return push(action, **context)
    if action in ("portfolio", "price", "no"):
        return push(action)
    if action and action.startswith("bio:"):
        return push("bio", profile=action[4:])
    if action == "works":
        return push("works", profile=s["profile"])
    if action == "permanent":
        return push("wait")
    if action == "yes":
        return push("phone")
    if action in SERVICES:
        return push("booking" if s.get("master") else "master", service=SERVICES[action], master=s.get("master"))
    if action in ("ira", "alina", "any"):
        return push("booking", service=s["service"], master=None if action == "any" else action)
    if not admin and step in ("phone", "instagram", "admin", "manual", "contact"):
        return dict(ROOT, hint="Приём заявок пока недоступен."), None
    phone = re.sub(r"[\s()-]", "", raw)
    valid = re.fullmatch(r"\+?[0-9]{10,15}", phone)
    if step == "phone":
        return push("instagram", phone=phone) if valid else stay("Проверьте номер. Например, +7 900 000-00-00.")
    if step == "instagram":
        if action != "skip" and not re.fullmatch(r"@?[A-Za-z0-9._]{1,30}", raw):
            return stay("Пришлите ник в формате @name или нажмите «Пропустить».")
        return submit("wait", phone=s["phone"], instagram=None if action else "@" + raw.lstrip("@"))
    if step in ("admin", "manual"):
        if not raw or len(raw) > 1000:
            return stay("Напишите текстом до 1000 символов, пожалуйста.")
        if username:
            return submit(step, question=raw, **context)
        return push("contact", kind=step, question=raw, **context)
    if step == "contact":
        if not valid and not re.fullmatch(r"@[a-zA-Z0-9_]{5,32}", raw):
            return stay("Проверьте номер телефона или @username.")
        return submit(s["kind"], question=s["question"], contact=phone if valid else raw, **context)
    return stay("Выберите вариант с помощью кнопок ниже 🤍")


def event_text(event):
    title = {"wait": "Лист ожидания · перманент", "admin": "Вопрос для Валерии", "manual": "Подбор времени"}
    lines = ["mirova.studio  ·  " + title[event["kind"]]]
    if event.get("master"):
        lines.append("Мастер — " + MASTERS[event["master"]]["name"])
    for key, label in (("service","Услуга"), ("phone","Телефон"), ("instagram","Instagram"),
                       ("contact","Контакт"), ("question","Сообщение")):
        if event.get(key):
            lines.append(f"{label} — {event[key]}")
    return "\n".join(lines)
