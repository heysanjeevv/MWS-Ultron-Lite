"""Language helpers: detect Hindi/Hinglish vs English, Indian number formats, and text made for speaking."""
from __future__ import annotations

import re

HINGLISH = set("""bataiye boliye jaldi dekhiye achha theek main mai aaj kal pichle pichla sabse kul yaani lekin par
kya kyaa hai hain ho tha thi kaisa kaise kaisi kitna kitne kitni batao bata bataao btao dikhao dikha
karo kro karna krna kar kr raha rha rahi rhi rahe aaj kal abhi mera meri mere mujhe muje humko hume aap aapka tum tumhara
ka ki ke ko se me mein par pe upar neeche niche gaya gya gayi giri gira bhai yaar sona chandi chaandi kharidu khareedu
bechu becho lena lenā lu lun loon chahiye chaiye samjhao samjha matlab kaun kab kahan kaha kidhar kyun kyon aur ya bhi
nahi nhi mat bas chup ruko suno haan ha accha acha theek thik sahi bolo khabar samachar paisa rupaya rupaye wala wali
waale lagao laga hatao dalo daalo sabse zyada jyada kam thoda bahut bohot bohut chal chalu band khula khulega""".split())


def is_hindi(text: str) -> bool:
    if re.search(r"[ऀ-ॿ]", text):
        return True
    words = re.findall(r"[a-z]+", text.lower())
    if words and words[-1] in ("do", "de", "dena", "dijiye", "bolo", "sunao", "samjhao", "dikhao", "bataiye"):
        return True
    hits = sum(1 for w in words if w in HINGLISH)
    en = sum(1 for w in words if w in _EN_MARK)
    if en >= 2 and hits <= en - 1:
        return False                              # "what is PE ratio", "should I buy ITC"
    if en >= 1 and hits == 1 and words and words[0] in _EN_MARK:
        return False
    return hits >= 1 and (hits >= 2 or len(words) <= 4)


_EN_MARK = set("""what is are the how why should would could can does do did i my me you your which when where who
explain tell show give buy sell about of for this that it its today now will going analysis analyse analyze think
please much many level levels price""".split())


def indian(x: float, dec: int = 2) -> str:
    """1234567.8 -> 12,34,567.80"""
    neg = x < 0
    x = abs(x)
    s = f"{x:.{dec}f}"
    whole, _, frac = s.partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
        whole = head + "," + tail
    return ("-" if neg else "") + whole + ("." + frac if frac else "")


def px(x: float | None, unit: str = "") -> str:
    if x is None:
        return "–"
    dec = 2 if abs(x) < 100000 else 0
    if abs(x) >= 10000:
        dec = 0 if unit != "$" else 0
    if abs(x) < 10:
        dec = 3 if unit == "" else 2
    s = indian(x, dec) if unit in ("₹", "") else f"{x:,.{dec}f}"
    return f"{unit}{s}"


def lvl(x: float | None, unit: str = "") -> str:
    """A level, rounded the way traders say it: ₹1,250 not ₹1,250.00."""
    if x is None:
        return "–"
    if abs(x) >= 1000:
        return f"{unit}{indian(round(x), 0)}" if unit in ("₹", "") else f"{unit}{round(x):,}"
    if abs(x) >= 100:
        return f"{unit}{x:,.1f}".replace(".0", "") if unit != "₹" else f"{unit}{indian(x, 1)}".replace(".0", "")
    return px(x, unit)


def pct(x: float | None, sign: bool = True) -> str:
    if x is None:
        return "–"
    return f"{x:+.2f}%" if sign else f"{x:.2f}%"


def spoken_num(x: float) -> str:
    a = abs(x)
    if a >= 1000:
        s = f"{round(x):d}"
    elif a >= 100:
        s = f"{x:.1f}".rstrip("0").rstrip(".")
    else:
        s = f"{x:.2f}".rstrip("0").rstrip(".")
    return s


def for_speech(text: str, hindi: bool) -> str:
    """Screen text -> text a voice can read: no symbols, numbers simplified; Hindi -> Devanagari for the Hindi voice."""
    t = text
    t = re.sub(r"\*\*|__|`|•", "", t)
    t = re.sub(r"score [+\-]?\d/5,?", "", t)
    t = re.sub(r"\((?=[+\-−]?\d)", ", ", t).replace(")", ",")
    t = t.replace("·", ",").replace("—", ", ").replace("→", ", ").replace("|", ",").replace("≈", "")
    t = re.sub(r"(?<=\d)\s*[–-]\s*(?=[₹$]?\d)", " ⟷ ", t)
    t = t.replace("–", " ⟷ ")
    t = re.sub(r"(?<=\d)\s+to\s+(?=[₹$]?\d)", " ⟷ ", t)
    t = re.sub(r"\bpts\b", "points", t)
    t = re.sub(r"\bYoY\b", "year on year", t)
    t = re.sub(r"\bCAGR\b", "C A G R", t)
    t = re.sub(r"(\d)\s*/\s*([₹$]?\d)", r"\1, \2", t)

    def num(m):
        raw = m.group(0)
        sign = raw[0] if raw[0] in "+-−" else ""
        try:
            v = float(raw.lstrip("+-−").replace(",", ""))
        except ValueError:
            return raw
        word = {"+": "plus ", "-": "minus ", "−": "minus "}.get(sign, "")
        return word + spoken_num(v)
    t = re.sub(r"(?<![\w.])[+\-−]?(?:\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d+)?", num, t)
    t = re.sub(r"₹\s*(\d+(?:\.\d+)?)", r"\1 rupees", t)
    t = re.sub(r"\$\s*(\d+(?:\.\d+)?)", r"\1 dollars", t)
    t = t.replace("₹", "rupees ").replace("$", "dollars ")
    t = t.replace("%", " percent")
    t = re.sub(r"[()\[\]{}#*_\"]", " ", t)
    t = re.sub(r"\s+,", ",", t)
    t = re.sub(r",\s*([.;])", r"\1", t)
    t = re.sub(r",\s*,", ",", t)
    t = re.sub(r"\s+", " ", t).strip(" ,")
    if not hindi:
        t = t.replace(" ⟷ ", " to ").replace("⟦", "").replace("⟧", "")
    if hindi:
        t = t.replace(" rupees", " रुपये").replace(" dollars", " डॉलर")
        t = t.replace(" ⟷ ", " से ")
        t = re.sub(r"\bplus\b", "प्लस", t)
        t = re.sub(r"\bminus\b", "माइनस", t)
        t = to_devanagari_speech(t)
    return t


# Hinglish words used in ULTRON's answers -> Devanagari, so the Hindi voice (Lekha) pronounces them properly.
# English market words (support, trend, Nifty...) stay in Latin letters: the voice reads those fine.
HI_DEV = {
    "dekhein": "देखें", "bhasha": "भाषा", "maine": "मैंने", "di": "दी", "seedhi": "सीधी", "baat": "बात",
    "samajhiye": "समझिए", "aise": "ऐसे", "baaki": "बाक़ी", "khade": "खड़े", "taakat": "ताक़त", "doon": "दूँ",
    "karun": "करूँ", "dikhaun": "दिखाऊँ", "chahein": "चाहें", "deti": "देती", "padh": "पढ़",
    "zyadatar": "ज़्यादातर", "jabki": "जबकि", "mukable": "मुक़ाबले", "mila": "मिला", "kul": "कुल", "tasveer": "तस्वीर",
    "badli": "बदली", "kharidari": "ख़रीदारी", "taraf": "तरफ़", "thi": "थी", "the": "थे", "aas-paas": "आस-पास",
    "wajah": "वजह", "dikh": "दिख", "dikhta": "दिखता", "khabrein": "ख़बरें", "nayi": "नई", "uske": "उसके",
    "badhiya": "बढ़िया", "rakh": "रख", "jaldi": "जल्दी", "bataiye": "बताइए", "nazar": "नज़र", "favourite": "favourite",
    "boliye": "बोलिए", "sun": "सुन", "zarurat": "ज़रूरत", "yahin": "यहीं", "shukriya": "शुक्रिया", "doon": "दूँ",
    "dekhna": "देखना", "kahan": "कहाँ", "kab": "कब", "kaise": "कैसे", "kaisa": "कैसा", "kaisi": "कैसी",
    "mujhse": "मुझसे", "aapke": "आपके", "liye": "लिए", "banaya": "बनाया", "gaya": "गया", "taaki": "ताकि",
    "ne": "ने", "lagte": "लगते", "lagti": "लगती", "laga": "लगा", "pichle": "पिछले", "pichla": "पिछला",
    "ghataya": "घटाया", "badhaya": "बढ़ाया", "ghati": "घटी", "badhi": "बढ़ी", "achhe": "अच्छे", "achhi": "अच्छी",
    "baatein": "बातें", "dene": "देने", "thaak": "ठाक", "theek-thaak": "ठीक-ठाक", "hisaab": "हिसाब",
    "mehenga": "महंगा", "sasta": "सस्ता", "rakhiye": "रखिए", "chahenge": "चाहेंगे", "dekhte": "देखते",
    "hue": "हुए", "kehti": "कहती", "bolti": "बोलती", "sunti": "सुनती", "samjhati": "समझाती",
    "ghoom": "घूम", "karunga": "करूँगा", "tabhi": "तभी", "aayegi": "आएगी", "jhukaav": "झुकाव", "achha": "अच्छा",
    "dabav": "दबाव", "bhaagna": "भागना", "haath": "हाथ", "bacha": "बचा", "agla": "अगला", "fix": "fix",
    "lijiye": "लीजिए", "kariye": "करिए", "rakhiye": "रखिए", "dhyaan": "ध्यान", "abhi-abhi": "अभी-अभी",
    "percent": "percent", "lagbhag": "लगभग", "ban": "बन", "hissa": "हिस्सा", "sakta": "सकता", "bhi": "भी",
    "hai": "है", "hain": "हैं", "ho": "हो", "hoon": "हूँ", "hun": "हूँ", "tha": "था", "thi": "थी", "the": "थे",
    "aaj": "आज", "kal": "कल", "abhi": "अभी", "par": "पर", "pe": "पे", "me": "में", "mein": "में", "se": "से",
    "ka": "का", "ki": "की", "ke": "के", "ko": "को", "aur": "और", "ya": "या", "bhi": "भी", "to": "तो",
    "upar": "ऊपर", "neeche": "नीचे", "niche": "नीचे", "jab": "जब", "tak": "तक", "control": "कंट्रोल",
    "aaya": "आया", "aayi": "आई", "aaye": "आए", "khul": "खुल", "sakte": "सकते", "sakta": "सकता", "sakti": "सकती",
    "naye": "नए", "naya": "नया", "range": "रेंज", "bahar": "बाहर", "iske": "इसके", "uske": "उसके", "wait": "वेट",
    "karna": "करना", "behtar": "बेहतर", "roz": "रोज़", "aam": "आम", "move": "मूव", "garam": "गरम", "peeche": "पीछे",
    "mat": "मत", "bhaago": "भागो", "paas": "पास", "guna": "गुना", "average": "एवरेज", "ye": "ये", "yeh": "यह",
    "advice": "एडवाइस", "nahi": "नहीं", "koi": "कोई", "pehle": "पहले", "apna": "अपना", "tay": "तय", "kijiye": "कीजिए",
    "market": "मार्केट", "band": "बंद", "pichla": "पिछला", "session": "सेशन", "khula": "खुला", "sabse": "सबसे",
    "strong": "स्ट्रॉन्ग", "kamzor": "कमज़ोर", "stocks": "स्टॉक्स", "aage": "आगे", "yaani": "यानी", "shaant": "शांत",
    "normal": "नॉर्मल", "ghabrahat": "घबराहट", "badi": "बड़ी", "khabar": "ख़बर", "khabrein": "ख़बरें", "taaza": "ताज़ा",
    "zyada": "ज़्यादा", "gire": "गिरे", "bhaage": "भागे", "upar:": "ऊपर:", "neeche:": "नीचे:", "saal": "साल",
    "mahine": "महीने", "mahina": "महीना", "purani": "पुरानी", "guarantee": "गारंटी", "international": "इंटरनेशनल",
    "rate": "रेट", "gram": "ग्राम", "duty": "ड्यूटी", "baad": "बाद", "hota": "होता", "hoti": "होती", "namaste": "नमस्ते",
    "main": "मैं", "poochiye": "पूछिए", "boliye": "बोलिए", "bata": "बता", "dunga": "दूँगा", "jayega": "जाएगा",
    "chal": "चल", "rahi": "रही", "raha": "रहा", "rahe": "रहे", "gaya": "गया", "gayi": "गई", "diya": "दिया",
    "daal": "डाल", "hata": "हटा", "diye": "दिए", "kuch": "कुछ", "gadbad": "गड़बड़", "hui": "हुई", "ek": "एक",
    "baar": "बार", "phir": "फिर", "jawab": "जवाब", "dete": "देते", "waqt": "वक़्त", "deti": "देती", "karti": "करती",
    "padhti": "पढ़ती", "aapka": "आपका", "aapki": "आपकी", "aap": "आप", "mujhse": "मुझसे", "pooch": "पूछ",
    "isme": "इसमें", "mujhe": "मुझे", "sawaal": "सवाल", "samajh": "समझ", "naam": "नाम", "baare": "बारे",
    "chahiye": "चाहिए", "dikh": "दिख", "kholiye": "खोलिए", "agla": "अगला", "agli": "अगली", "chhuttiyan": "छुट्टियाँ",
    "baje": "बजे", "hoga": "होगा", "ghante": "घंटे", "minute": "मिनट", "baaki": "बाक़ी", "haan": "हाँ",
    "shuru": "शुरू", "hogi": "होगी", "khatam": "ख़त्म", "chhutti": "छुट्टी", "din": "दिन", "nayi": "नई", "mili": "मिली",
    "mil": "मिल", "paya": "पाया", "live": "लाइव", "data": "डेटा", "thoda": "थोड़ा", "ruk": "रुक", "minute,": "मिनट,",
    "keh": "कह", "kyun": "क्यों", "aakhri": "आख़िरी", "fresh": "फ्रेश", "zone": "ज़ोन", "matlab": "मतलब",
    "jaise": "जैसे", "kaafi": "काफ़ी", "khinch": "खिंच", "chuka": "चुका", "akele": "अकेले", "signal": "सिग्नल",
    "wo": "वो", "jahan": "जहाँ", "maana": "माना", "jata": "जाता", "jaate": "जाते", "nikal": "निकल", "taaki": "ताकि",
    "rahe,": "रहे,", "dekho": "देखो", "har": "हर", "kam": "कम", "milte": "मिलते", "ginti": "गिनती", "badhe": "बढ़े",
    "videshi": "विदेशी", "bade": "बड़े", "nishaan": "निशान", "ulti": "उल्टी", "palat": "पलट", "ishara": "इशारा",
    "jaari": "जारी", "toot": "टूट", "toota": "टूटा", "tootne": "टूटने", "galat": "ग़लत", "jaane": "जाने",
    "daam": "दाम", "rahi.": "रही।", "trend": "ट्रेंड", "hisaab": "हिसाब", "buyers": "बायर्स", "sellers": "सेलर्स",
    "per": "पर", "kyunki": "क्योंकि", "lekin": "लेकिन", "agar": "अगर", "toh": "तो", "acha": "अच्छा", "accha": "अच्छा",
    "theek": "ठीक", "bilkul": "बिलकुल", "dekhiye": "देखिए", "samjhiye": "समझिए", "lagta": "लगता", "lag": "लग",
    "dikhta": "दिखता", "bana": "बना", "hua": "हुआ", "hue": "हुए", "ummeed": "उम्मीद", "dar": "डर", "meter": "मीटर",
    "liye": "लिए", "wala": "वाला", "wali": "वाली", "waale": "वाले", "kitna": "कितना", "kya": "क्या",
    "ghata": "घटा", "badha": "बढ़ा", "munafa": "मुनाफ़ा", "kamai": "कमाई", "karz": "क़र्ज़", "sasta": "सस्ता",
    "mehenga": "महंगा", "hissa": "हिस्सा", "tezi": "तेज़ी", "mandi": "मंदी", "girawat": "गिरावट", "ruki": "रुकी",
    "ruk-kar": "रुककर", "chalu": "चालू", "tarah": "तरह", "kis": "किस", "sath": "साथ", "saath": "साथ",
}

HI_DEV.update({"sanjeev": "संजीव", "bas": "बस", "sunaun": "सुनाऊँ", "poochna": "पूछना", "poochiye": "पूछिए", "puchiye": "पूछिए", "taiyari": "तैयारी",
               "karein": "करें", "shuru": "शुरू", "haazir": "हाज़िर", "chhutti": "छुट्टी", "hafte": "हफ़्ते",
               "kariye": "करिए", "zaroorat": "ज़रूरत", "madad": "मदद", "karun": "करूँ", "dekhein": "देखें",
               "bataiye": "बताइए", "ghante": "घंटे", "andaza": "अंदाज़ा", "dijiye": "दीजिए", "raat": "रात"})
HI_DEV.update({"pre": "प्री", "post": "पोस्ट", "kharide": "ख़रीदे", "beche": "बेचे", "andaza": "अंदाज़ा",
               "gap": "गैप", "gift": "गिफ्ट", "crore": "करोड़", "range": "रेंज", "nazar": "नज़र"})
HI_DEV.update({
    "pehla": "पहला", "pehli": "पहली", "pehle": "पहले", "rukawat": "रुकावट", "banta": "बनता", "banti": "बनती",
    "chhoti": "छोटी", "chhota": "छोटा", "yahan": "यहाँ", "wahan": "वहाँ", "beech": "बीच", "karib": "क़रीब",
    "padaav": "पड़ाव", "zyadatar": "ज़्यादातर", "maante": "मानते", "maanta": "मानता", "isliye": "इसलिए",
    "bhaari": "भारी", "palda": "पलड़ा", "atka": "अटका", "saaf": "साफ़", "intezaar": "इंतज़ार", "girte": "गिरते",
    "chaaku": "चाकू", "pakadna": "पकड़ना", "kharidne": "ख़रीदने", "sochne": "सोचने", "jhel": "झेल", "sakein": "सकें",
    "itni": "इतनी", "itna": "इतना", "jagah": "जगह", "thanda": "ठंडा", "aksar": "अक्सर", "lamba": "लंबा",
    "reh": "रह", "tezi": "तेज़ी", "usse": "उससे", "wajah": "वजह", "dhyaan": "ध्यान", "rahe": "रहे",
    "kitne": "कितने", "kitni": "कितनी", "aata": "आता", "aate": "आते", "aati": "आती", "jaata": "जाता",
    "jaati": "जाती", "milti": "मिलती", "milta": "मिलता", "khareedna": "ख़रीदना", "bechna": "बेचना",
    "kharido": "ख़रीदो", "becho": "बेचो", "kaafi": "काफ़ी", "sirf": "सिर्फ़", "dono": "दोनों", "teeno": "तीनों",
    "kai": "कई", "tab": "तब", "jo": "जो", "jise": "जिसे", "jiska": "जिसका", "jinka": "जिनका", "unka": "उनका",
    "inka": "इनका", "iska": "इसका", "uska": "उसका", "iski": "इसकी", "uski": "उसकी", "sabhi": "सभी",
    "saare": "सारे", "saari": "सारी", "zaroor": "ज़रूर", "shayad": "शायद", "pakka": "पक्का", "seedha": "सीधा",
    "dheere": "धीरे", "tezi-se": "तेज़ी से", "naya": "नया", "purana": "पुराना", "bada": "बड़ा", "chhote": "छोटे",
    "kamaal": "कमाल", "mazboot": "मज़बूत", "kamzori": "कमज़ोरी", "taakat": "ताक़त", "khatra": "ख़तरा",
    "jokhim": "जोखिम", "fayda": "फ़ायदा", "nuksaan": "नुक़सान", "kamaai": "कमाई", "dhanda": "धंधा",
    "karobaar": "कारोबार", "kaam": "काम", "log": "लोग", "logon": "लोगों", "desh": "देश", "duniya": "दुनिया",
    "sarkar": "सरकार", "bazaar": "बाज़ार", "hafte": "हफ़्ते", "hafta": "हफ़्ता", "mahine": "महीने", "saalon": "सालों",
    "dinon": "दिनों", "sach": "सच", "asal": "असल", "mein,": "में,", "lambi": "लंबी", "doori": "दूरी",
    "upar-neeche": "ऊपर-नीचे", "bahut": "बहुत", "zara": "ज़रा", "samay": "समय", "jaldbazi": "जल्दबाज़ी",
    "bhaagna": "भागना", "kharidi": "ख़रीदी", "bikwali": "बिकवाली", "uchhal": "उछाल", "girta": "गिरता",
    "chadha": "चढ़ा", "chadh": "चढ़", "phisla": "फिसला", "dikhaati": "दिखाती", "dikhaata": "दिखाता",
    "batati": "बताती", "batata": "बताता", "samjho": "समझो", "kehna": "कहना", "mushkil": "मुश्किल",
    "aasaan": "आसान", "zaruri": "ज़रूरी", "khaas": "ख़ास", "mauka": "मौक़ा", "faisla": "फ़ैसला",
    "tarika": "तरीक़ा", "tareeke": "तरीक़े", "aapko": "आपको", "humein": "हमें", "hum": "हम", "unhone": "उन्होंने",
    "kaha": "कहा", "bola": "बोला", "lekar": "लेकर", "dekhkar": "देखकर", "karke": "करके", "hokar": "होकर",
    "wapas": "वापस", "dobara": "दोबारा", "vaise": "वैसे", "waise": "वैसे", "haalanki": "हालाँकि", "fir": "फिर",
    "jitna": "जितना", "utna": "उतना", "kabhi": "कभी", "hamesha": "हमेशा", "yaad": "याद", "haal": "हाल",
    "bechne": "बेचने", "baith": "बैठ", "ruke": "रुके", "chalega": "चलेगा", "chalegi": "चलेगी",
    "ladhai": "लड़ाई", "mehnat": "मेहनत", "padhiye": "पढ़िए", "suniye": "सुनिए", "socho": "सोचो", "sochiye": "सोचिए", "dijiye": "दीजिए", "kar dijiye": "कर दीजिए", "sunao": "सुनाओ", "pakdiye": "पकड़िए", "kahunga": "कहूँगा", "de": "दे", "dena": "देना",
    "chinta": "चिंता", "lagna": "लगना", "thodi": "थोड़ी", "thode": "थोड़े", "likhiye": "लिखिए", "kijiye": "कीजिए", "dekhiye": "देखिए", "lijiye": "लीजिए", "rehne": "रहने", "rehna": "रहना", "rehta": "रहता", "rehti": "रहती", "jhukaav": "झुकाव", "kayam": "क़ायम", "savdhaan": "सावधान", "tika": "टिका", "mazbooti": "मज़बूती", "aayegi": "आएगी", "chubhta": "चुभता", "koshish": "कोशिश", "kamane": "कमाने", "aadhi": "आधी", "tayyar": "तैयार", "sach": "सच", "kahun": "कहूँ", "imaandari": "ईमानदारी", "samajh": "समझ", "boss": "बॉस", "boss,": "बॉस,", "mili-juli": "मिली-जुली", "barabar": "बराबर", "door": "दूर", "dekhti": "देखती", "karti": "करती", "favour": "favour", "commit": "commit",
})


def to_devanagari_speech(text: str) -> str:
    def rep(m):
        w = m.group(0)
        d = HI_DEV.get(w.lower())
        return d if d else w
    return re.sub(r"[A-Za-z][A-Za-z\-]*", rep, text)


# ---------------------------------------------------------------- Roman Hinglish -> Devanagari (for the voice)
_V_IND = {"aa": "आ", "a": "अ", "ee": "ई", "ii": "ई", "i": "इ", "oo": "ऊ", "uu": "ऊ", "u": "उ", "ai": "ऐ",
          "au": "औ", "e": "ए", "o": "ओ"}
_V_MAT = {"aa": "ा", "a": "", "ee": "ी", "ii": "ी", "i": "ि", "oo": "ू", "uu": "ू", "u": "ु", "ai": "ै",
          "au": "ौ", "e": "े", "o": "ो"}
_CONS = [("chh", "छ"), ("ksh", "क्ष"), ("kh", "ख"), ("gh", "घ"), ("ch", "च"), ("jh", "झ"), ("th", "थ"),
         ("dh", "ध"), ("ph", "फ"), ("bh", "भ"), ("sh", "श"), ("gy", "ज्ञ"), ("k", "क"), ("g", "ग"), ("c", "क"),
         ("j", "ज"), ("t", "त"), ("d", "द"), ("n", "न"), ("p", "प"), ("f", "फ़"), ("b", "ब"), ("m", "म"),
         ("y", "य"), ("r", "र"), ("l", "ल"), ("v", "व"), ("w", "व"), ("s", "स"), ("h", "ह"), ("z", "ज़"),
         ("q", "क़"), ("x", "क्स")]
_VOWELS = ["aa", "ee", "ii", "oo", "uu", "ai", "au", "a", "e", "i", "o", "u"]


def translit(word: str) -> str:
    w = word.lower()
    out = []
    i = 0
    prev_cons = False
    while i < len(w):
        v = next((x for x in _VOWELS if w.startswith(x, i)), None)
        if v:
            if prev_cons:
                # word-final short 'a' after a consonant is usually long in Hinglish (raha -> रहा)
                if v == "a" and i + 1 == len(w) and len(w) > 2:
                    out.append("ा")
                elif v == "i" and i + 1 == len(w):
                    out.append("ी")
                else:
                    out.append(_V_MAT[v])
            else:
                out.append("आ" if v == "a" and i + 1 == len(w) and i > 0 else _V_IND[v])
            i += len(v)
            prev_cons = False
            continue
        c = next(((k, d) for k, d in _CONS if w.startswith(k, i)), None)
        if not c:
            out.append(w[i])
            i += 1
            prev_cons = False
            continue
        k, d = c
        nxt = w[i + len(k):i + len(k) + 1]
        if k == "n" and prev_cons is False and out and nxt and nxt not in "aeiou" and nxt != "":
            out.append("ं")                     # nasal before a consonant
            i += 1
            continue
        if prev_cons and (k in ("y", "r", "v", "w") or (out and out[-1] == d)):
            out.append("्")                     # real conjuncts only: क्या, प्र, पत्ता; else keep the schwa
        out.append(d)
        i += len(k)
        prev_cons = True
    return "".join(out)


_EN: set | None = None


def _english() -> set:
    global _EN
    if _EN is None:
        try:
            _EN = {x.strip().lower() for x in open("/usr/share/dict/words", encoding="utf-8", errors="ignore")}
        except OSError:
            _EN = set()
        _EN |= {"nifty", "sensex", "rsi", "vwap", "ema", "ok", "okay", "trend", "support", "resistance", "breakout",
                "chart", "stock", "stocks", "market", "percent", "rupees", "dollars", "intraday", "sideways",
                "bullish", "bearish", "overall", "close", "range", "level", "levels", "volume", "news", "update",
                "index", "sector", "gold", "silver", "crude", "breadth", "positive", "negative", "flat", "session"}
        _EN -= set(HINGLISH) | {"hai", "par", "me", "ki", "ka", "ke", "ko", "se", "to", "the", "ho", "ye", "wo",
                                "aur", "bhi", "na", "raha", "rahi", "taraf", "saaf", "tab", "bas", "kal", "aaj",
                                "kam", "jab", "abhi", "agar", "lekin", "kar", "sab"}
    return _EN


def to_devanagari_speech(text: str) -> str:      # noqa: F811  (replaces the dictionary-only version)
    en = _english()

    def rep(m):
        w = m.group(0)
        d = HI_DEV.get(w.lower())
        if d:
            return d
        if w.isupper() and len(w) <= 6:          # acronyms: RSI, VWAP, HDFC
            return w
        before = text[max(0, m.start() - 2):m.start()]
        sentence_start = m.start() == 0 or before.strip() in (".", "?", "!", "।") or before.endswith("\n")
        if w[0].isupper() and (not sentence_start or w.lower() not in HINGLISH):
            return w                                 # names keep their spelling: Reliance, Titan, Asia
        lw = w.lower()
        if "-" in lw and all(part in en for part in lw.split("-") if part):
            return w                                 # long-term, year-on-year
        if re.search(r"(tion|sion|ment|ity|ness|ship|able|ible|ance|ence|ware|ology|graph|ism|ist|ive|ful|less)s?$", lw):
            return w                                 # English by its ending, even when the word list lacks it (cybersecurity)
        if lw in en or (lw.endswith("s") and lw[:-1] in en) or (lw.endswith("es") and lw[:-2] in en) \
                or (lw.endswith("ed") and (lw[:-2] in en or lw[:-1] in en)) \
                or (lw.endswith("ing") and (lw[:-3] in en or lw[:-3] + "e" in en)) \
                or (lw.endswith("ly") and lw[:-2] in en) or (lw.endswith("ies") and lw[:-3] + "y" in en):
            return w
        return translit(w)
    # ⟦…⟧ marks words quoted as they are (an English headline): the Hindi voice reads them in Latin letters
    parts = re.split(r"⟦(.*?)⟧", text)
    whole, text_ = text, []
    for k, part in enumerate(parts):
        if k % 2:
            text_.append(part)
        else:
            text = part
            text_.append(re.sub(r"[A-Za-z][A-Za-z\-]*", rep, part))
    return "".join(text_) if len(parts) > 1 else re.sub(r"[A-Za-z][A-Za-z\-]*", rep, whole)


# everyday words the AI uses, whose Roman spelling loses a long vowel
HI_DEV.update({k: v for k, v in (p.split("=") for p in """hi=ही chahte=चाहते chahta=चाहता chahti=चाहती padta=पड़ता padti=पड़ती padte=पड़ते jaaye=जाए jaye=जाए
jaayein=जाएँ batao=बताओ bataya=बताया lakh=लाख jyada=ज़्यादा zyaada=ज़्यादा sawal=सवाल paisa=पैसा paise=पैसे jaise=जैसे aisa=ऐसा aisi=ऐसी waisa=वैसा
samjhein=समझें samjhte=समझते samajhna=समझना maan=मान maano=मानो jaanta=जानता jaante=जानते nikala=निकाला nikaal=निकाल nikalta=निकलता lagate=लगाते
lagaya=लगाया daala=डाला daalta=डालता kheencha=खींचा kheench=खींच sambhala=संभाला sambhal=संभल ghar=घर dukaan=दुकान dukan=दुकान sabzi=सब्ज़ी mandi=मंडी
company=कंपनी asar=असर bikwaal=बिकवाल bech=बेच kharid=ख़रीद rahega=रहेगा rahegi=रहेगी hoge=होंगे honge=होंगे hota=होता hote=होते isse=इससे
jisse=जिससे kisi=किसी kisne=किसने jisne=जिसने unki=उनकी inki=इनकी inke=इनके unke=उनके apne=अपने apni=अपनी andaza=अंदाज़ा mera=मेरा meri=मेरी mere=मेरे
report=report mutabik=मुताबिक wajahen=वजहें wajahein=वजहें kaaran=कारण karan=कारण pichhle=पिछले chauthe=चौथे lagatar=लगातार lagataar=लगातार seedha=सीधा
hamara=हमारा hamare=हमारे aapne=आपने dikhata=दिखाता dikhate=दिखाते batata=बताता batate=बताते bani=बनी bane=बने tooti=टूटी toote=टूटे tootega=टूटेगा
sunte=सुनते dekhna=देखना dekhni=देखनी rakhna=रखना rakhni=रखनी lena=लेना deta=देता jaana=जाना aana=आना gaye=गए lagi=लगी lage=लगे""".split())})
