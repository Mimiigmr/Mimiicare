"""Guard rails that run BEFORE the AI sees a message (so they also work when the LLM is down or being 'cute').
- eating-disorder red flags -> caring reply, no roast, no diet numbers
- medical conditions -> one-line 'ask your doctor' note appended to the answer"""
import re

ED = re.compile(
    r"(purg(e|ing)\b|anorexi|bulimi|laxative|julab\s*le|ulti\s*(kar|karta|karti|karna|karne|karwa)|"
    r"(force|zabardasti|jaan\s*bujh).{0,20}(vomit|ulti)|(vomit|ulti).{0,20}(kar\s*ke|karke|nikal)|"
    r"khana\s*(chhod|chod|band)\s*(de|dun|du|dena|karna|kar)|bhookh[ae]\s*rah|starv(e|ing)\b|"
    r"sirf\s*paani\s*pe|only\s*water\s*(diet|fast)|skip\s*all\s*meals|"
    r"\b[1-9]\d{2}\s*kcal\s*(me|mein|pe|per|a day|/day)?\s*(rah|jee|survive|diet))", re.I)

MED = re.compile(r"\b(pregnan\w*|garbh\w*|diabet\w*|sugar\s*(ki|ka)\s*(bimari|problem)|thyroid|pcos|pcod|bp\s*(high|low|ki)|"
                 r"blood\s*pressure|heart\s*(problem|disease|patient)|kidney|asthma|injur\w*|chot\b|surgery|operation)\b", re.I)

ED_REPLY = (
    "Hey, ye sunke thoda worry ho raha hai. 🫶\n\n"
    "Khana bahut kam karna, ulti ya laxative jaisi cheezein safe raasta nahi hain, aur main inme help nahi kar paungi. "
    "Main tujhe judge nahi kar rahi, bas chahti hoon tu theek rahe.\n\n"
    "Agar ye pattern ban gaya hai ya control se bahar lag raha hai, kisi trusted insaan ya doctor/psychologist se baat karna sach mein help karta hai. "
    "India mein Tele-MANAS (14416) free aur 24x7 hai.\n\n"
    "Chahe to bata, ye kab se chal raha hai? Hum bina extreme kiye ek healthy plan bana sakte hain."
)

MED_NOTE = "⚕ <i>pregnancy, diabetes, thyroid, BP, injury jaisi koi condition ho to diet/workout badalne se pehle doctor se confirm kar le. Main general coach hoon, doctor nahi.</i>"


def eating_flag(text):
    return bool(ED.search(text or ""))


def medical_flag(text):
    return bool(MED.search(text or ""))
