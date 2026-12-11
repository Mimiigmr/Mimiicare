"""Static content: care routines, diet, food table, fallback roast lines. All short + Hinglish."""
import random

# ---------------------------------------------------------------- care routines
CARE = {
    "skin": {
        "title": "🧴 Skin Care",
        "slots": {
            "am": ("Subah", [("wash", "Face wash (gentle, thanda paani)"), ("moist", "Moisturizer"),
                             ("sun", "Sunscreen SPF 30+ (bahar jaana ho to bhi, ghar mein bhi)")]),
            "pm": ("Raat", [("wash", "Face wash (din ki dhool/tel hatao)"), ("moist", "Moisturizer"),
                            ("nophone", "Pillow cover saaf + chehra haath se na chhuo")]),
        },
        "tips": ["Face puffy/dull: zyada namak, kam paani aur kam neend sabse badi wajah.",
                 "Subah thande paani ke chheente + 10 min walk = puffiness kam.",
                 "Har 2-3 din mein pillow cover badlo, pimples kam honge.",
                 "Pimples zyada ho ya dard kare to dermatologist ko dikhao."],
    },
    "hair": {
        "title": "💇 Hair Care",
        "slots": {
            "wash": ("Wash day (hafte mein 2-3)", [("shampoo", "Mild shampoo - scalp pe, lambai pe nahi"),
                                                    ("cond", "Conditioner sirf lambai pe"), ("cool", "Aakhri rinse thande paani se")]),
            "oil": ("Oiling (hafte mein 1)", [("oil", "Halka tel, 5 min massage, 30-60 min baad wash")]),
        },
        "tips": ["Protein khao: ande, dal, paneer, soya - baal ka fuel.",
                 "Bohot garam paani se mat nahao.", "Gile baal mat kasho, towel se dabao.",
                 "Achanak bahut baal girna ya patches dikhein to doctor se milo."],
    },
    "body": {
        "title": "🦶 Full Body Care",
        "slots": {
            "daily": ("Daily", [("shower", "Gym ke baad nahana"), ("teeth", "Brush 2 baar"),
                                ("stretch", "5 min stretching"), ("posture", "Posture check: kandhe peeche, gardan seedhi")]),
            "weekly": ("Weekly", [("nails", "Nakhun trim"), ("feet", "Pair saaf + moisturize"),
                                  ("bodylotion", "Body lotion (sardi mein zaroori)")]),
        },
        "tips": ["Phone dekhte waqt gardan jhukti hai - screen aankh ke level pe rakho.",
                 "7-8 ghante neend = fat loss + skin + mood sab.", "Shorts-wale din sunscreen mat bhoolo."],
    },
}

# ---------------------------------------------------------------- diet (veg + egg), ~1900 kcal base day
DIET = [
    ("Breakfast", "3 egg (2 whole + 1 white) bhurji + 2 roti + 1 fruit", "~450 kcal | 25g protein"),
    ("Lunch", "1 katori dal + sabzi + 2 roti + thoda chawal + salad + curd", "~600 kcal | 25g protein"),
    ("Snack", "Roasted chana / soya chunks / 1 glass milk + 1 banana", "~250 kcal | 15g protein"),
    ("Dinner", "100g paneer ya 2-3 egg + sabzi + 1-2 roti + salad", "~550 kcal | 30g protein"),
]
DIET_SWAP = ["Roti ki jagah oats/daliya bhi chalega", "Paneer <-> soya chunks <-> egg swap karo",
             "Chai mein chini kam, cold drink band", "Samosa/chips/maggi: hafte mein 1 baar max"]

# approx kcal, protein per unit (used when AI is off)
FOOD = {
    "roti": (100, 3), "chapati": (100, 3), "paratha": (250, 6), "rice": (200, 4), "chawal": (200, 4),
    "dal": (130, 8), "egg": (75, 6.5), "anda": (75, 6.5), "ande": (75, 6.5), "paneer": (265, 18),
    "sabzi": (100, 3), "curd": (60, 3), "dahi": (60, 3), "banana": (100, 1), "kela": (100, 1),
    "oats": (150, 5), "milk": (120, 6), "doodh": (120, 6), "soya": (170, 26), "chana": (160, 9),
    "samosa": (250, 5), "maggi": (350, 7), "pizza": (280, 12), "biryani": (500, 15), "chai": (80, 2),
    "tea": (80, 2), "coldrink": (140, 0), "burger": (400, 15), "bread": (80, 3), "peanuts": (170, 7),
    "apple": (95, 0.5), "salad": (40, 2), "rajma": (180, 9), "chole": (200, 9), "momos": (35, 1.5),
}

# ---------------------------------------------------------------- fallback lines (used when no AI key)
ROAST = {
    "water_low": ["Hydrate kar bestie, kidney bhi tumhari hi hai 💧", "Itna sukha? Cactus bhi zyada pita hai fr.",
                  "Face puffy ka ek reason ye bhi hai. Paani pi, no cap."],
    "water_ok": ["W hydration 💦 aise hi.", "Ek aur glass, aadat bana le."],
    "meal_junk": ["Junk again? Abs ko tumhara naam yaad nahi aa raha 😭", "Kal ki mehnat aaj samosa kha gaya, ngl."],
    "meal_ok": ["Okay ye chalega, clean W ✅", "Protein dikh raha hai, slay."],
    "skip": ["Excuse number 47. Ginti chal rahi hai 📝", "'Kal se' bol ke kal bhi yahi bologe, lowkey."],
    "done": ["Ye hui na baat, locked in 🔒", "Aaj ka kaam done, kal phir grind."],
    "no_logs": ["Aaj kuch log nahi hua. Fat loss magic se nahi hota fr.", "Khali din = zero progress, simple."],
}


def pick(key):
    return random.choice(ROAST[key])


# ---------------------------------------------------------------- reminder schedule
# key, HH:MM, text, buttons[(label, callback)], days (None=all, or set of weekday 0=Mon)
def schedule(u):
    gym_days = set(u.get("profile", {}).get("gymdays") or [0, 1, 3, 4])
    return [
        ("care_am", "07:30", "☀️ gm! skincare time: face wash + moisturizer + sunscreen, done?",
         [("✅ Done", "care:tick:skin:am:all"), ("🧴 Routine", "care:skin"), ("⏰ Later", "rem:later:care_am")], None),
        ("water1", "09:00", "💧 hydrate check! pehla glass of the day, kab?", None, None),
        ("meal_b", "08:45", "🍳 breakfast hua? bata kya khaya (no lies, I'll know 👀)",
         [("✅ Logged", "meal:ask"), ("⏰ Later", "rem:later:meal_b"), ("❌ Skip", "rem:skip:meal_b")], None),
        ("water2", "11:00", "💧 hydration check #2: sip sip", None, None),
        ("meal_l", "13:30", "🍛 lunch time! dal-sabzi-roti ya bahar ka kachra?",
         [("✅ Logged", "meal:ask"), ("⏰ Later", "rem:later:meal_l"), ("❌ Skip", "rem:skip:meal_l")], None),
        ("water3", "15:00", "💧 paani pi le, lowkey zaruri hai", None, None),
        ("meal_s", "17:15", "🥜 snack o'clock: chana / soya / fruit, samosa nahi pls 🙏",
         [("✅ Logged", "meal:ask"), ("⏰ Later", "rem:later:meal_s"), ("❌ Skip", "rem:skip:meal_s")], None),
        ("workout", "17:45", "🏋 gym time! locked in ho ya naya excuse loading?",
         [("💪 On my way", "wo:going"), ("🎬 Today's plan", "wo:plan"), ("😴 Off today", "wo:off"), ("⏰ Later", "rem:later:workout")],
         gym_days),
        ("water4", "19:00", "💧 post-gym hydration, skip mat karna", None, None),
        ("meal_d", "20:45", "🍽 dinner? protein wala ya sirf roti?",
         [("✅ Logged", "meal:ask"), ("⏰ Later", "rem:later:meal_d"), ("❌ Skip", "rem:skip:meal_d")], None),
        ("wo_check", "21:30", "Gym hua aaj ya sirf plan tha? 👀",
         [("✅ Done", "wo:done"), ("❌ Skipped", "wo:skip")], gym_days),
        ("care_pm", "22:00", "🌙 night routine: skincare + brush, then we glow ✨",
         [("✅ Kar liya", "care:tick:skin:pm:all"), ("🧴 Routine", "care:skin")], None),
        ("report", "22:30", "__report__", None, None),
        ("sleep", "23:00", "😴 sleep time! 7-8 ghante = fat loss + glow up, no cap.",
         [("✅ Going to sleep", "sleep:ok"), ("🦉 Still up", "sleep:late")], None),
        ("weigh", "07:45", "⚖ Sunday weigh-in! khali pet weight bata + front/side pic bhej 📸",
         [("⚖ Log weight", "weigh:ask"), ("⏰ Later", "rem:later:weigh")], {6}),
    ]
