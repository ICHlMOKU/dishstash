"""Which language a recipe is written in, without asking an AI: by its letters, or by the small words every text has.

Only for what to offer ("Deutsch | English" above the ingredients), so it says nothing ("") when it isn't sure.
"""

from __future__ import annotations

import json
import re
from collections import Counter

# words that are common in recipes and mean nothing, or something else, in the other languages here
_SMALL = {
    "en": "the and with of in for until to into from is it or your over then add mix cup cups tbsp tsp minutes heat salt pepper chopped oil",
    "de": "und der die das mit ein eine einen in den dem auf für bis nach zum zur aus von oder dann etwa lassen geben minuten salz pfeffer el tl öl gehackt",
    "es": "el la los las con y una un de en por hasta que para se al del cucharada cucharadas minutos sal pimienta aceite añadir picado",
    "fr": "le la les des et avec un une du dans pour jusqu à au aux sur pendant puis cuillère minutes sel poivre huile ajouter haché",
    "it": "il lo gli le con e di una un per fino in della del nel al dei poi cucchiaio cucchiai minuti sale pepe olio aggiungere tritato",
    "pt": "o os as com e uma um de em por até que para ao do da no na colher colheres minutos sal pimenta azeite óleo adicione picado",
    "nl": "de het een en met van in op tot voor door naar uit bij eetlepel eetlepels el tl theelepel minuten zout peper olie toevoegen gehakt",
    "tr": "ve bir ile için kadar sonra üzerine içine yemek kaşığı çay dakika tuz karabiber yağ ekleyin su bardağı adet",
    "vi": "và cho vào với của một trong đến khi các là để muỗng phút muối tiêu dầu nước thêm",
    "id": "dan dengan di ke yang hingga sampai untuk dari sendok makan teh menit garam merica minyak tambahkan secukupnya",
}
_WORDS = {code: frozenset(words.split()) for code, words in _SMALL.items()}
_SCRIPTS = (
    ("ja", re.compile(r"[\u3040-\u30ff]")), ("ko", re.compile(r"[\uac00-\ud7af]")), ("zh", re.compile(r"[\u4e00-\u9fff]")),
    ("hi", re.compile(r"[\u0900-\u097f]")), ("ru", re.compile(r"[\u0400-\u04ff]")), ("ar", re.compile(r"[\u0600-\u06ff]")),
)
_LATIN = re.compile(r"[a-zà-žığşạ-ỹđ]", re.I)


def guess(text: str) -> str:
    """"de", "fa"…, one of translate.LANGUAGES, or ""."""
    text = text[:20000]
    latin = len(_LATIN.findall(text))
    for code, letters in _SCRIPTS:
        found = len(letters.findall(text))
        # one of these says a whole syllable or word, so few are a lot; Japanese has Chinese characters too
        if found and found * (3 if code in ("ja", "ko", "zh") else 1) > latin:
            if code != "ar":
                return code
            if re.search("[ٹڈڑےں]", text):
                return "ur"
            return "fa" if re.search("[پچژگکی]", text) else "ar"
    words = Counter(re.findall(r"[^\W\d_]+", text.lower()))
    scores = sorted(((sum(words[word] for word in known), code) for code, known in _WORDS.items()), reverse=True)
    (best, code), (second, _) = scores[0], scores[1]
    # sure: enough of them, and clearly more than of any other
    return code if best >= 4 and best >= second * 1.35 else ""


def of(row) -> str:
    """The language of a recipe as it was saved."""
    lines = [line.get("text", "") for column in ("ingredients", "steps") for line in json.loads(row[column] or "[]") if isinstance(line, dict)]
    return guess("\n".join([row["title"] or "", row["description"] or "", *lines, row["notes"] or ""]))
