"""Provider ownership and human-facing vehicle names for the China launch calendar.

GCAT's Agency is the lead service operator; LL2 supplies launch_service_provider.
Do not substitute the manufacturer's ownership for the operator's.
"""
import hashlib
import re
import unicodedata


def clean(value):
    return unicodedata.normalize("NFKC", str(value or "").strip())


def key(value):
    return "".join(ch for ch in clean(value).casefold() if ch.isalnum())


def unknown_id(prefix, label):
    return prefix + "-" + hashlib.sha256(key(label).encode("utf-8")).hexdigest()[:16]


# The first column is a durable key. GCAT codes use the catalog's organization table.
COMPANY_ROWS = [
    ("casc", "中国航天科技集团", "state", ["CASC", "China Aerospace Science and Technology Corporation", "China Aerospace Science and Technology Group", "中国航天科技集团有限公司"]),
    ("calt", "中国运载火箭技术研究院", "state", ["CALT", "China Academy of Launch Vehicle Technology", "中国运载火箭技术研究院（航天一院）"]),
    ("sast", "上海航天技术研究院", "state", ["SAST", "Shanghai Academy of Spaceflight Technology", "Shanghai Academy of Space Flight Technology"]),
    ("cas-commercial", "中国航天科技集团商业火箭有限公司", "state", ["ZHSH", "CASC Commercial Rocket", "CASC Commercial Rocket Co., Ltd."]),
    ("cgwic", "中国长城工业集团", "state", ["CGWIC", "China Great Wall Industry Corporation", "中国长城工业集团有限公司"]),
    ("china-rocket", "中国长征火箭有限公司", "state", ["CZHJ", "China Rocket", "China Rocket Co. Ltd.", "China Long March Rocket Co. Ltd.", "中国火箭公司"]),
    ("casic", "中国航天科工集团", "state", ["CASIC", "China Aerospace Science and Industry Corporation", "中国航天科工集团有限公司"]),
    ("casic4a", "中国航天科工集团第四研究院", "state", ["CASIC4A", "CASIC 4th Academy", "China Aerospace Sanjiang Group", "中国航天三江集团有限公司"]),
    ("expace", "航天科工火箭技术有限公司", "state", ["EXPACE", "ExPace Technology Corporation", "ExPace Technology", "科工火箭"]),
    ("pla2ac", "原第二炮兵（历史机构）", "state", ["PLA2AC", "PLA Second Artillery Corps"]),
    ("aerospace-ministry", "原航空航天工业部", "state", ["Ministry of Aerospace Industry", "Ministry of Aerospace Industry of China"]),
    ("mmb7", "原第七机械工业部", "state", ["Seventh Ministry of Machine Building", "Seventh Ministry of Machine Building Industry"]),
    ("cac", "原中国航天工业总公司", "state", ["China Aerospace Corporation", "China Aerospace Industry Corporation"]),
    ("cnsa", "国家航天局", "state", ["CNSA", "China National Space Administration"]),
    ("cas", "中国科学院", "state", ["Chinese Academy of Sciences", "中国科学院"]),
    ("landspace", "蓝箭航天", "private", ["LANDSP", "LandSpace", "LandSpace Technology", "蓝箭航天空间科技股份有限公司"]),
    ("onespace", "零壹空间", "private", ["LYK", "OneSpace", "OneSpace Technology"]),
    ("ispace-cn", "星际荣耀", "private", ["XJRY", "i-Space", "Interstellar Glory", "Beijing Interstellar Glory Space Technology Ltd."]),
    ("galactic-energy", "星河动力", "private", ["XIDO", "Galactic Energy", "Galactic Energy Space", "星河动力航天"]),
    ("cas-space", "中科宇航", "private", ["ZKYT", "CAS Space", "CAS Space Exploration Technology", "中科宇航技术股份有限公司"]),
    ("space-pioneer", "天兵科技", "private", ["TIANB", "Space Pioneer", "Beijing Tianbing Technology", "北京天兵科技有限公司"]),
    ("orienspace", "东方空间", "private", ["DFK", "Orienspace", "Orienspace Technology"]),
    ("deep-blue", "深蓝航天", "private", ["Deep Blue Aerospace", "DBA Space", "江苏深蓝航天有限公司"]),
]


COMPANIES = {}
for company_id, company_name, sector, aliases in COMPANY_ROWS:
    for alias in [company_name, *aliases]:
        COMPANIES[key(alias)] = (company_id, company_name, sector)


def company_for(provider):
    name = clean(provider)
    info = COMPANIES.get(key(name))
    if info:
        return info
    if not name:
        return "unknown", "机构未注明", "unknown"
    return unknown_id("agency", name), name, "unknown"


NUMBERS = ("零", "一", "二", "三", "四", "五", "六", "七", "八", "九", "十", "十一", "十二")
CN_LONG_MARCH = {
    1: {"D": "丁"}, 2: {"A": "甲", "C": "丙", "D": "丁"}, 3: {"A": "甲", "B": "乙", "C": "丙"},
    4: {"A": "甲", "B": "乙", "C": "丙"}, 6: {"A": "甲", "C": "丙"}, 7: {"A": "甲"},
    8: {"A": "甲"}, 10: {"A": "甲", "B": "乙"}, 12: {"A": "甲", "B": "乙"},
}
CN_LETTER = str.maketrans({"甲": "A", "乙": "B", "丙": "C", "丁": "D"})
LM_RE = re.compile(r"^(?:long\s*march|chang\s*zheng|cz|lm|长征)[\s-]*(\d{1,2}|[一二三四五六七八九十]+)[号號]?(.*)$", re.I)
# Only remove explicit upper stages. In particular /E and /G designate vehicle variants.
UPPER_STAGE = re.compile(r"(?:\s*[/+]\s*|\s+)(?:YZ[\s-]*\d[A-Z]?|YUAN[\s-]*ZHENG[\s-]*\d[A-Z]?|远征[一二三四五六七八九十\d]+号?[甲乙丙丁A-Z]?|SD|SM|SMA|FP)$", re.I)


def long_march(vehicle):
    m = LM_RE.fullmatch(vehicle)
    if not m:
        return None
    numeral, suffix = m.groups()
    if numeral.isdecimal():
        number = int(numeral)
    elif numeral in NUMBERS:
        number = NUMBERS.index(numeral)
    else:
        return None
    if not 1 <= number < len(NUMBERS):
        return None
    family = "长征" + NUMBERS[number] + "号"
    suffix = UPPER_STAGE.sub("", suffix).strip().upper().translate(CN_LETTER)
    suffix = re.sub(r"\s+", " ", suffix)
    if not suffix:
        return "cz-" + str(number), family + "（基本型）", family
    suffix = suffix.lstrip("- ")
    # Handle suffixes observed in the catalogs before preserving an unfamiliar suffix verbatim.
    letter = suffix[:1]
    tail = suffix[1:]
    display = CN_LONG_MARCH.get(number, {}).get(letter, letter) + tail
    if suffix == "(CORE ONLY)":
        display = "（无助推器构型）"
    model_id = "cz-" + str(number) + "-" + re.sub(r"[^a-z0-9]+", "-", suffix.lower()).strip("-")
    if not model_id[-1].isalnum():
        model_id = unknown_id("cz-" + str(number), suffix)
    return model_id, family + display, family


# Matcher prefixes exclude flight names; aliases include common catalog romanizations.
SERIES = [
    ("zhuque", "朱雀", ("Zhuque", "ZQ", "朱雀")),
    ("ceres", "谷神星", ("Ceres", "Gushenxing", "谷神星")),
    ("pallas", "智神星", ("Pallas", "Zhishenxing", "智神星")),
    ("hyperbola", "双曲线", ("Hyperbola", "Shuang Quxian", "Shuangquxian", "SQX", "双曲线")),
    ("kinetica", "力箭", ("Kinetica", "Lijian", "Lijian Y", "ZK", "力箭")),
    ("tianlong", "天龙", ("Tianlong", "Tian Long", "天龙")),
    ("gravity", "引力", ("Gravity", "Yinli", "引力")),
    ("smart-dragon", "捷龙", ("Smart Dragon", "Jielong", "Jie Long", "捷龙")),
    ("kuaizhou", "快舟", ("Kuaizhou", "Kuai Zhou", "KZ", "快舟")),
    ("kaituozhe", "开拓者", ("Kaituozhe", "Kai Tuo Zhe", "KT", "开拓者")),
    ("fengbao", "风暴", ("Feng Bao", "Fengbao", "FB", "风暴")),
    ("nebula", "星云", ("Nebula", "Xingyun", "星云")),
]
SERIES_PREFIX = [
    (key(alias), model_id, name) for model_id, name, aliases in SERIES for alias in aliases
]
SERIES_PREFIX.sort(key=lambda item: len(item[0]), reverse=True)


def vehicle_for(vehicle):
    vehicle = clean(vehicle)
    if not vehicle:
        return "unknown", "型号未注明", "型号未注明"
    lm = long_march(vehicle)
    if lm:
        return lm
    compact = key(vehicle)
    if compact == "osm1":
        return "os-m1", "OS-M1", "OS-M系列"
    if compact in {"change", "嫦娥"}:
        return "change", "嫦娥", "嫦娥系列"
    for prefix, series_id, name in SERIES_PREFIX:
        if not compact.startswith(prefix):
            continue
        rest = compact[len(prefix):]
        family = name + "系列"
        if not rest:
            return series_id + "-unspecified", name + "（原始记录未列子型）", family
        for index, cn in sorted(enumerate(NUMBERS[1:], 1), key=lambda item: -len(item[1])):
            if rest.startswith(cn):
                rest = str(index) + rest[len(cn):].removeprefix("号")
                break
        m = re.fullmatch(r"(\d+)([a-z甲乙丙丁]?)(?:block(\d+))?", rest)
        if not m:
            continue
        number = int(m[1])
        numeral = NUMBERS[number] if 0 < number < len(NUMBERS) else str(number)
        letter = m[2].upper().translate(CN_LETTER)
        if series_id == "kuaizhou" and letter == "A":
            variant = "甲"
        else:
            variant = letter
        block = f" Block {m[3]}" if m[3] else ""
        model_label = f"{name}{numeral}号{variant}{block}"
        model_id = series_id + "-" + str(number) + letter.lower() + ("-block" + m[3] if m[3] else "")
        return model_id, model_label, family
    return unknown_id("model", vehicle), vehicle, "未归类火箭"


def classify(provider, vehicle):
    company_id, cname, sector = company_for(provider)
    model_id, variant_name, family = vehicle_for(vehicle)
    return company_id, {"name": cname, "sector": sector}, model_id, {"name": variant_name, "family": family}


def classify_gcat(provider, vehicle):
    # Compound GCAT Agency codes are lead operator / partner, not two launches.
    return classify(clean(provider).split("/", 1)[0], vehicle)


def classify_ll2(row):
    provider = row.get("launch_service_provider") or {}
    config = (row.get("rocket") or {}).get("configuration") or {}
    name = config.get("full_name") or config.get("name")
    if not name and "|" in (row.get("name") or ""):
        name = row["name"].split("|", 1)[0]
    result = classify(provider.get("name") or provider.get("abbrev"), name)
    if result[3]["family"] in {"型号未注明", "未归类火箭"}:
        # LL2 may retain a known family after introducing a previously unseen configuration.
        # Never put all numbered Long March families under the generic "Long March".
        families = config.get("families") or []
        if isinstance(families, list):
            for candidate in reversed(families):
                if not isinstance(candidate, dict):
                    continue
                family = vehicle_for(candidate.get("name"))[2]
                if family not in {"型号未注明", "未归类火箭"}:
                    model_id = unknown_id("model", family + " " + clean(name))
                    return result[0], result[1], model_id, {"name": result[3]["name"], "family": family}
    return result

