"""Romanized Tenglish-to-Telugu-script TTS adapter so Telugu voices pronounce Tenglish naturally."""

from __future__ import annotations

import functools
import re
from pathlib import Path
from typing import Any

# Common conversational Romanized Telugu words mapped to Telugu Unicode script
# while keeping English technical terms (Python, JavaScript, HTML, CSS, API, etc.) untouched!
_TENGLISH_PHONETIC_MAP: dict[str, str] = {
    "namaskaram": "నమస్కారం",
    "swagatam": "స్వాగతం",
    "mama": "మామ",
    "maam": "మామ్",
    "bhayya": "భయ్యా",
    "ippudu": "ఇప్పుడు",
    "ipudu": "ఇప్పుడు",
    "manam": "మనం",
    "nenu": "నేను",
    "nuvvu": "నువ్వు",
    "meeru": "మీరు",
    "meeku": "మీకు",
    "miku": "మీకు",
    "naaku": "నాకు",
    "naku": "నాకు",
    "mana": "మన",
    "nee": "నీ",
    "mee": "మీ",
    "meelo": "మీలో",
    "meekoka": "మీకొక",
    "meeko": "మీకో",
    "eeroju": "ఈరోజు",
    "iroju": "ఈరోజు",
    "roju": "రోజు",
    "raju": "రాజు",
    "ela": "ఎలా",
    "yela": "ఎలా",
    "ila": "ఇలా",
    "endhuku": "ఎందుకు",
    "enduku": "ఎందుకు",
    "endhukante": "ఎందుకంటే",
    "endukante": "ఎందుకంటే",
    "enti": "ఏంటి",
    "entante": "ఏంటంటే",
    "ento": "ఏంటో",
    "ante": "అంటే",
    "ane": "అనే",
    "avi": "అవి",
    "idhi": "ఇది",
    "idi": "ఇది",
    "adhi": "అది",
    "adi": "అది",
    "ade": "అదే",
    "ide": "ఇదే",
    "ikada": "ఇక్కడ",
    "ikkada": "ఇక్కడ",
    "akkada": "అక్కడ",
    "kuda": "కూడా",
    "kooda": "కూడా",
    "kani": "కానీ",
    "kaani": "కానీ",
    "kada": "కదా",
    "kadha": "కదా",
    "undi": "ఉంది",
    "undhi": "ఉంది",
    "vundhi": "ఉంది",
    "untundi": "ఉంటుంది",
    "untundhi": "ఉంటుంది",
    "vuntundi": "ఉంటుంది",
    "untayi": "ఉంటాయి",
    "unna": "ఉన్న",
    "vunna": "ఉన్న",
    "unnam": "ఉన్నాం",
    "unnaru": "ఉన్నారు",
    "unnayi": "ఉన్నాయి",
    "avuthundi": "అవుతుంది",
    "avuthundhi": "అవుతుంది",
    "avthundi": "అవుతుంది",
    "avthundhi": "అవుతుంది",
    "avuthayi": "అవుతాయి",
    "avvadam": "అవ్వడం",
    "avvakunda": "అవ్వకుండా",
    "ayyela": "అయ్యేలా",
    "ayyaka": "అయ్యాక",
    "ayyindhi": "అయ్యింది",
    "ayindi": "అయ్యింది",
    "ayithe": "అయితే",
    "aithe": "అయితే",
    "ayipondi": "అయిపోండి",
    "vasthundi": "వస్తుంది",
    "vasthundhi": "వస్తుంది",
    "vastundi": "వస్తుంది",
    "vasthayi": "వస్తాయి",
    "vasthundho": "వస్తుందో",
    "vasthe": "వస్తే",
    "vellagane": "వెళ్ళగానే",
    "ragane": "రాగానే",
    "raadu": "రాదు",
    "ravachu": "రావచ్చు",
    "ravali": "రావాలి",
    "vachindhi": "వచ్చింది",
    "chuddham": "చూద్దాం",
    "chuddam": "చూద్దాం",
    "chudandi": "చూడండి",
    "chudochu": "చూడొచ్చు",
    "chudu": "చూడు",
    "chupistha": "చూపిస్తా",
    "chupisthadi": "చూపిస్తది",
    "chupisthundi": "చూపిస్తుంది",
    "chupisthundhi": "చూపిస్తుంది",
    "chusaru": "చూసారు",
    "chusthunnam": "చూస్తున్నాం",
    "chusthara": "చూస్తారా",
    "chusthu": "చూస్తూ",
    "chudakunda": "చూడకుండా",
    "cheddham": "చేద్దాం",
    "cheddam": "చేద్దాం",
    "chestham": "చేస్తాం",
    "chesthaam": "చేస్తాం",
    "chestharu": "చేస్తారు",
    "chestha": "చేస్తా",
    "chesthundhi": "చేస్తుంది",
    "chestundi": "చేస్తుంది",
    "chesthunnam": "చేస్తున్నాం",
    "chesthunnappudu": "చేస్తున్నప్పుడు",
    "cheyyali": "చేయాలి",
    "cheyyalo": "చేయాలో",
    "cheyali": "చేయాలి",
    "cheyadam": "చేయడం",
    "cheyagalige": "చేయగలిగే",
    "cheyamante": "చేయమంటే",
    "cheyagane": "చేయగానే",
    "cheyakunda": "చేయకుండా",
    "cheyalema": "చేయలేమా",
    "cheyochu": "చేయొచ్చు",
    "chesukondi": "చేసుకోండి",
    "chesthu": "చేస్తూ",
    "motham": "మొత్తం",
    "chesi": "చేసి",
    "chese": "చేసే",
    "chesedi": "చేసేది",
    "nerchukunnam": "నేర్చుకున్నాం",
    "nerchukundham": "నేర్చుకుందాం",
    "nerchukundam": "నేర్చుకుందాం",
    "nerchukondi": "నేర్చుకోండి",
    "nerchukovacha": "నేర్చుకోవచ్చా",
    "nerchukovachu": "నేర్చుకోవచ్చు",
    "nerchukovadaniki": "నేర్చుకోవడానికి",
    "nerchukovadam": "నేర్చుకోవడం",
    "telusukundham": "తెలుసుకుందాం",
    "telusukovali": "తెలుసుకోవాలి",
    "telusa": "తెలుసా",
    "telusthundhi": "తెలుస్తుంది",
    "telusthundi": "తెలుస్తుంది",
    "cheppu": "చెప్పు",
    "cheptha": "చెప్తా",
    "chepthanu": "చెప్తాను",
    "chepthunna": "చెప్తున్నా",
    "cheppali": "చెప్పాలి",
    "cheppanu": "చెప్పాను",
    "cheppandi": "చెప్పండి",
    "vinandi": "వినండి",
    "vinnanu": "విన్నాను",
    "vinipisthundi": "వినిపిస్తుంది",
    "kanipisthundi": "కనిపిస్తుంది",
    "kanipisthundhi": "కనిపిస్తుంది",
    "ardham": "అర్థం",
    "artham": "అర్థం",
    "ardhamavuthundi": "అర్థమవుతుంది",
    "ardhamavuthundhi": "అర్థమవుతుంది",
    "adugutharu": "అడుగుతారు",
    "rastharu": "రాస్తారు",
    "rasamu": "రాసాము",
    "rasina": "రాసిన",
    "rase": "రాసే",
    "rasi": "రాసి",
    "rasthe": "రాస్తే",
    "rayadam": "రాయడం",
    "nadipistaru": "నడిపిస్తారు",
    "pampi": "పంపి",
    "chadivi": "చదివి",
    "maradam": "మారడం",
    "migilipothundi": "మిగిలిపోతుంది",
    "migilipothundhi": "మిగిలిపోతుంది",
    "kadalaledu": "కదలలేదు",
    "kavalante": "కావాలంటే",
    "kavali": "కావాలి",
    "kaavali": "కావాలి",
    "vadathamo": "వాడతామో",
    "vaadutham": "వాడుతాం",
    "vaadatharu": "వాడతారు",
    "vaadandi": "వాడండి",
    "vaddu": "వద్దు",
    "vaddhu": "వద్దు",
    "ichedi": "ఇచ్చేది",
    "isthundhi": "ఇస్తుంది",
    "ivvadam": "ఇవ్వడం",
    "ivvandi": "ఇవ్వండి",
    "theesukondi": "తీసుకోండి",
    "theeskoni": "తీసుకొని",
    "pettandi": "పెట్టండి",
    "pettali": "పెట్టాలి",
    "petti": "పెట్టి",
    "matram": "మాత్రం",
    "matrame": "మాత్రమే",
    "okkate": "ఒక్కటే",
    "okate": "ఒకటే",
    "okka": "ఒక్క",
    "okkati": "ఒక్కటి",
    "oka": "ఒక",
    "okati": "ఒకటి",
    "rendu": "రెండు",
    "moodu": "మూడు",
    "naalugu": "నాలుగు",
    "aidhu": "ఐదు",
    "sunna": "సున్నా",
    "nijame": "నిజమే",
    "pranam": "ప్రాణం",
    "bhasha": "భాష",
    "roopam": "రూపం",
    "mukka": "ముక్క",
    "mandi": "మంది",
    "kondariki": "కొందరికి",
    "ventane": "వెంటనే",
    "asalu": "అసలు",
    "assalu": "అసలు",
    "asalaina": "అసలైన",
    "kaadhu": "కాదు",
    "kadu": "కాదు",
    "ipude": "ఇప్పుడే",
    "inka": "ఇంకా",
    "inkoka": "ఇంకొక",
    "inkokka": "ఇంకొక్క",
    "inkokati": "ఇంకొకటి",
    "inkem": "ఇంకేం",
    "em": "ఏం",
    "emi": "ఏమి",
    "anni": "అన్ని",
    "konchem": "కొంచెం",
    "chala": "చాలా",
    "chaala": "చాలా",
    "prathi": "ప్రతి",
    "kotha": "కొత్త",
    "paatha": "పాత",
    "pedda": "పెద్ద",
    "chinna": "చిన్న",
    "bagundhi": "బాగుంది",
    "baagundhi": "బాగుంది",
    "baaga": "బాగా",
    "baga": "బాగా",
    "chaalu": "చాలు",
    "chalu": "చాలు",
    "lekapothe": "లేకపోతే",
    "lekhapothe": "లేకపోతే",
    "lekunte": "లేకుంటే",
    "lekunda": "లేకుండా",
    "ledu": "లేదు",
    "ledhu": "లేదు",
    "leda": "లేదా",
    "mari": "మరి",
    "mariyu": "మరియు",
    "gurunchi": "గురించి",
    "gurinchi": "గురించి",
    "kosam": "కోసం",
    "dhanikosam": "దానికోసం",
    "dhani": "దాని",
    "daani": "దాని",
    "daaniki": "దానికి",
    "dhaniki": "దానికి",
    "deeni": "దీని",
    "deeniki": "దీనికి",
    "dheeniki": "దీనికి",
    "meedha": "మీద",
    "meeda": "మీద",
    "meedaki": "మీదకి",
    "kindha": "కింద",
    "kinda": "కింద",
    "kindaki": "కిందకి",
    "lopala": "లోపల",
    "bayata": "బయట",
    "paina": "పైన",
    "venakanundi": "వెనకనుండి",
    "nundi": "నుండి",
    "nunchi": "నుంచి",
    "varaku": "వరకు",
    "mundhu": "ముందు",
    "mundu": "ముందు",
    "munduku": "ముందుకు",
    "tarvatha": "తర్వాత",
    "tharvatha": "తర్వాత",
    "tarvata": "తర్వాత",
    "malli": "మళ్ళీ",
    "lo": "లో",
    "loki": "లోకి",
    "ni": "ని",
    "nu": "ను",
    "ki": "కి",
    "ku": "కు",
    "tho": "తో",
    "ga": "గా",
    "ani": "అని",
    "ee": "ఈ",
    "aa": "ఆ",
    "kabatti": "కాబట్టి",
    "valla": "వల్ల",
    "velladham": "వెళ్దాం",
    "veldam": "వెళ్దాం",
    "kaluddham": "కలుద్దాం",
    "kaluddam": "కలుద్దాం",
    "entha": "ఎంత",
    "andamga": "అందంగా",
    "sare": "సరే",
    "sariga": "సరిగ్గా",
    "vese": "వేసే",
    "laaga": "లాగా",
    "laga": "లాగా",
    "alage": "అలాగే",
    "ilaage": "ఇలాగే",
    "antaru": "అంటారు",
    "antam": "అంటాం",
    "evaraina": "ఎవరైనా",
    "evvaraina": "ఎవరైనా",
    "evaru": "ఎవరు",
    "follow": "ఫాలో",
}

_TECH_ENGLISH_WORDS: frozenset[str] = frozenset(
    {
        "javascript", "html", "css", "python", "java", "rust", "webassembly", "wasm",
        "chrome", "safari", "edge", "firefox", "browser", "browsers", "webpage", "website",
        "websites", "frontend", "backend", "fullstack", "react", "nodejs", "typescript",
        "api", "apis", "json", "dom", "async", "await", "decorator", "decorators",
        "closure", "closures", "coding", "programmer", "programming", "beginners",
        "beginner", "default", "native", "binary", "human", "readable", "instant",
        "output", "screen", "apps", "app", "amazon", "netflix", "swiggy", "google",
        "artificial", "intelligence", "models", "model", "banking", "systems", "system",
        "games", "game", "high", "speed", "mind", "blowing", "fact", "welcome",
        "previous", "courses", "course", "structure", "design", "journey", "start",
        "daily", "open", "direct", "language", "languages", "element", "elements",
        "touch", "question", "super", "percent", "yes", "no", "first", "best", "real",
        "power", "second", "imagine", "shopping", "add", "to", "cart", "click", "page",
        "reload", "count", "movie", "cursor", "silently", "trailer", "preview",
        "delivery", "partner", "street", "bike", "icon", "live", "move", "actions",
        "action", "coordinate", "solid", "life", "example", "modern", "car", "metal",
        "chassis", "wheels", "glossy", "paint", "leather", "seats", "interior",
        "lighting", "engine", "accelerator", "logic", "sensors", "steering", "control",
        "showroom", "road", "inch", "lifeless", "showpiece", "thinking", "capacity",
        "dynamic", "already", "compulsory", "next", "lesson", "depth", "miss", "sir",
        "zero", "one", "two", "three", "four", "five", "step", "by", "in", "on", "of",
        "and", "or", "for", "with", "the", "a", "an", "is", "are", "from", "our", "your",
        "everyone", "all", "ok", "okay", "clear", "common", "doubt", "doubts", "back",
        "support", "function", "functions", "variable", "variables", "console", "server",
        "servers", "database", "databases", "code", "hello", "world", "hi", "hey",
    }
)

_TELUGU_HOMOGRAPHS: frozenset[str] = frozenset(
    {
        "lo", "ni", "ki", "ku", "tho", "ga", "ani", "oka", "idi", "adi", "ade",
        "ela", "ila", "mari", "roju", "raju", "ee", "aa", "em", "emi", "ani",
        "mama", "me", "naku", "miku", "kada", "avi", "ane", "chese", "loki",
    }
)


@functools.lru_cache(maxsize=1)
def _english_lexicon() -> frozenset[str]:
    words = set(_TECH_ENGLISH_WORDS)
    dict_path = Path("/usr/share/dict/words")
    if dict_path.exists():
        try:
            for line in dict_path.read_text(encoding="utf-8", errors="ignore").splitlines():
                w = line.strip().lower()
                if w.isalpha() and len(w) >= 2:
                    words.add(w)
        except Exception:
            pass
    return frozenset(words - _TELUGU_HOMOGRAPHS)


_CONSONANTS: list[tuple[str, str]] = [
    ("ch", "చ"), ("th", "త"), ("dh", "ద"), ("bh", "భ"), ("ph", "ఫ"),
    ("kh", "ఖ"), ("gh", "ఘ"), ("jh", "ఝ"), ("sh", "శ"), ("k", "క"),
    ("g", "గ"), ("c", "చ"), ("j", "జ"), ("t", "ట"), ("d", "డ"),
    ("n", "న"), ("p", "ప"), ("f", "ఫ"), ("b", "బ"), ("m", "మ"),
    ("y", "య"), ("r", "ర"), ("l", "ల"), ("v", "వ"), ("w", "వ"),
    ("s", "స"), ("h", "హ"),
]
_VOWELS_INDEP: list[tuple[str, str]] = [
    ("aa", "ఆ"), ("ee", "ఈ"), ("oo", "ఊ"), ("ai", "ఐ"), ("au", "ఔ"),
    ("a", "అ"), ("i", "ఇ"), ("u", "ఉ"), ("e", "ఎ"), ("o", "ఒ"),
]
_VOWEL_MATRAS: list[tuple[str, str]] = [
    ("aa", "ా"), ("ee", "ీ"), ("oo", "ూ"), ("ai", "ై"), ("au", "ౌ"),
    ("a", ""), ("i", "ి"), ("u", "ు"), ("e", "ె"), ("o", "ొ"),
]


def _roman_telugu_to_script(word: str) -> str:
    """Fallback deterministic Romanized-Telugu syllable converter for unknown Telugu words."""
    s = word.lower()
    out: list[str] = []
    i = 0
    n = len(s)
    while i < n:
        matched_c = ""
        matched_c_len = 0
        for rom, tel in _CONSONANTS:
            if s.startswith(rom, i):
                matched_c = tel
                matched_c_len = len(rom)
                break
        if matched_c:
            i += matched_c_len
            # Geminated double consonant like 'tt', 'dd', 'nn'
            if (
                i < n
                and matched_c_len == 1
                and i + 1 <= n
                and s[i : i + 1] == s[i - 1 : i]
            ):
                out.append(matched_c + "్")
                continue
            matched_v = None
            matched_v_len = 0
            for vrom, vmatra in _VOWEL_MATRAS:
                if s.startswith(vrom, i):
                    matched_v = vmatra
                    matched_v_len = len(vrom)
                    break
            if matched_v is not None:
                i += matched_v_len
                out.append(matched_c + matched_v)
            else:
                out.append(matched_c if i >= n else matched_c + "్")
            continue

        matched_iv = ""
        matched_iv_len = 0
        for vrom, vtel in _VOWELS_INDEP:
            if s.startswith(vrom, i):
                matched_iv = vtel
                matched_iv_len = len(vrom)
                break
        if matched_iv:
            i += matched_iv_len
            out.append(matched_iv)
        else:
            out.append(s[i])
            i += 1
    return "".join(out)


def transliterate_tenglish_words(text: str) -> str:
    """Replace Romanized Telugu words with Telugu Unicode while keeping English words intact."""
    # Fix contextual Tenglish collisions & number+postposition patterns ("0 nunchi 1 ki" != 1 o'clock)
    updated = re.sub(r"\bpranam\s+pose\b", "ప్రాణం పోసే", text, flags=re.IGNORECASE)
    updated = re.sub(
        r"\b0\s+(nunchi|nundi|నుంచి|నుండి)\s+1\s+(ki|ku|కి|కు)\b",
        "zero నుంచి one కు",
        updated,
        flags=re.IGNORECASE,
    )
    updated = re.sub(
        r"\b1\s+(ki|ku|కి|కు)\b",
        "one కు",
        updated,
        flags=re.IGNORECASE,
    )

    eng_words = _english_lexicon()

    def _repl(match: re.Match[str]) -> str:
        word = match.group(0)
        low = word.lower()
        mapped = _TENGLISH_PHONETIC_MAP.get(low)
        if mapped:
            return mapped
        # Preserve ALL-CAPS acronyms/tokens (C, HTML, CSS, API), CamelCase (JavaScript), or known English words
        if word.isupper():
            return word
        if any(ch.isupper() for ch in word[1:]):
            return word
        if low in eng_words:
            return word
        # Unknown lowercase non-English word -> phonetic Telugu Unicode so TTS never reads it in American accent!
        return _roman_telugu_to_script(low)

    return re.sub(r"\b[A-Za-z]+\b", _repl, updated)


def prepare_tenglish_for_telugu_voice(text: str, llm: Any = None) -> str:
    """Convert Romanized Telugu words to natural Telugu script while protecting English tech terms."""
    if not text.strip():
        return text
    if re.search(r"[\u0c00-\u0c7f]", text):
        return text
    return transliterate_tenglish_words(text)
