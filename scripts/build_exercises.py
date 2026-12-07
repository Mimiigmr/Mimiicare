"""Builds exercises.json (used by the Telegram bot AND the mini web app).

Poses are described with contact points (hand / foot targets) + hip/shoulder positions.
The web engine solves elbows and knees with 2-bone IK, so authoring stays simple.
Canvas: 400 x 340, floor y = 300, figure faces RIGHT (+x). Limb lengths: torso 80, arm 44+42, leg 55+55.

Run:  python3 scripts/build_exercises.py
"""
import json
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def prone_hip(S, A):
    """Hip on the straight line from shoulder S to ankle A (torso length 80)."""
    dx, dy = A[0] - S[0], A[1] - S[1]
    d = math.hypot(dx, dy)
    return [round(S[0] + 80 * dx / d, 1), round(S[1] + 80 * dy / d, 1)]


def ankle_x(Sx, Sy, Ay):
    """Ankle x so that shoulder->ankle is exactly 190 long (body straight)."""
    return round(Sx - math.sqrt(190 ** 2 - (Ay - Sy) ** 2), 1)


def shoulder_x(Ax, Ay, Sy):
    return round(Ax + math.sqrt(190 ** 2 - (Ay - Sy) ** 2), 1)


def F(lab="", **kw):
    d = {"lab": lab}
    d.update(kw)
    return d


def pr_frame(lab, S, A, hand, hs=1, **kw):
    return F(lab, sh=list(S), hip=prone_hip(S, A), foot=list(A), hand=list(hand), hs=hs, **kw)


EX = []


def add(id, name, group, equip, level, muscles, sr, steps, tips, mistakes, frames, props=None, loop="pingpong", hold=False):
    EX.append({
        "id": id, "name": name, "group": group, "equip": equip, "level": level, "muscles": muscles,
        "sr": sr, "steps": steps, "tips": tips, "mistakes": mistakes, "frames": frames,
        "props": props or {}, "loop": loop, "hold": hold,
    })


# ------------------------------------------------------------------ CHEST
A = (80, 288)
add("pushup", "Push-up", "chest", "Bodyweight", "Beginner", "Chest, front delts, triceps, core", "3 x 8-15",
    ["Haath shoulder se thode chaude, palms floor pe.",
     "Sir se heel tak ek seedhi line, core tight.",
     "Elbows ~45° pe rakh, chest floor ke paas tak neeche aa.",
     "Saans chhodte hue push karke upar, elbows lock mat kar."],
    ["Gardan neutral rakh, floor ke 1 foot aage dekh.", "Na ho paye to knees pe ya incline se shuru kar."],
    ["Kamar neeche latakna (aam galti).", "Aadha neeche jaana - full range kar."],
    [pr_frame("Upar", (shoulder_x(80, 288, 213), 213), A, (262, 297)),
     pr_frame("Neeche", (shoulder_x(80, 288, 275), 275), A, (262, 297))])

BA = (113, 292)
add("incline_pushup", "Incline Push-up", "chest", "Bench / Bodyweight", "Beginner", "Lower-mid chest, triceps",
    "3 x 10-15",
    ["Haath bench ya table pe rakh, shoulder width.", "Body seedhi line, pair peeche.",
     "Chest bench ke paas laa, phir push kar."],
    ["Normal push-up bohot tough ho to yahan se shuru.", "Bench jitna neecha, exercise utni tough."],
    ["Gardan latkana.", "Kohni bahar side mein phailana."],
    [pr_frame("Upar", (255, 166), BA, (257, 248)),
     pr_frame("Neeche", (shoulder_x(113, 292, 214), 214), BA, (257, 248))],
    props={"bench": [222, 248, 112, 10]})

add("bench_press", "Bench Press (Dumbbell/Barbell)", "chest", "Gym", "Intermediate", "Chest, front delts, triceps",
    "4 x 8-12",
    ["Bench pe let, pair floor pe, shoulder blades peeche daba.",
     "Bar/dumbbell chest ke upar, haath seedhe.",
     "Control se neeche chest ki taraf, phir push upar.",
     "Pehle light weight, spotter zaroori."],
    ["Kamar thodi arch, par hips bench se na uthe.", "Neeche 2 sec, upar 1 sec."],
    ["Bar bounce karna.", "Bohot heavy weight aur adhoori reps."],
    [F("Upar", sh=[140, 240], hip=[220, 240], foot=[265, 294], hand=[142, 154], hs=1, fs=-1),
     F("Neeche", sh=[140, 240], hip=[220, 240], foot=[265, 294], hand=[146, 226], hs=1, fs=-1)],
    props={"bench": [88, 250, 232, 10], "weights": True})

# ------------------------------------------------------------------ BACK
add("lat_pulldown", "Lat Pulldown", "back", "Gym machine", "Beginner", "Lats, biceps, mid back", "3 x 10-12",
    ["Seat set kar, thigh pad ke neeche ghutne fit.", "Bar ko wide grip se pakad, thoda peeche jhuk.",
     "Elbows neeche-peeche kheech, bar upper chest tak.", "Slow control se wapas upar."],
    ["Haath se nahi, elbow se kheech.", "Chest bahar, shoulders neeche."],
    ["Gardan ke peeche bar laana.", "Body jhatke se hilana."],
    [F("Upar", hip=[165, 243], t=-10, hand=[196, 88], foot=[226, 294], hs=1, fs=-1),
     F("Neeche", hip=[165, 243], t=-14, hand=[200, 168], foot=[226, 294], hs=1, fs=-1)],
    props={"bench": [118, 245, 90, 10], "cable": [196, 8], "weights": True})

add("db_row", "Dumbbell Row (bent over)", "back", "Dumbbell", "Beginner", "Lats, rhomboids, rear delts, biceps",
    "3 x 10-12",
    ["Ghutne thode mode, kamar aage jhuka (flat back).", "Dumbbell haath mein, haath seedhe neeche.",
     "Elbow peeche kheech, dumbbell pet/kamar ke paas.", "1 sec squeeze, phir slow neeche."],
    ["Peeth seedhi, gardan neutral.", "Shoulder blades ko squeeze kar."],
    ["Peeth gol karna.", "Kamar se jhatka dena."],
    [F("Neeche", hip=[150, 205], t=65, hd=-25, hand=[226, 254], foot=[170, 294], hs=1, fs=-1),
     F("Upar", hip=[150, 205], t=65, hd=-25, hand=[192, 208], foot=[170, 294], hs=1, fs=-1)],
    props={"weights": True})

add("pullup", "Pull-up", "back", "Pull-up bar", "Intermediate", "Lats, biceps, upper back, core", "3 x max (4-10)",
    ["Bar ko shoulder se thoda chaude pakad.", "Hang karke shoulders neeche kheech.",
     "Elbows neeche laa ke chin bar ke upar.", "Slow neeche aa, poora haath seedha."],
    ["Na ho paye to negative reps (sirf neeche aana) kar.", "Pair thode peeche mod le."],
    ["Swing karna.", "Aadha neeche aana."],
    [F("Hang", sh=[250, 126], hip=[250, 206], hand=[252, 40], foot=[232, 262], hs=-1, fs=-1),
     F("Mid", sh=[250, 88], hip=[250, 168], hand=[252, 40], foot=[232, 224], hs=-1, fs=-1),
     F("Upar", sh=[250, 52], hip=[250, 132], hand=[252, 40], foot=[232, 188], hs=-1, fs=-1, hd=-8)],
    props={"pullbar": [250, 40]})

add("superman", "Superman Hold", "back", "Bodyweight", "Beginner", "Lower back, glutes, rear delts", "3 x 12 (2 sec hold)",
    ["Pet ke bal let, haath aage.", "Haath, chest aur pair ek saath upar utha.",
     "2 sec ruk, phir slow neeche."],
    ["Gardan neutral, upar mat dekh.", "Glutes squeeze kar."],
    ["Jhatke se uthna.", "Gardan peeche todna."],
    [F("Neeche", hip=[170, 286], sh=[250, 286], hand=[336, 288], foot=[62, 290], hs=-1, fs=1),
     F("Upar", hip=[170, 286], sh=[245, 259], hand=[330, 246], foot=[68, 262], hs=-1, fs=1, hd=-18)])

# ------------------------------------------------------------------ SHOULDERS
add("shoulder_press", "Shoulder Press (Dumbbell)", "shoulders", "Dumbbell", "Beginner", "Delts, triceps, upper chest",
    "3 x 8-12",
    ["Khade ho, dumbbell kaan ke paas.", "Core tight, ghutne locked nahi.", "Seedha upar push, sir ke upar.",
     "Control se kaan tak wapas."],
    ["Pasliyan bahar na nikle.", "Sir ke upar poora lock."],
    ["Kamar peeche mod ke press karna.", "Bohot heavy weight."],
    [F("Neeche", hip=[200, 190], t=0, hand=[212, 92], foot=[200, 294], hs=1),
     F("Upar", hip=[200, 190], t=0, hand=[206, 24], foot=[200, 294], hs=1)],
    props={"weights": True})

add("front_raise", "Front Raise", "shoulders", "Dumbbell", "Beginner", "Front delts", "3 x 12",
    ["Dumbbell jaangh ke saamne.", "Seedhe haath se shoulder height tak utha.", "Slow neeche."],
    ["Light weight lo - swing nahi.", "Kohni halka bend."],
    ["Body se jhoolna.", "Shoulder se upar le jaana."],
    [F("Neeche", hip=[200, 190], t=0, hand=[206, 196], foot=[200, 294], hs=1),
     F("Upar", hip=[200, 190], t=0, hand=[284, 112], foot=[200, 294], hs=1)],
    props={"weights": True})

# ------------------------------------------------------------------ ARMS
add("bicep_curl", "Bicep Curl", "arms", "Dumbbell", "Beginner", "Biceps, forearms", "3 x 10-12",
    ["Khade ho, dumbbell haath mein, palms aage.", "Elbow body se chipka ke curl kar.",
     "Upar 1 sec squeeze, slow neeche."],
    ["Elbow na hile.", "Poora range - neeche tak haath seedha."],
    ["Kamar hila ke swing karna.", "Jhatke se neeche girana."],
    [F("Neeche", hip=[200, 190], t=0, hand=[206, 192], foot=[200, 294], hs=1),
     F("Upar", hip=[200, 190], t=0, hand=[238, 126], foot=[200, 294], hs=1)],
    props={"weights": True})

add("tricep_dips", "Bench Dips", "arms", "Bench", "Beginner", "Triceps, chest, front delts", "3 x 10-15",
    ["Bench pe haath peeche, pair aage.", "Hips bench se bahar.", "Elbow peeche mod ke 90° tak neeche.",
     "Push karke upar."],
    ["Kohni peeche rakh, bahar nahi.", "Shoulder pe pain ho to roko."],
    ["Bohot neeche jaana.", "Shoulders kaan ki taraf uthana."],
    [F("Upar", sh=[148, 162], hip=[150, 242], hand=[140, 248], foot=[250, 294], hs=1, fs=-1),
     F("Neeche", sh=[148, 206], hip=[150, 286], hand=[140, 248], foot=[250, 294], hs=1, fs=-1)],
    props={"bench": [40, 248, 110, 10]})

# ------------------------------------------------------------------ LEGS
add("squat", "Bodyweight Squat", "legs", "Bodyweight", "Beginner", "Quads, glutes, hamstrings, core", "4 x 12-20",
    ["Pair shoulder width, toes thode bahar.", "Chest upar, core tight.",
     "Hips peeche aur neeche, jaise kursi pe baith raha ho.", "Heel se push karke upar."],
    ["Ghutne pair ki direction mein.", "Thighs floor ke parallel ya neeche."],
    ["Heels uthana.", "Ghutne andar girana."],
    [F("Upar", hip=[180, 190], t=0, hand=[255, 114], foot=[180, 294], hs=1, fs=-1),
     F("Neeche", hip=[146, 238], t=38, hand=[268, 176], foot=[180, 294], hs=1, fs=-1)])

add("lunge", "Lunge", "legs", "Bodyweight", "Beginner", "Quads, glutes, hamstrings", "3 x 10 each leg",
    ["Ek pair aage, ek peeche.", "Seedha neeche jaa, dono ghutne ~90°.",
     "Aage wala ghutna pair se aage nahi.", "Heel se push karke upar."],
    ["Balance ke liye core tight.", "Pair side change kar."],
    ["Aage jhuk jaana.", "Chhota step lena."],
    [F("Upar", hip=[190, 194], t=0, hand=[206, 172], hand2=None, foot=[232, 294], foot2=[145, 284], hs=1, fs=-1, fs2=-1),
     F("Neeche", hip=[190, 238], t=0, hand=[204, 224], foot=[232, 294], foot2=[145, 284], hs=1, fs=-1, fs2=-1)])

add("deadlift", "Romanian Deadlift", "legs", "Dumbbell / Barbell", "Intermediate", "Hamstrings, glutes, lower back",
    "3 x 10",
    ["Pair kandhe width, dumbbell jaangh ke saamne.", "Ghutne halke mode, hips peeche.",
     "Peeth seedhi, weight pair ke paas se neeche.", "Hamstring stretch mehsoos kar, hips aage karke upar."],
    ["Peeth kabhi gol nahi.", "Bar/dumbbell body ke paas."],
    ["Squat bana dena.", "Kamar se uthana."],
    [F("Upar", hip=[190, 190], t=0, hand=[198, 196], foot=[190, 294], hs=1, fs=-1),
     F("Neeche", hip=[138, 208], t=72, hd=-30, hand=[226, 268], foot=[190, 294], hs=1, fs=-1)],
    props={"weights": True})

add("glute_bridge", "Glute Bridge", "legs", "Bodyweight", "Beginner", "Glutes, hamstrings, core", "3 x 15",
    ["Peeth ke bal let, ghutne mode, pair floor pe.", "Heels se push karke hips upar.",
     "Upar 2 sec glutes squeeze.", "Slow neeche."],
    ["Kamar zyada arch mat kar.", "Heels ko dabaye rakh."],
    ["Hips side mein girana.", "Gardan se push karna."],
    [F("Neeche", hip=[190, 284], sh=[110, 284], hand=[192, 296], foot=[250, 294], hs=-1, fs=-1),
     F("Upar", hip=[195, 236], sh=[129.5, 282], hand=[205, 296], foot=[250, 294], hs=-1, fs=-1)])

add("calf_raise", "Calf Raise", "legs", "Bodyweight", "Beginner", "Calves", "4 x 20",
    ["Seedha khade ho.", "Pairon ke panje pe upar utho.", "Upar 1 sec ruk.", "Slow neeche."],
    ["Step pe karoge to range zyada.", "Dheere - jhatka nahi."],
    ["Bounce karna.", "Aadha upar uthna."],
    [F("Neeche", hip=[200, 190], t=0, hand=[206, 192], foot=[200, 294], hs=1),
     F("Upar", hip=[200, 174], t=0, hand=[206, 176], foot=[200, 278], hs=1)])

# ------------------------------------------------------------------ CORE
PA = (61, 288)
add("plank", "Plank", "core", "Bodyweight", "Beginner", "Core, shoulders, glutes", "3 x 30-60 sec hold",
    ["Kohni shoulder ke neeche, forearms floor pe.", "Pair ke panje pe, body ek seedhi line.",
     "Core aur glutes tight, saans normal.", "Time pura hone tak hold."],
    ["Floor se 1 foot aage dekh.", "Hips ko upar-neeche mat kar."],
    ["Kamar latkana.", "Saans rokna."],
    [pr_frame("Hold", (248, 252), PA, (292, 296)), pr_frame("Hold", (248, 249), PA, (292, 296))],
    hold=True)

add("crunch", "Crunch", "core", "Bodyweight", "Beginner", "Upper abs", "3 x 15-20",
    ["Peeth ke bal, ghutne mode.", "Haath sir ke peeche (kheech nahi).", "Shoulders floor se utha, abs squeeze.",
     "Slow neeche."],
    ["Gardan nahi, abs se utho.", "Saans chhod ke upar."],
    ["Gardan kheechna.", "Jhatke se uthna."],
    [F("Neeche", hip=[200, 284], sh=[120, 284], hand=[104, 276], foot=[265, 294], hs=1, fs=-1),
     F("Upar", hip=[200, 284], sh=[134.5, 238], hand=[126, 217], foot=[265, 294], hs=1, fs=-1, hd=-5)])

add("leg_raise", "Leg Raise", "core", "Bodyweight", "Intermediate", "Lower abs, hip flexors", "3 x 12",
    ["Peeth ke bal, haath hips ke neeche.", "Seedhe pair upar 90° tak.", "Slow neeche, floor se pehle ruk.",
     "Kamar floor se chipki rahe."],
    ["Kamar uthe to pair thode mod le.", "Control > speed."],
    ["Kamar arch hona.", "Pair patakna."],
    [F("Neeche", hip=[230, 284], sh=[150, 284], hand=[205, 296], foot=[338, 290], hs=-1),
     F("Mid", hip=[230, 284], sh=[150, 284], hand=[205, 296], foot=[318, 218], hs=-1),
     F("Upar", hip=[230, 284], sh=[150, 284], hand=[205, 296], foot=[236, 176], hs=-1)])

MS = (255, 213)
MA = (80, 288)
mc_hip = prone_hip(MS, MA)
add("mountain_climber", "Mountain Climber", "core", "Bodyweight", "Intermediate", "Core, shoulders, cardio", "3 x 30 sec",
    ["Push-up position, haath shoulder ke neeche.", "Ek ghutna chest ki taraf.", "Jaldi se pair badlo.",
     "Hips neeche, core tight."],
    ["Pehle slow seekh, phir speed.", "Saans lagatar."],
    ["Hips upar uthana.", "Haath hilana."],
    [F("A", sh=list(MS), hip=mc_hip, hand=[262, 297], foot=[92, 288], foot2=[215, 270], hs=1, fs=-1, fs2=-1),
     F("B", sh=list(MS), hip=mc_hip, hand=[262, 297], foot=[215, 270], foot2=[92, 288], hs=1, fs=-1, fs2=-1)])

# ------------------------------------------------------------------ CARDIO
add("high_knees", "High Knees", "cardio", "Bodyweight", "Beginner", "Cardio, quads, core", "4 x 30 sec",
    ["Khade ho, haath bend.", "Ghutne kamar tak utha, jaldi se badlo.", "Panje pe halka, haath pump."],
    ["Seedha khade, aage mat jhuk.", "Saans lagatar."],
    ["Dheere dheere karna.", "Ghutne kam utha na."],
    [F("A", hip=[200, 186], t=0, hand=[230, 124], hand2=[172, 130], foot=[200, 294], foot2=[222, 236], hs=1, fs=-1, fs2=-1),
     F("B", hip=[200, 186], t=0, hand=[172, 130], hand2=[230, 124], foot=[222, 236], foot2=[200, 294], hs=1, fs=-1, fs2=-1)])

add("burpee", "Burpee", "cardio", "Bodyweight", "Intermediate", "Full body, cardio", "3 x 8-12",
    ["Khade ho, phir squat mein haath floor pe.", "Pair peeche jump, plank.", "Pair wapas, squat position.",
     "Upar jump, haath sir ke upar."],
    ["Pehle bina push-up karo.", "Rhythm banao."],
    ["Kamar latkana plank mein.", "Jump mein ghutne lock."],
    [F("Khade", hip=[200, 190], t=0, hand=[206, 192], foot=[200, 294], hs=1, fs=-1),
     F("Squat", hip=[150, 250], t=65, hand=[238, 297], foot=[175, 294], hs=1, fs=-1),
     pr_frame("Plank", MS, MA, (262, 297)),
     F("Squat", hip=[150, 250], t=65, hand=[238, 297], foot=[175, 294], hs=1, fs=-1),
     F("Jump", hip=[200, 168], t=0, hand=[206, 10], foot=[200, 252], hs=1, fs=-1)],
    loop="cycle")

GROUPS = [
    {"id": "chest", "name": "Chest", "emoji": "💪"},
    {"id": "back", "name": "Back", "emoji": "🦍"},
    {"id": "shoulders", "name": "Shoulders", "emoji": "🏔"},
    {"id": "arms", "name": "Arms", "emoji": "💥"},
    {"id": "legs", "name": "Legs & Glutes", "emoji": "🦵"},
    {"id": "core", "name": "Core / Abs", "emoji": "🔥"},
    {"id": "cardio", "name": "Cardio / Fat burn", "emoji": "🏃"},
]

SPLITS = {
    "3": [
        {"name": "Full Body A", "ex": ["squat", "bench_press", "db_row", "shoulder_press", "plank"]},
        {"name": "Full Body B", "ex": ["deadlift", "incline_pushup", "lat_pulldown", "bicep_curl", "leg_raise"]},
        {"name": "Full Body C + Cardio", "ex": ["lunge", "pushup", "pullup", "tricep_dips", "mountain_climber", "high_knees"]},
    ],
    "4": [
        {"name": "Push (chest/shoulder/triceps)", "ex": ["bench_press", "incline_pushup", "shoulder_press", "front_raise", "tricep_dips"]},
        {"name": "Pull (back/biceps)", "ex": ["lat_pulldown", "db_row", "pullup", "bicep_curl", "superman"]},
        {"name": "Legs + Glutes", "ex": ["squat", "lunge", "deadlift", "glute_bridge", "calf_raise"]},
        {"name": "Core + Cardio", "ex": ["plank", "crunch", "leg_raise", "mountain_climber", "burpee", "high_knees"]},
    ],
    "5": [
        {"name": "Push", "ex": ["bench_press", "incline_pushup", "shoulder_press", "tricep_dips"]},
        {"name": "Pull", "ex": ["lat_pulldown", "db_row", "pullup", "bicep_curl"]},
        {"name": "Legs + Glutes", "ex": ["squat", "lunge", "deadlift", "glute_bridge", "calf_raise"]},
        {"name": "Core + Cardio", "ex": ["plank", "crunch", "leg_raise", "mountain_climber", "burpee"]},
        {"name": "Upper Pump + Fat burn", "ex": ["pushup", "front_raise", "bicep_curl", "superman", "high_knees"]},
    ],
}

out = {"groups": GROUPS, "exercises": EX, "splits": SPLITS}
text = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
for path in (os.path.join(ROOT, "public", "app", "exercises.json"), os.path.join(ROOT, "fitbot", "exercises.json")):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
print("exercises:", len(EX), "bytes:", len(text))

# care routines for the web app (same keys the bot uses: cat.slot.item)
import sys
sys.path.insert(0, ROOT)
from fitbot import content  # noqa: E402

care = {cat: {"title": c["title"], "tips": c["tips"],
              "slots": {s: {"label": lab, "items": [{"key": k, "name": n} for k, n in items]} for s, (lab, items) in c["slots"].items()}}
        for cat, c in content.CARE.items()}
with open(os.path.join(ROOT, "public", "app", "care.json"), "w", encoding="utf-8") as f:
    json.dump(care, f, ensure_ascii=False, separators=(",", ":"))
print("care.json written")
