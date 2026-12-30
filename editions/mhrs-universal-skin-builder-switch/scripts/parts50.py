"""Conservative V5 source-bone classification for fitted physical parts.

This labels only weighted, non-anchor bones attached to the expected static
target.  The target is a gate, not evidence by itself; semantic source names
or a small source-name grammar are required as independent evidence.
"""
import re
import unicodedata


_TARGET = {"hair": "Head_00", "skirt": "Waist_00", "breast": "Spine_01"}

# Explicit human/face/body names must never become simulated accessories just
# because their target happens to be a suitable static mount.
_HUMAN = re.compile(
    r"(?:^|[^a-z])(?:eye|eyelid|brow|眉|目|瞳|mouth|lip|嘴|舌|tongue|"
    r"jaw|face|cheek|nose|鼻|teeth|牙|head|hips?|下半身|腰|pelvis)(?:$|[^a-z])",
    re.I,
)
_CONTROLLER = re.compile(r"(?:ctrl|control|操作|コントロール|全ての親|センター)", re.I)
_DECOR = re.compile(
    r"(?:accessor|ornament|jewel|jewelry|earring|髪飾|髮飾|饰品|飾り|"
    r"ribbon|リボン|帽子|hat|髪留|髮留|飾|饰|装飾|xiongshi|cefashi|qunhua|发光|发带|发夹|发卡|胸针|胸带|胸甲|护胸|胸口|胸骨|发射|chair|hairpin|hairclip|hairband)", re.I
)


def _norm(value):
    return unicodedata.normalize("NFKC", value or "").casefold()


def _evidence(row):
    """Classify from the source name and tightly scoped source-name families."""
    name = _norm(row.get("name"))
    text = name

    if _HUMAN.search(text) or _CONTROLLER.search(text) or _DECOR.search(text):
        return None

    hair = bool(re.search(
        r"hair|髪|髮|发|發|かみ|後髪|前髪|もみあげ|cefa|suifa|houfa", text
    ))
    skirt = bool(re.search(r"skirt|スカート|裙|裙片|qun(?:\s*pian)?", text))
    breast = bool(re.search(r"breast|bust|胸|乳房", text))

    # Obfuscated PMX names seen in the four fixtures. Their grammatical
    # pattern is source-side evidence; do not rely on the often wrong en_name.
    # qz_* is the consistent ring/grid family used for skirt segments.
    skirt = skirt or bool(re.fullmatch(r"qz_\d+_\d+", name))

    # Some sources use hf_N_M for hair despite an erroneous
    # English alias "Skirt_N_M". Restrict this exception to its real mount.
    hair = hair or bool(re.fullmatch(r"hf_\d+_\d+", name))
    # Retain the narrow DJ strand grammar; anchors and target gates still apply.
    hair = hair or bool(re.match(r'dj_(?:bobb?|mae|moni|side)(?:_|$)',name))
    breast = breast or bool(re.match(r'dj_mune(?:_|$)',name))

    found = [part for part, yes in (("hair", hair), ("skirt", skirt), ("breast", breast)) if yes]
    return found[0] if len(found) == 1 else None


def classify(rows):
    """Map eligible source-bone indices to hair, skirt, or breast.

    Invalid or incomplete rows are ignored. ``index`` is the source index
    (falling back to list position only when absent); duplicate indices are
    ignored rather than allowing order-dependent classification.
    """
    if not isinstance(rows, list):
        raise TypeError("rows must be a list of dicts")
    out = {}
    seen = set()
    for pos, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        index = row.get("index", pos)
        if type(index) is not int or index < 0 or index in seen:
            continue
        seen.add(index)
        if row.get("anchor") is True or row.get("weighted_vertices", 0) <= 0:
            continue
        # Existing mapping diagnostics sometimes flag controllers separately.
        if _norm(row.get("match")) == "control":
            continue
        part = _evidence(row)
        if part and row.get("target") == _TARGET[part]:
            out[index] = part
    return out
