# sisterfit/bank.py — готовые тексты роликов SisterFit. Пишем заранее, а не ИИ на лету:
# так нет выдуманных хадисов и опасных советов. Хадисы — только с известными источниками.
# Ролики идут по кругу: упражнение → совет → челлендж → упражнение ...

# Упражнение дня: move — движение из art.MOVES, reps — повторы, tips — 3 подсказки на экране
# (их же читает голос), why — одна фраза о пользе.
EXERCISES = [
    {"id": "squat", "move": "squat", "name": "Приседания", "sub": "для ног и спины", "reps": 8,
     "why": "Укрепляют ноги и ягодицы, помогают легче вставать и носить детей.",
     "tips": ["Руки вперёд, колени до прямого угла", "Колени смотрят туда же, куда носки", "Спина ровная, вес на пятках"]},
    {"id": "march", "move": "march", "name": "Шаги с высоким коленом", "sub": "разогреться за минуту", "reps": 12,
     "why": "Разгоняют кровь и будят тело, хороши для начала тренировки.",
     "tips": ["Колено — до уровня бедра", "Руки работают вместе с ногами", "Дыши ровно, не задерживай дыхание"]},
    {"id": "side_leg", "move": "side_leg", "name": "Отведение ноги в сторону", "sub": "для бёдер и равновесия", "reps": 6,
     "why": "Укрепляют боковые мышцы бедра, которые держат таз ровно при ходьбе.",
     "tips": ["Корпус прямо, не наклоняйся", "Нога идёт в сторону, носок вперёд", "Можно держаться за стул"]},
    {"id": "plie", "move": "plie", "name": "Широкие приседания", "sub": "для внутренней стороны бедра", "reps": 8,
     "why": "Нагружают внутреннюю сторону бедра и ягодицы.",
     "tips": ["Стопы широко, носки чуть врозь", "Колени над носками", "Опускайся медленно, поднимайся легко"]},
    {"id": "calf", "move": "calf", "name": "Подъёмы на носки", "sub": "для икр и щиколоток", "reps": 12,
     "why": "Укрепляют икры и щиколотки, ногам легче после долгого стояния.",
     "tips": ["Поднимайся плавно", "Задержись наверху на секунду", "Для равновесия держись за стену"]},
    {"id": "arm_circles", "move": "arm_circles", "name": "Круги руками", "sub": "для плеч и осанки", "reps": 15,
     "why": "Разминают плечи, которые устают от телефона и готовки.",
     "tips": ["Руки прямые, на уровне плеч", "Круги маленькие и ровные", "Лопатки чуть сведены"]},
    {"id": "overhead", "move": "overhead", "name": "Руки вверх", "sub": "для плеч и спины", "reps": 10,
     "why": "Раскрывают грудь и снимают напряжение в верхней части спины.",
     "tips": ["Тянись макушкой вверх", "Плечи не поднимай к ушам", "Живот слегка подтянут"]},
    {"id": "step_jack", "move": "step_jack", "name": "Шаг в сторону с руками вверх", "sub": "мягкое кардио без прыжков", "reps": 10,
     "why": "Поднимают пульс без прыжков — тихо, соседи и дети спят спокойно.",
     "tips": ["Шаг в сторону, руки вверх", "Без прыжков — мягко для коленей", "Держи темп, но без спешки"]},
    {"id": "knee_cross", "move": "knee_cross", "name": "Колено к ладони", "sub": "для пресса стоя", "reps": 12,
     "why": "Работают мышцы живота, и не надо ложиться на пол.",
     "tips": ["Колено тянется к ладони", "Спина ровная, не сутулься", "На подъёме колена — выдох"]},
]

# Совет сестре: cards — 3–4 короткие карточки (голос читает их), source — источник хадиса.
# icon — что рисуем вверху: glass (стакан воды), plate (тарелка), moon (сон), steps (шаги), heart.
TIPS = [
    {"id": "water", "title": "Вода и аппетит", "icon": "glass",
     "cards": ["Утром — стакан воды, потом чай", "Бутылка на виду — выпьешь больше",
               "Захотелось перекусить? Сначала вода и 10 минут",
               "Пей в три приёма, переводя дыхание — так пил Пророк (с.а.в.)"],
     "source": "Хадис: аль-Бухари, Муслим"},
    {"id": "third", "title": "Треть для еды", "icon": "plate",
     "cards": ["«Если уж нужно есть, то треть желудка — для еды»", "«…треть — для питья и треть — для дыхания»",
               "Ешь медленно: сытость приходит минут через двадцать"],
     "source": "Хадис: ат-Тирмизи"},
    {"id": "plate", "title": "Тарелка на день", "icon": "plate",
     "cards": ["Половина тарелки — овощи", "Четверть — мясо, курица, рыба, яйца или фасоль",
               "Четверть — крупа или хлеб", "Сладкое — после еды и немного"],
     "source": ""},
    {"id": "walk", "title": "10 минут после еды", "icon": "steps",
     "cards": ["После обеда пройдись 10 минут", "Можно дома: по комнате или с ребёнком на руках",
               "Так меньше тяжести и сонливости"],
     "source": ""},
    {"id": "strong", "title": "Сила — тоже благо", "icon": "heart",
     "cards": ["«Сильный верующий лучше и любимее Аллаху, чем слабый, и в каждом есть благо»",
               "Сила — это и здоровая спина, и выносливость", "Начни с 10 минут в день"],
     "source": "Хадис: Муслим"},
    {"id": "small", "title": "Мало, но постоянно", "icon": "heart",
     "cards": ["«Самые любимые Аллаху дела — постоянные, даже если их мало»",
               "Лучше 10 минут каждый день, чем час раз в месяц", "Привяжи тренировку к намазу: например, после зухра"],
     "source": "Хадис: аль-Бухари, Муслим"},
    {"id": "body_right", "title": "Отдых — это не лень", "icon": "moon",
     "cards": ["«У твоего тела есть на тебя право»", "Один-два дня отдыха в неделю — часть тренировок",
               "Мышцы крепнут, пока ты отдыхаешь"],
     "source": "Хадис: аль-Бухари"},
    {"id": "sleep", "title": "Сон и вес", "icon": "moon",
     "cards": ["Когда мало спишь, больше тянет на сладкое", "Убери телефон за полчаса до сна",
               "Ложись пораньше — утром легче встать на фаджр"],
     "source": ""},
    {"id": "protein", "title": "Завтрак, который держит", "icon": "plate",
     "cards": ["Добавь к завтраку яйцо, творог или сыр", "Белок дольше даёт сытость",
               "Меньше перекусов до обеда"],
     "source": ""},
    {"id": "posture", "title": "Шея и телефон", "icon": "heart",
     "cards": ["Подними телефон к глазам, а не голову к телефону", "Каждый час — 5 кругов плечами назад",
               "Шея и спина скажут спасибо"],
     "source": ""},
    {"id": "drinks", "title": "Сладкие напитки", "icon": "glass",
     "cards": ["В стакане сока и газировки много сахара", "Замени на воду с лимоном или чай без сахара",
               "Одна замена в день уже заметна"],
     "source": ""},
    {"id": "warmup", "title": "Перед тренировкой", "icon": "steps",
     "cards": ["Начинай с 3–5 минут разминки", "Шаги на месте и круги руками",
               "Тёплые мышцы меньше травмируются"],
     "source": ""},
    {"id": "pain", "title": "Боль — это сигнал", "icon": "heart",
     "cards": ["Усталость в мышцах — нормально", "Острая боль в суставе — стоп",
               "Беременным и после родов — сначала к врачу"],
     "source": ""},
    {"id": "breath", "title": "Как дышать", "icon": "heart",
     "cards": ["Усилие — на выдохе", "Не задерживай дыхание", "Можешь говорить — темп подходящий"],
     "source": ""},
    {"id": "measure", "title": "Не только весы", "icon": "heart",
     "cards": ["Вес скачет из-за воды — это нормально", "Смотри, как сидит одежда",
               "И на силы: легче ли подниматься по лестнице"],
     "source": ""},
    {"id": "dates", "title": "Финики перед тренировкой", "icon": "plate",
     "cards": ["2–3 финика за час до тренировки дают силы", "Больше не надо — в них много сахара",
               "И стакан воды"],
     "source": ""},
    {"id": "stairs", "title": "Движение в течение дня", "icon": "steps",
     "cards": ["Лестница вместо лифта", "Уборка и игры с детьми — тоже движение",
               "Вставай каждый час хотя бы на минуту"],
     "source": ""},
    {"id": "evening", "title": "Поздний ужин", "icon": "moon",
     "cards": ["Ужинай за 2–3 часа до сна", "Захотелось ночью есть — сначала вода",
               "Если голодна — кефир или горсть орехов"],
     "source": ""},
]

# Челлендж 30 дней: каждый день своё движение на 30 секунд (по кругу).
CHALLENGE = [
    ("march", "Шаги на месте с высоким коленом", "Колено — до уровня бедра"),
    ("squat", "Приседания", "Колени над носками"),
    ("step_jack", "Шаг в сторону с руками вверх", "Без прыжков, мягко"),
    ("calf", "Подъёмы на носки", "Можно держаться за стену"),
    ("arm_circles", "Круги руками", "Руки прямые"),
    ("knee_cross", "Колено к ладони", "На подъёме — выдох"),
    ("plie", "Широкие приседания", "Спина ровная"),
    ("side_leg", "Нога в сторону", "Корпус прямо"),
    ("overhead", "Руки вверх", "Плечи вниз от ушей"),
]
CHALLENGE_DAYS = 30

CTA_VOICE = "Живые эфиры — в нашем клубе для сестёр. Ссылка в шапке профиля."


# Мягкие тренировки (её просьба 26 дек): после родов, при диастазе, 50+ на стуле.
# ЕЁ ПРАВИЛО (26 дек): перед каждым упражнением сверять технику с надёжным источником и писать подсказку
# для ИИ-видео под эту технику. Источники: NHS «Sitting exercises» и «Strength exercises» (nhs.uk),
# памятка NHS Gloucestershire «Postnatal exercises» (GHPI0325), ACE «Bodyweight squat».
# В приседаниях — не ниже бедра параллельно полу (колени ~90°), руки вперёд (её слова).
# scene — что рисуем; move — техника для ИИ-клипа (англ.); warn — оговорка в ролике; source — откуда техника.
DOCTOR_POSTPARTUM = "После родов начинай только после разрешения врача"
DOCTOR_50 = "Если болят суставы или скачет давление — сначала посоветуйся с врачом"
SQUAT_MOVE = ("shallow controlled half squat: feet slightly wider than shoulder-width, toes slightly out; BOTH ARMS ARE "
              "STRAIGHT FORWARD AT SHOULDER HEIGHT THE WHOLE TIME; hips go back and only a little down, knees bend to "
              "about 90 degrees at most, thighs stay ABOVE parallel to the floor, never a deep squat; knees track over "
              "the toes and never cave inward; heels stay flat; back straight, chest up; then she stands up slowly")
SOFT = [
    {"id": "pp_core", "group": "После родов и при диастазе", "name": "Глубокие мышцы живота на выдохе",
     "hook": "Вместо скручиваний при диастазе",
     "scene": "lying on her back on the mat, knees bent, feet flat, small pillow under the head, one hand on the lower belly",
     "move": ("calm breathing: on each exhale she gently draws the lower belly in toward the spine and holds, the back "
              "and pelvis stay completely still, then she slowly lets go; very small, gentle movement"),
     "reps": "5 раз, задержка до 10 секунд",
     "tips": ["Вдох носом, живот свободный", "На выдохе мягко подтяни низ живота и тазовое дно",
              "Спина не двигается, дышать и говорить можно"],
     "warn": DOCTOR_POSTPARTUM + ". При диастазе — без скручиваний",
     "source": "NHS: Postnatal exercises (Gloucestershire)"},
    {"id": "pp_tilt", "group": "После родов и при диастазе", "name": "Наклон таза лёжа",
     "hook": "Ноет поясница после родов?",
     "scene": ("lying flat on her back on the mat, seen from the side in profile, knees bent, both feet flat on the mat, "
               "arms along the body, buttocks and back resting on the mat"),
     "move": ("pelvic tilt: buttocks and hips stay on the mat the whole time; she only gently flattens her lower back "
              "onto the mat, holds, and releases; a very small slow movement, no lifting of the hips"),
     "reps": "5 раз, задержка до 10 секунд",
     "tips": ["Сначала подтяни низ живота", "Прижми поясницу к коврику", "Ягодицы не отрываются"],
     "warn": DOCTOR_POSTPARTUM, "source": "NHS: Postnatal exercises (Gloucestershire)"},
    {"id": "pp_floor", "group": "После родов и при диастазе", "name": "Мышцы тазового дна",
     "hook": "Упражнение, которое никто не видит",
     "scene": "sitting upright on a sturdy chair without arms, feet flat, hands resting on the knees",
     "move": "sits calmly and tall, breathing slowly, almost no visible movement, shoulders relaxed",
     "reps": "4–5 раз, задержка до 10 секунд",
     "tips": ["Подтяни и подними мышцы тазового дна", "Держи до 10 секунд, потом полностью расслабь",
              "Не делай это в туалете"],
     "warn": DOCTOR_POSTPARTUM, "source": "NHS: Postnatal exercises (Gloucestershire)"},
    {"id": "pp_bridge", "group": "После родов и при диастазе", "name": "Ягодичный мостик",
     "hook": "Вернуть силу ягодицам после родов",
     "scene": ("lying flat on her back on the mat, seen from the side in profile, knees bent, both feet flat hip-width "
               "apart, arms along the body"),
     "move": ("glute bridge seen from the side: she slowly lifts her hips off the mat until shoulders, hips and knees form "
              "a straight line, pauses at the top, then slowly lowers the hips back to the mat; shoulders and feet stay "
              "on the mat; repeat twice"),
     "reps": "8 раз",
     "tips": ["Поднимай таз на выдохе", "Наверху сожми ягодицы", "Живот не выпирает «гребнем»"],
     "warn": DOCTOR_POSTPARTUM + ". При диастазе следи, чтобы живот не выпирал",
     "source": "NHS: Postnatal exercises (Gloucestershire), этап 2"},
    {"id": "pp_squat", "group": "После родов и при диастазе", "name": "Мягкий присед",
     "hook": "Ноги и ягодицы после родов",
     "scene": ("standing upright on the mat, feet slightly wider than shoulders, both arms stretched straight forward "
               "at shoulder height, palms down, parallel to the floor"),
     "move": SQUAT_MOVE,
     "reps": "8 раз",
     "tips": ["Колени сгибай примерно до прямого угла", "Колени не заваливаются внутрь", "Руки вперёд, пятки на полу"],
     "warn": DOCTOR_POSTPARTUM, "source": "NHS: Postnatal exercises, этап 2; ACE: Bodyweight squat"},
    {"id": "c_stand", "group": "50+ на стуле", "name": "Встать со стула",
     "hook": "Тяжело вставать с дивана?",
     "scene": "sitting near the front edge of a sturdy chair without arms, feet flat hip-width apart",
     "move": ("leans slightly forward and slowly stands up using her legs, looking forward, then slowly sits back down "
              "with control; hands only lightly guide on the thighs"),
     "reps": "5 раз, чем медленнее, тем лучше",
     "tips": ["Сядь ближе к краю стула", "Наклонись чуть вперёд и вставай ногами", "Садись медленно, смотри вперёд"],
     "warn": DOCTOR_50, "source": "NHS: Strength exercises (sit-to-stand)"},
    {"id": "c_ankle", "group": "50+ на стуле", "name": "Носок на себя и от себя",
     "hook": "Отекают и мёрзнут ноги?",
     "scene": "sitting upright on a sturdy chair without arms, hands holding the sides of the seat",
     "move": ("straightens one leg forward with the foot off the floor, points the toes away, then pulls the toes back "
              "toward herself, slowly, then lowers the leg"),
     "reps": "2 подхода по 5 на каждую ногу",
     "tips": ["Держись за края стула", "Выпрями ногу перед собой", "Носок от себя, потом на себя"],
     "warn": DOCTOR_50, "source": "NHS: Sitting exercises (ankle stretch)"},
    {"id": "c_curls", "group": "50+ на стуле", "name": "Руки с бутылками воды",
     "hook": "Сильные руки в любом возрасте",
     "scene": "sitting upright on a sturdy chair, holding a small water bottle in each hand, arms down by her sides",
     "move": ("biceps curls: upper arms stay by her sides, she bends the elbows and slowly brings the water bottles up "
              "to the shoulders, then slowly lowers them"),
     "reps": "3 подхода по 5 на каждую руку",
     "tips": ["Локти прижаты к бокам", "Поднимай бутылки к плечам", "Опускай медленно"],
     "warn": DOCTOR_50, "source": "NHS: Strength exercises (bicep curls)"},
    {"id": "c_march", "group": "50+ на стуле", "name": "Марш сидя",
     "hook": "Кардио, не вставая со стула",
     "scene": "sitting upright on a sturdy chair without leaning back, hands holding the sides of the seat",
     "move": "seated hip marching: lifts one bent knee as far as comfortable, places the foot down with control, then the other",
     "reps": "по 5 на каждую ногу",
     "tips": ["Не облокачивайся на спинку", "Держись за края стула", "Ставь стопу мягко"],
     "warn": DOCTOR_50, "source": "NHS: Sitting exercises (hip marching)"},
    {"id": "c_chest", "group": "50+ на стуле", "name": "Раскрыть грудь",
     "hook": "Сутулость и тяжесть в спине?",
     "scene": "sitting upright on a sturdy chair away from the backrest, feet flat",
     "move": ("pulls the shoulders back and down, opens the arms out to the sides and gently pushes the chest forward "
              "and up, holds, then relaxes"),
     "reps": "5 раз по 5–10 секунд",
     "tips": ["Плечи назад и вниз", "Руки в стороны", "Грудь мягко вперёд и вверх"],
     "warn": DOCTOR_50, "source": "NHS: Sitting exercises (chest stretch)"},
]
