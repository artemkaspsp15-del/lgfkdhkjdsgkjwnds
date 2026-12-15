"""Диалог mirova.studio, независимый от транспорта Telegram."""

import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

try:
    MOSCOW = ZoneInfo("Europe/Moscow")
except ZoneInfoNotFoundError:
    MOSCOW = timezone(timedelta(hours=3), "MSK")

MONTHS = (
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
)
MENU = ("menu", "Главное меню")
BACK = ("back", "Назад", "вернуться")
ADMIN = ("admin", "Позвать администратора", "администратор", "админ", "валерия")
BOOK = ("book", "Записаться", "запись", "хочу записаться")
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
    "Укладка или осветление, окрашивание и коррекция бровей + ламинирование ресниц",
    "Ламинирование верхних и нижних ресниц",
]
CATEGORIES = [
    ("brows", "Оформление бровей", "брови"),
    ("lashes", "Ламинирование ресниц", "ресницы", "ламинирование"),
    ("sets", "Комплекс брови и ресницы", "комплекс", "комплекс брови&ресницы"),
    ("permanent", "Перманент бровей", "перманент"),
]
DEPOSIT = "\n\n".join((
    "Для подтверждения записи необходимо внести бронь 500₽. Это нужно для того, чтобы мы были уверены в вашем визите 🤍",
    "Перевести оплату можно по номеру на Т-Банк/СБЕР:",
    "89110168877\n\nИрина Б.",
    "После оплаты пришлите пожалуйста скриншот чека 🙏🏻",
    "*бронь не возвращается в случае отмены записи менее, чем за 48 часов до нее",
    "*бронь уже входит в стоимость услуги, в день процедуры нужно будет оплатить только остаток",
))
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


def media_for(state):
    if state["step"] == "price":
        return {"before": PRICE_CARDS}
    if state["step"] == "bio":
        master = MASTERS[state["profile"]]
        portrait, works = portfolio_photos(state["profile"])
        return {
            "before": portrait, "after": works,
            "album_title": f"Работы {master['genitive']}",
            "prompt": f"Хотите записаться к {master['dative']}?",
        }
    return {}


def demo_slots(now):
    today = now.astimezone(MOSCOW).date()
    slots = []
    for days, time, master in (
        (1, "12:00", "alina"), (1, "15:30", "ira"),
        (2, "11:00", "ira"), (2, "17:00", "alina"),
        (4, "14:00", "alina"), (4, "18:30", "ira"),
    ):
        date = today + timedelta(days=days)
        date_label = f"{date.day} {MONTHS[date.month - 1]}"
        slots.append({
            "id": f"s:{date.isoformat()}:{time.replace(':', '')}",
            "master": master,
            "label": f"{date_label}, {time} · {MASTERS[master]['name']}",
        })
    return slots


def view(state, slots, public=False):
    step = state["step"]
    if step == "menu":
        text = "Чем могу вам помочь?"
        if state["rev"] == 1:
            text = (
                "Здравствуйте!\nНа связи виртуальный помощник mirova.studio 🤍\n\n"
                "Подскажите, пожалуйста, чем могу вам помочь?"
            )
        return text, [BOOK, ("price", "Прайс", "цены", "стоимость"),
                      ("portfolio", "Работы мастеров", "работы мастера", "портфолио"), ADMIN]
    if step == "category":
        categories = [option for option in CATEGORIES if not state.get("master") or option[0] != "permanent"]
        return "На какую процедуру вы хотели бы записаться?", [*categories, MENU]
    if step == "brows":
        return "Ещё немного уточним 🤍", [*BROWS, MENU]
    if step == "sets":
        description = "\n\n".join(f"СЕТ {index} · {text}" for index, text in enumerate(SETS, 1))
        choices = [(f"set{index}", f"СЕТ {index}", str(index)) for index in range(1, len(SETS) + 1)]
        return f"Ещё немного уточним 🤍\n\n{description}", [*choices, MENU]
    if step == "master":
        return "Отлично! Выберите, пожалуйста, мастера 👥", [
            ("alina", "Алина", "алина", "к алине", "мастер алина"),
            ("ira", "Ирина", "ира", "к ирине", "мастер ирина"),
            ("any", "Любой свободный мастер", "любой", "без разницы"), MENU,
        ]
    if step == "request-time":
        return "На какой день и время вам удобно? Валерия проверит свободные окошки 🤍", [ADMIN, MENU]
    if step == "admin-question":
        return "Напишите ваш вопрос, и я передам его Валерии 🤍", [MENU]
    if step == "request-contact":
        return "Оставьте, пожалуйста, телефон для связи или ваш @username в Telegram.", [MENU]
    if step == "slots":
        available = [slot for slot in slots if not state.get("master") or slot["master"] == state["master"]]
        text = (
            "Отправляем вам ближайшие тестовые окошки на процедуру. Когда вам было бы удобнее подойти?"
            if available else
            "На выбранную процедуру сейчас нет свободных окошек. Валерия может помочь подобрать время 🤍"
        )
        return text, [*((slot["id"], slot["label"]) for slot in available),
                      ("no-time", "Нет подходящего времени", "другое время"), MENU]
    if step == "payment":
        return (
            f"{state['service']}\n{state['slot']['label']}\n\n"
            f"Тестовый режим. Переводить деньги не нужно.\n\n{DEPOSIT}"
        ), [ADMIN, MENU]
    if step == "wait":
        return (
            "В данный момент свободных окошек на перманент нет 💔\n\n"
            "Сейчас можно записаться в лист ожидания. Примерное ожидание — 2–2,5 месяца.\n\n"
            "Подскажите, пожалуйста, вам было бы актуально записаться в лист ожидания?"
        ), [("yes", "Да, запишите!", "да"), ("no", "Нет, не актуально", "нет"), MENU]
    if step == "wait-phone":
        if public:
            return "Хорошо! Отправьте, пожалуйста, номер телефона для связи.", [ADMIN, MENU]
        return (
            "Хорошо! Отправьте, пожалуйста, тестовый номер для связи. Например, +7 900 000-00-00."
        ), [ADMIN, MENU]
    if step == "wait-instagram":
        text = (
            "Пришлите ник в Instagram или нажмите «Нет Instagram»."
            if public else
            "И тестовый ник в Instagram, например @demo_studio. "
            "Если аккаунта нет, нажмите «Нет Instagram»."
        )
        return text, [("skip", "Нет Instagram", "нет", "без инстаграма"), ADMIN, MENU]
    if step == "declined":
        return (
            "Хорошо, поняла вас 🤍\n\nМожем ли мы предложить вам другие услуги студии?"
        ), [("book", "Да"), MENU]
    if step == "price":
        return "Отправляем вам прайс студии 🤍\n\nЗаписать вас на процедуру?", [
            ("book", "Да, записаться", "да", "записаться"), ADMIN, MENU,
        ]
    if step == "portfolio":
        return "В студии работают Ирина и Алина 🤍\n\nС каким мастером вы хотели бы познакомиться?", [
            ("bio:ira", "Ирина", "ира", "ирины"), ("bio:alina", "Алина", "алины"), MENU,
        ]
    if step == "bio":
        profile = state["profile"]
        master = MASTERS[profile]
        other = "alina" if profile == "ira" else "ira"
        return master["bio"], [
            ("book", f"Записаться к {master['dative']}", "записаться", f"хочу записаться к {master['dative']}"),
            (f"bio:{other}", f"Посмотреть работы {MASTERS[other]['genitive']}"), MENU,
        ]
    if step == "handoff":
        return "", []
    if step == "wait-done":
        return (
            "Благодарю! Записали вас в лист ожидания. Каждое 10-е число месяца мы распределяем окошки "
            "среди листа ожидания. Когда до вас дойдёт очередь, мы свяжемся с вами по указанному номеру 🤍"
        ), [MENU]
    raise ValueError(f"Неизвестный шаг {step}.")


def prior_step(state):
    """Возможность вернуться назад в диалоге, сохранённом до появления истории."""
    step = state["step"]
    profile = state.get("profile")
    master = state.get("master")
    service = state.get("service") or ""
    if step == "category":
        return {"step": "bio", "profile": profile} if profile else {"step": "menu"}
    if step in ("brows", "sets", "wait"):
        return {"step": "category", "profile": profile, "master": master}
    if step in ("slots", "request-time"):
        parent = {"step": "master", "service": service}
        return dict(prior_step(parent), profile=profile, master=master) if profile and profile == master else parent
    if step == "master":
        if service.startswith("СЕТ "):
            return {"step": "sets"}
        return {"step": "category" if service == "Ламинирование ресниц" else "brows"}
    if step == "payment":
        return {"step": "slots", "profile": profile, "master": master, "service": service}
    if step in ("wait-phone", "declined"):
        return {"step": "wait"}
    if step == "wait-instagram":
        return {"step": "wait-phone"}
    if step == "bio":
        return {"step": "portfolio"}
    if step in ("portfolio", "price"):
        return {"step": "menu"}
    return None


def navigation_history(state):
    if state and "history" in state:
        return state["history"]
    parents = []
    parent = prior_step(state) if state else None
    while parent:
        parents.append(parent)
        parent = prior_step(parent)
    return list(reversed(parents))


def normalize(value):
    return " ".join(
        "".join(char if char.isalnum() else " " for char in value.lower().replace("ё", "е")).split()
    )


def advance(previous, slots, *, text="", action=None, revision=None, receipt=None,
            public=False, has_username=False):
    if previous and previous["step"] == "handoff":
        return None

    history = navigation_history(previous)
    new_revision = previous.get("rev", 0) + 1 if previous else 1
    state = dict(previous or {}, history=history, rev=new_revision)

    def show(step, reply=None, event=None, extra=()):
        state["step"] = step
        if step == "menu" or event:
            state["history"] = []
            state.pop("phone", None)
        elif previous and state["history"] is history and (
            step != previous["step"] or state.get("profile") != previous.get("profile")
        ):
            snapshot = {key: value for key, value in previous.items() if key not in ("history", "rev")}
            state["history"] = [*history[-11:], snapshot]
        prompt, choices = view(state, slots, public)
        buttons = [*extra, *choices]
        if state["history"]:
            buttons.insert(buttons.index(MENU) if MENU in buttons else len(buttons), BACK)
        return {
            "state": state, "text": prompt if reply is None else reply,
            "choices": buttons, "event": event, "media": media_for(state) if reply is None else {},
        }

    def handoff(reason, reply, receipt=None):
        slot = state.get("slot") or {}
        return show("handoff", reply, {
            "reason": reason, "receipt": receipt, "service": state.get("service"),
            "master": slot.get("master") or state.get("master"), "slot": slot.get("label"),
        })

    def submit_request(contact=None):
        if not (has_username or contact):
            return show("request-contact")
        requested_time = state.get("requested_time")
        reason = "Запрос на запись" if requested_time else "Вопрос для администратора"
        reply = (
            "Передала заявку Валерии. Она проверит свободное время и свяжется с вами 🤍"
            if requested_time else "Передала вопрос Валерии. Она свяжется с вами 🤍"
        )
        return show("handoff", reply, {
            "reason": reason, "service": state.get("service"), "master": state.get("master"),
            "requested_time": requested_time, "question": state.get("question"), "contact": contact,
        })

    if not previous:
        return show("menu") if not action else None

    message = text.strip()
    normalized = normalize(message)
    _, choices = view(previous, slots, public)
    if history:
        choices = [*choices, BACK]
    if action:
        if revision != previous["rev"] or not any(option[0] == action for option in [*choices, ADMIN, MENU]):
            return None
    elif normalized:
        aliases = [*choices, (*MENU, "старт", "start", "меню"), ADMIN]
        action = next((key for key, *labels in aliases if any(normalize(label) == normalized for label in labels)), None)

    if action == "menu":
        state = {"rev": new_revision, "history": []}
        return show("menu")
    if action == "back":
        state = dict(history[-1], rev=new_revision, history=history[:-1])
        return show(state["step"])
    if action == "admin":
        if public:
            state.pop("requested_time", None)
            state.pop("question", None)
            return show("admin-question")
        return handoff(
            "Вызов администратора",
            "Хорошо! В скором времени администратор Валерия подключится к чату 🤍\n\nКакой у вас вопрос?",
        )
    if action == "book":
        state.pop("master", None)
        if previous["step"] == "bio":
            state["master"] = state["profile"]
        state.pop("service", None)
        state.pop("slot", None)
        return show("category")
    if action in ("price", "portfolio", "brows", "sets"):
        return show(action)
    if action and action.startswith("bio:"):
        state["profile"] = action[4:]
        return show("bio")
    if action in ("permanent", "yes", "no"):
        return show({"permanent": "wait", "yes": "wait-phone", "no": "declined"}[action])

    service = (
        "Ламинирование ресниц" if action == "lashes" else
        next((label for key, label, *_ in BROWS if key == action), None)
    )
    if service or (action and action.startswith("set")):
        if not service:
            index = int(action[3:])
            service = f"СЕТ {index} · {SETS[index - 1]}"
        state["service"] = service
        schedule_step = "request-time" if public else "slots"
        return show(schedule_step if state.get("master") else "master")
    if previous["step"] == "master" and action:
        if action == "any":
            state.pop("master", None)
        else:
            state["master"] = action
        return show("request-time" if public else "slots")
    if previous["step"] in ("request-time", "admin-question") and message:
        field = "requested_time" if previous["step"] == "request-time" else "question"
        state[field] = message
        return submit_request()
    if previous["step"] == "request-contact":
        phone = re.sub(r"[\s()-]", "", message)
        if re.fullmatch(r"\+?[0-9]{10,15}", phone):
            return submit_request(phone)
        if re.fullmatch(r"@[a-zA-Z0-9_]{5,32}", message):
            return submit_request(message)
        return show("request-contact", "Проверьте, пожалуйста, телефон или отправьте Telegram @username.")
    if action == "no-time":
        return handoff(
            "Нужно подобрать другое время",
            "Хорошо! Администратор Валерия поможет подобрать удобное время 🤍",
        )
    if action and action.startswith("s:"):
        state["slot"] = next(slot for slot in slots if slot["id"] == action)
        return show("payment")
    if previous["step"] == "payment" and receipt:
        return handoff(
            "Получен тестовый чек",
            "Спасибо! Передаю информацию администратору для подтверждения записи 🤍\n\n"
            "С вами свяжутся в ближайшее время!", receipt,
        )
    if previous["step"] == "wait-phone":
        phone = re.sub(r"[\s()-]", "", message)
        if re.fullmatch(r"\+?[0-9]{10,15}", phone):
            state["phone"] = phone
            return show("wait-instagram")
        return show("wait-phone", "Проверьте номер, пожалуйста. Можно отправить его в формате +7 900 000-00-00.")
    if previous["step"] == "wait-instagram":
        if action != "skip" and not re.fullmatch(r"@?[a-zA-Z0-9._]{1,30}", message):
            return show("wait-instagram", "Пришлите ник в формате @demo_studio или нажмите «Нет Instagram».")
        return show("wait-done", event={
            "reason": "Лист ожидания на перманент", "phone": state.pop("phone", None),
            "instagram": "" if action == "skip" else "@" + message.lstrip("@"),
        })
    if previous["step"] == "menu" and not normalized and not receipt:
        return show("menu")
    if previous["step"] == "payment":
        return show("payment", "Пришлите, пожалуйста, тестовый чек фотографией или PDF 🤍")
    return show(
        previous["step"], "Можете выбрать один из вариантов ниже или позвать администратора 🤍",
        extra=[] if ADMIN in choices else [ADMIN],
    )


def event_text(event):
    lines = [event["reason"]]
    if event.get("service"):
        lines.append(f"Процедура — {event['service']}")
    if event.get("master"):
        lines.append(f"Мастер — {MASTERS[event['master']]['name']}")
    fields = (
        ("slot", "Окошко"), ("requested_time", "Желаемое время"), ("question", "Вопрос"),
        ("contact", "Контакт"), ("phone", "Телефон"), ("instagram", "Instagram"),
    )
    lines.extend(f"{label} — {event[key]}" for key, label in fields if event.get(key))
    return "\n".join(lines)
