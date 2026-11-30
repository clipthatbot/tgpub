#!/usr/bin/env python3
# Clip That! bot, infrlo build. Secrets come from environment variables.
# Guest mode, group replies, DM forwards, fake quotes, example button,
# video first-frame, admin /post panel, user list stored in a channel.
import asyncio, io, os, uuid, traceback, sys, re, copy, time, json, urllib.request
from PIL import Image, ImageDraw, ImageFont
from telethon import TelegramClient, events, functions, types, Button, errors

API_ID = int(os.environ["API_ID"])
API_HASH = os.environ["API_HASH"]
BOT_TOKEN = os.environ["BOT_TOKEN"]
SESSION_NAME = os.environ.get("SESSION_NAME", "clipthat_bot")
EMOJI_FONT_ENV = os.environ.get("EMOJI_FONT", "")
BOT_USERNAME = "clipthatbot"

ADMIN_ID = 6947430503
DB_CHANNEL = -1003982140981
DB_FILENAME = "db.json"
DB_STATE_FILE = os.path.join(os.getcwd(), "db_state.txt")

START_TEXT = (
    "<b>Clip That!</b> turns messages into photos.\n\n"
    "<b>Clip a message:</b> reply to the message with <code>@clipthatbot</code>.\n\n"
    "<b>Direct messages:</b> forward a message to me, or type your own text. "
    "If the sender hides their identity, I'll ask for their @username or ID.\n\n"
    "<b>Fake quote:</b> reply to any user with:\n"
    "<code>@clipthatbot f\nYour text\nBottom line</code>\n"
    "The first line is the text, the second is the bottom line.\n\n"
    "<i>Created by @r_FFR_r</i>"
)

CAPTION_TEXT = "Created using @clipthatbot"
CAPTION_ENTITIES = [
    types.MessageEntityItalic(offset=0, length=len(CAPTION_TEXT)),
    types.MessageEntityMention(offset=CAPTION_TEXT.index("@"), length=len("@clipthatbot")),
]

NO_REPLY_HEAD = "You should reply bro\n\n"
NO_REPLY_TAIL = "To remove message, simply delete the message you sended"
NO_REPLY_TEXT = NO_REPLY_HEAD + NO_REPLY_TAIL

DEBUG = True
BOT_ID = None
PENDING = {}
ADMIN_STATE = {}
DB_STATE = {"msg_id": None}
DB_LOCK = asyncio.Lock()

CANVAS_W = 1200
PADDING = 50
AVATAR_SIZE = 400
QUOTE_FONT_SIZE = 40
AUTHOR_FONT_SIZE = 32
LINE_SPACING = 0
DIMMING = 76
AUTHOR_PREFIX = "— "
TEXT_COLOR = (255, 255, 255)
UNKNOWN_BG = (28, 28, 32)
LINK_COLOR = (80, 220, 255)
CODE_COLOR = (229, 192, 123)
PRE_COLOR = (171, 178, 191)
PRE_BG = (40, 44, 52, 255)
QUOTE_BG = (255, 255, 255, 30)
QUOTE_STRIPE = (255, 255, 255, 255)
SPOIL_BG = (120, 120, 120, 51)
FALLBACK_AVATAR_USERNAME = "NekogramAPKs"
PROFILE_COLORS = [(255, 81, 106), (255, 136, 94), (142, 133, 238),
                  (83, 237, 151), (40, 201, 183), (84, 156, 252), (255, 124, 168)]
FALLBACK_CACHE = os.path.join(os.getcwd(), "quotify_fallback_avatar.jpg")
UA = {"User-Agent": "Mozilla/5.0"}

ENT_STYLE = {
    "MessageEntityBold": "b", "MessageEntityItalic": "i", "MessageEntityUnderline": "u",
    "MessageEntityStrike": "s", "MessageEntitySpoiler": "sp", "MessageEntityCode": "code",
    "MessageEntityPre": "pre", "MessageEntityTextUrl": "link", "MessageEntityUrl": "link",
    "MessageEntityMention": "link", "MessageEntityMentionName": "link",
    "MessageEntityHashtag": "link", "MessageEntityBotCommand": "link",
    "MessageEntityEmail": "link", "MessageEntityPhone": "link",
    "MessageEntityFormattedDate": "link", "MessageEntityBlockquote": "quote",
}


def dbg(tag, *parts):
    if DEBUG:
        print(f"[DBG {tag}] " + " ".join(str(p) for p in parts), flush=True)


def utf16len(s):
    return len(s.encode("utf-16-le")) // 2


def named_buf(data, name="clip.jpg"):
    b = io.BytesIO(data)
    b.name = name
    return b


# ---------- Fonts ----------
# main  : Hack Bold (same as Quotify+)
# math  : Noto Sans Math, for 𝚂𝚗𝚘𝚠𝚢-style letters
# fb    : DejaVu Sans, other symbols
# emoji : Noto Color Emoji, found locally (see EMOJI_FONT)
# cjk   : Noto Sans CJK, optional and large
# Any font that fails to download can be copied into ./fonts/ with the same name.
FONT_DIR = os.path.join(os.getcwd(), "fonts")
os.makedirs(FONT_DIR, exist_ok=True)
FONT_MAGIC = (b"\x00\x01\x00\x00", b"OTTO", b"ttcf", b"true")

FONT_SPECS = {
    "main": ("Hack-Bold.ttf", [
        "https://cdn.jsdelivr.net/gh/source-foundry/Hack@master/build/ttf/Hack-Bold.ttf",
        "https://github.com/source-foundry/Hack/raw/master/build/ttf/Hack-Bold.ttf",
    ], ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]),
    "math": ("NotoSansMath-Regular.ttf", [
        "https://cdn.jsdelivr.net/gh/notofonts/notofonts.github.io@main/fonts/NotoSansMath/hinted/ttf/NotoSansMath-Regular.ttf",
    ], ["/usr/share/fonts/truetype/noto/NotoSansMath-Regular.ttf"]),
    "fb": ("DejaVuSans.ttf", [
        "https://cdn.jsdelivr.net/npm/dejavu-fonts-ttf@2.37.3/ttf/DejaVuSans.ttf",
        "https://github.com/dejavu-fonts/dejavu-fonts/raw/master/ttf/DejaVuSans.ttf",
    ], ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]),
    "cjk": ("NotoSansCJK-Regular.ttc", [
        "https://cdn.jsdelivr.net/gh/notofonts/noto-cjk@main/Sans/OTC/NotoSansCJK-Regular.ttc",
    ], ["/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"]),
}

EMOJI_SYSTEM_PATHS = [
    "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf",
    "/usr/share/fonts/noto/NotoColorEmoji.ttf",
    "/system/fonts/NotoColorEmoji.ttf",
]


def resolve_font(key):
    name, urls, sys_paths = FONT_SPECS[key]
    local = os.path.join(FONT_DIR, name)
    if os.path.exists(local) and os.path.getsize(local) > 1000:
        dbg("FONT", key, "cached", local)
        return local
    for url in urls:
        try:
            data = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120).read()
            if len(data) > 1000 and data[:4] in FONT_MAGIC:
                with open(local, "wb") as f:
                    f.write(data)
                dbg("FONT", key, "downloaded", len(data), "bytes")
                return local
            dbg("FONT", key, "not a font file from", url)
        except Exception as e:
            dbg("FONT", key, "failed:", type(e).__name__, e)
    for p in sys_paths:
        if os.path.exists(p):
            dbg("FONT", key, "using system font", p)
            return p
    dbg("FONT", key, f"MISSING. Put the file at {local}")
    return None


def resolve_emoji_font():
    candidates = []
    if EMOJI_FONT_ENV:
        candidates.append(EMOJI_FONT_ENV)
    candidates.append(os.path.join(FONT_DIR, "NotoColorEmoji.ttf"))
    candidates += EMOJI_SYSTEM_PATHS
    for p in candidates:
        if os.path.exists(p) and os.path.getsize(p) > 1000:
            dbg("FONT", "emoji using", p)
            return p
    dbg("FONT", "emoji MISSING. Set EMOJI_FONT or upload NotoColorEmoji.ttf to ./fonts/")
    return None


FONT_PATHS = {k: resolve_font(k) for k in FONT_SPECS}
FONT_PATHS["emoji"] = resolve_emoji_font()

EMOJI_FONT_NATIVE = None
if FONT_PATHS.get("emoji"):
    try:
        EMOJI_FONT_NATIVE = ImageFont.truetype(FONT_PATHS["emoji"], 109)
    except Exception as e:
        dbg("FONT", "emoji font could not load:", type(e).__name__, e)

_FONT_CACHE = {}


def get_font(kind, size):
    key = (kind, size)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    path = FONT_PATHS.get(kind)
    if not path:
        path = FONT_PATHS.get("fb") if kind in ("math", "cjk") else FONT_PATHS.get("main")
    if not path:
        path = FONT_PATHS.get("main") or FONT_PATHS.get("fb")
    try:
        f = ImageFont.truetype(path, size) if path else ImageFont.load_default(size=size)
    except Exception:
        f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def char_kind(ch):
    o = ord(ch)
    if 0x1D400 <= o <= 0x1D7FF:
        return "math"
    if o < 0x0500 or 0x2000 <= o <= 0x206F or o == 0x20AC:
        return "main"
    if 0x2E80 <= o <= 0x9FFF or 0xAC00 <= o <= 0xD7AF or 0x3000 <= o <= 0x30FF or 0xFF00 <= o <= 0xFFEF:
        return "cjk"
    return "fb"


# ---------- Emoji ----------
EMOJI_RE = re.compile(
    r"[\U0001F1E6-\U0001F1FF]{2}"
    r"|[0-9#*]\uFE0F?\u20E3"
    r"|(?:(?:[\u2600-\u27BF\u2300-\u23FF\u2B00-\u2BFF\u2934\u2935\u3030\u303D\u3297\u3299\u203C\u2049\u24C2\u25AA-\u25FE]"
    r"|[\U0001F000-\U0001FAFF])"
    r"[\uFE0F\U0001F3FB-\U0001F3FF]*"
    r"(?:\u200D(?:[\u2600-\u27BF\u2300-\u23FF\u2B00-\u2BFF]|[\U0001F000-\U0001FAFF])[\uFE0F\U0001F3FB-\U0001F3FF]*)*)"
)
EMOJI_CACHE = {}


def emoji_h(size):
    return max(1, int(size * 1.15))


def emoji_image(text, h):
    key = (text, h)
    if key in EMOJI_CACHE:
        return EMOJI_CACHE[key]
    img = None
    if EMOJI_FONT_NATIVE is not None:
        try:
            base = Image.new("RGBA", (400, 400), (0, 0, 0, 0))
            ImageDraw.Draw(base).text((40, 40), text, font=EMOJI_FONT_NATIVE, embedded_color=True)
            box = base.getbbox()
            if box:
                crop = base.crop(box)
                nw = max(1, int(crop.width * h / crop.height))
                img = crop.resize((nw, h), Image.LANCZOS)
        except Exception as e:
            dbg("EMOJI", f"render {text!r} failed: {type(e).__name__}: {e}")
    EMOJI_CACHE[key] = img
    return img


def emoji_adv(text, size):
    img = emoji_image(text, emoji_h(size))
    if img is not None:
        return img.width + 2
    return get_font("fb", size).getlength(text)


# ---------- Telegram formatting ----------
def styled_chars(text, entities):
    n = utf16len(text)
    flags = [set() for _ in range(n + 1)]
    for e in entities or []:
        kind = ENT_STYLE.get(type(e).__name__)
        if not kind:
            continue
        for i in range(e.offset, min(e.offset + e.length, n)):
            flags[i].add(kind)
            if kind == "pre":
                flags[i].add("code")
    out, pos = [], 0
    for ch in text:
        out.append((ch, set(flags[pos]) if pos < n else set()))
        pos += 2 if ord(ch) > 0xFFFF else 1
    return out


def units_of(par):
    s = "".join(c for c, _ in par)
    emo = {m.start(): m.end() for m in EMOJI_RE.finditer(s)}
    units = []
    i = 0
    while i < len(s):
        if i in emo:
            e = emo[i]
            fl = set().union(*[par[k][1] for k in range(i, e)])
            units.append({"t": s[i:e], "f": fl, "k": "emoji"})
            i = e
        else:
            units.append({"t": s[i], "f": set(par[i][1]), "k": char_kind(s[i])})
            i += 1
    return units


def make_paragraphs(text, entities):
    paras, par = [], []
    for ch, fl in styled_chars(text or "", entities):
        if ch == "\n":
            paras.append(units_of(par))
            par = []
        else:
            par.append((ch, fl))
    paras.append(units_of(par))
    return paras


def unit_width(u, size):
    if u["k"] == "emoji":
        return emoji_adv(u["t"], size)
    kind = u["k"] if u["k"] in ("main", "math", "fb", "cjk") else "fb"
    w = get_font(kind, size).getlength(u["t"])
    if "b" in u["f"]:
        w += 1
    return w


def units_width(units, size):
    return sum(unit_width(u, size) for u in units)


def wrap_units(units, size, width):
    if not units:
        return [[]]
    tokens, cur = [], []
    for u in units:
        if u["t"] == " ":
            if cur:
                tokens.append(cur)
                cur = []
            tokens.append([u])
        else:
            cur.append(u)
    if cur:
        tokens.append(cur)

    lines, line, lw = [], [], 0
    for tok in tokens:
        is_space = tok[0]["t"] == " "
        tw = units_width(tok, size)
        if not is_space and tw > width:
            for u in tok:
                w = unit_width(u, size)
                if line and lw + w > width:
                    lines.append(line)
                    line, lw = [], 0
                line.append(u)
                lw += w
            continue
        if line and lw + tw > width:
            lines.append(line)
            line, lw = [], 0
            if is_space:
                continue
        if is_space and not line:
            continue
        line = line + tok
        lw += tw
    if line or not lines:
        lines.append(line)
    for l in lines:
        while l and l[-1]["t"] == " ":
            l.pop()
    return lines


def layout_message(text, entities, size, max_w, line_h):
    lines = []
    for par in make_paragraphs(text, entities):
        block = None
        for u in par:
            if "quote" in u["f"]:
                block = "quote"
                break
            if "pre" in u["f"]:
                block = "pre"
                break
        pad = int(line_h * 0.8)
        w = max_w - (pad if block else 0)
        for seg in wrap_units(par, size, w):
            lines.append((seg, block))
    return lines


def line_height(font):
    d = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    bb = d.textbbox((0, 0), "My", font=font)
    return bb[3] - bb[1]


def line_metric(size):
    return max(line_height(get_font("main", size)), emoji_h(size))


def block_height(lines, line_h):
    n = len(lines)
    return n * line_h + max(0, n - 1) * LINE_SPACING


def fill_box(canvas, x0, y0, x1, y1, rgba):
    x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
    if x1 <= x0 or y1 <= y0:
        return
    canvas.alpha_composite(Image.new("RGBA", (x1 - x0, y1 - y0), rgba), dest=(x0, y0))


def draw_italic(canvas, x, y, text, font, color, line_h):
    w = int(font.getlength(text)) + 12
    h = int(line_h) + 12
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(layer).text((6, 6), text, font=font, fill=color)
    sk = 0.2
    layer = layer.transform((w, h), Image.AFFINE, (1, sk, -sk * h / 2, 0, 1, 0), resample=Image.BICUBIC)
    canvas.alpha_composite(layer, dest=(max(0, int(x) - 6), max(0, int(y) - 6)))


def draw_units(canvas, x, y, units, size, line_h, base):
    cx = x
    for u in units:
        t, fl, k = u["t"], u["f"], u["k"]
        if k == "emoji":
            img = emoji_image(t, emoji_h(size))
            if img is not None:
                canvas.alpha_composite(img, dest=(int(cx), int(y + (line_h - img.height) // 2)))
                if "sp" in fl:
                    fill_box(canvas, cx, y, cx + img.width + 2, y + line_h, SPOIL_BG)
                cx += img.width + 2
                continue
            k = "fb"
        f = get_font(k, size)
        w = f.getlength(t)
        if "link" in fl:
            color = LINK_COLOR
        elif "pre" in fl:
            color = PRE_COLOR
        elif "code" in fl:
            color = CODE_COLOR
        else:
            color = base
        if "i" in fl:
            draw_italic(canvas, cx, y, t, f, color, line_h)
        else:
            d = ImageDraw.Draw(canvas, "RGBA")
            d.text((cx, y), t, font=f, fill=color)
            if "b" in fl:
                d.text((cx + 1, y), t, font=f, fill=color)
        if "sp" in fl:
            fill_box(canvas, cx, y, cx + w, y + line_h, SPOIL_BG)
        d = ImageDraw.Draw(canvas, "RGBA")
        if "s" in fl:
            yy = y + line_h * 0.55
            d.line((cx, yy, cx + w, yy), fill=color, width=3)
        if "u" in fl:
            yy = y + line_h + 2
            d.line((cx, yy, cx + w, yy), fill=color, width=3)
        cx += w + (1 if "b" in fl else 0)


def draw_message(canvas, x, y, lines, size, line_h, base):
    pad = int(line_h * 0.8)
    n = len(lines)
    step = line_h + LINE_SPACING
    i = 0
    while i < n:
        kind = lines[i][1]
        j = i
        while j < n and lines[j][1] == kind:
            j += 1
        if kind:
            top = y + i * step - 6
            bot = y + (j - 1) * step + line_h + 6
            maxw = max(units_width(lines[k][0], size) for k in range(i, j))
            right = x + pad + maxw + pad // 2
            if kind == "quote":
                sw = max(4, int(QUOTE_FONT_SIZE * 0.15))
                fill_box(canvas, x, top, x + sw, bot, QUOTE_STRIPE)
                fill_box(canvas, x + sw, top, right, bot, QUOTE_BG)
            else:
                fill_box(canvas, x, top, right, bot, PRE_BG)
        i = j
    for idx, (units, kind) in enumerate(lines):
        lx = x + (pad if kind else 0)
        draw_units(canvas, lx, y + idx * step, units, size, line_h, base)
    return block_height(lines, line_h)


def author_color(uid):
    return PROFILE_COLORS[abs(uid) % 7] if uid else (180, 180, 180)


# ---------- Fallback avatar ----------
def fetch_fallback_avatar():
    if os.path.exists(FALLBACK_CACHE) and os.path.getsize(FALLBACK_CACHE) > 1000:
        dbg("FALLBACK", "cached")
        return Image.open(FALLBACK_CACHE).convert("RGBA")
    try:
        html = urllib.request.urlopen(
            urllib.request.Request(f"https://t.me/{FALLBACK_AVATAR_USERNAME}", headers=UA),
            timeout=10).read().decode("utf-8", "ignore")
        m = re.search(r'<meta property="og:image" content="([^"]+)"', html)
        if not m:
            dbg("FALLBACK", "no og:image on t.me page")
            return None
        data = urllib.request.urlopen(
            urllib.request.Request(m.group(1).replace("&amp;", "&"), headers=UA), timeout=10).read()
        img = Image.open(io.BytesIO(data)).convert("RGBA")
        img.convert("RGB").save(FALLBACK_CACHE, "JPEG", quality=95)
        dbg("FALLBACK", "downloaded", len(data), "bytes")
        return img
    except Exception as e:
        dbg("FALLBACK", "download failed:", type(e).__name__, e)
        return None


FALLBACK_AVATAR = fetch_fallback_avatar()


# ---------- Example message ----------
SAMPLE_TEXT = "Spoiler Bold Italic Mono Strikethrough Underline Link @r_FFR_r Date\nquote"


def build_sample_entities():
    def span(word):
        idx = SAMPLE_TEXT.index(word)
        return utf16len(SAMPLE_TEXT[:idx]), utf16len(word)
    ents = []
    o, l = span("Spoiler");       ents.append(types.MessageEntitySpoiler(o, l))
    o, l = span("Bold");          ents.append(types.MessageEntityBold(o, l))
    o, l = span("Italic");        ents.append(types.MessageEntityItalic(o, l))
    o, l = span("Mono");          ents.append(types.MessageEntityCode(o, l))
    o, l = span("Strikethrough"); ents.append(types.MessageEntityStrike(o, l))
    o, l = span("Underline");     ents.append(types.MessageEntityUnderline(o, l))
    o, l = span("Link");          ents.append(types.MessageEntityTextUrl(o, l, url="https://t.me/r_FFR_r"))
    o, l = span("@r_FFR_r");      ents.append(types.MessageEntityMention(o, l))
    o, l = span("Date");          ents.append(types.MessageEntityFormattedDate(o, l, date=int(time.time())))
    o, l = span("quote");         ents.append(types.MessageEntityBlockquote(o, l))
    return ents


# ---------- Fake quote parsing ----------
FAKE_RE = re.compile(rf"\s*@{BOT_USERNAME}[ \t]+f[ \t]*\n(.*)", re.S | re.I)


def parse_fake(text, entities):
    m = FAKE_RE.match(text or "")
    if not m:
        return None
    body = m.group(1).rstrip()
    prefix = utf16len(text[:m.start(1)])
    body_len = utf16len(body)
    ents = []
    for e in entities or []:
        if e.offset < prefix:
            continue
        ne = copy.copy(e)
        ne.offset = e.offset - prefix
        if ne.offset + ne.length <= body_len:
            ents.append(ne)
    dbg("FAKE", f"parsed body={body!r} entities={len(ents)}")
    return body, ents


# ---------- Card ----------
def crop_center(img, w, h):
    sw, sh = img.size
    sc = max(w / sw, h / sh)
    nw, nh = int(sw * sc) + 1, int(sh * sc) + 1
    img = img.resize((nw, nh), Image.LANCZOS)
    l, t = (nw - w) // 2, (nh - h) // 2
    return img.crop((l, t, l + w, t + h))


def round_mask(w, h, pct):
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    if pct >= 100:
        d.ellipse((0, 0, w, h), fill=255)
    elif pct <= 0:
        d.rectangle((0, 0, w, h), fill=255)
    else:
        d.rounded_rectangle((0, 0, w, h), radius=int(pct / 100 * min(w, h) / 2), fill=255)
    return mask


def make_avatar(src_img, name, uid):
    if src_img is not None:
        img = src_img.convert("RGBA").resize((AVATAR_SIZE, AVATAR_SIZE), Image.LANCZOS)
    else:
        base = PROFILE_COLORS[abs(uid) % 7] + (255,)
        img = Image.new("RGBA", (AVATAR_SIZE, AVATAR_SIZE), base)
        d = ImageDraw.Draw(img)
        font = get_font("main", int(AVATAR_SIZE * 0.4))
        letter = (name.strip()[:1] or "?").upper()
        bb = d.textbbox((0, 0), letter, font=font)
        w, h = bb[2] - bb[0], bb[3] - bb[1]
        d.text(((AVATAR_SIZE - w) // 2 - bb[0], (AVATAR_SIZE - h) // 2 - bb[1]),
               letter, font=font, fill=(255, 255, 255, 255))
    img.putalpha(round_mask(AVATAR_SIZE, AVATAR_SIZE, 100))
    return img


def fmt_duration(sec):
    m, s = divmod(int(sec), 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def render_clip_card(name, avatar_img, text, entities, media_img, uid=0, duration=None):
    dbg("RENDER", f"start name={name!r} text_len={len(text or '')} entities={len(entities or [])} "
                  f"avatar={avatar_img is not None} media={media_img is not None} duration={duration}")
    avatar_src = avatar_img if avatar_img is not None else FALLBACK_AVATAR

    qlh = line_metric(QUOTE_FONT_SIZE)
    alh = line_metric(AUTHOR_FONT_SIZE)
    text_max = CANVAS_W - PADDING * 2 - (AVATAR_SIZE + PADDING)

    if text:
        body = layout_message(text, entities, QUOTE_FONT_SIZE, text_max, qlh)
    elif media_img is None:
        body = layout_message("(no text)", None, QUOTE_FONT_SIZE, text_max, qlh)
    else:
        body = []
    body_h = block_height(body, qlh)

    author = layout_message(AUTHOR_PREFIX + name, None, AUTHOR_FONT_SIZE, text_max, alh)
    author_h = block_height(author, alh)

    att, att_h = None, 0
    if media_img is not None:
        att_w = text_max
        att_h = int(media_img.size[1] * att_w / media_img.size[0])
        if att_h > 1200:
            att_w = int(att_w * 1200 / att_h)
            att_h = 1200
        att = media_img.convert("RGBA").resize((att_w, att_h), Image.LANCZOS)
        r = int(min(att_w, att_h) * 0.03)
        m = Image.new("L", (att_w, att_h), 0)
        ImageDraw.Draw(m).rounded_rectangle((0, 0, att_w, att_h), radius=r, fill=255)
        att.putalpha(m)
        if duration is not None:
            label = fmt_duration(duration)
            bf = get_font("main", 28)
            bw = int(bf.getlength(label)) + 24
            bh = 44
            x1 = att_w - 14
            x0 = x1 - bw
            bd = ImageDraw.Draw(att, "RGBA")
            bd.rounded_rectangle((x0, 14, x1, 14 + bh), radius=12, fill=(0, 0, 0, 170))
            bd.text((x0 + 12, 14 + (bh - 28) // 2 - 4), label, font=bf, fill=(255, 255, 255, 255))

    content_h = body_h + (4 if body_h else 0) + author_h + (att_h + 15 if att else 0)
    canvas_h = max(600, int(max(content_h, AVATAR_SIZE) + PADDING * 2))

    if avatar_src is not None:
        bg = crop_center(avatar_src.convert("RGB"), CANVAS_W, canvas_h)
    else:
        bg = Image.new("RGB", (CANVAS_W, canvas_h), UNKNOWN_BG)
    alpha = int(DIMMING / 100 * 255)
    canvas = Image.alpha_composite(
        bg.convert("RGBA"), Image.new("RGBA", (CANVAS_W, canvas_h), (0, 0, 0, alpha)))

    ava = make_avatar(avatar_src, name, uid)
    canvas.paste(ava, (PADDING, (canvas_h - AVATAR_SIZE) // 2), ava)
    text_x = PADDING + AVATAR_SIZE + PADDING

    cy = (canvas_h - content_h) // 2
    if att:
        canvas.alpha_composite(att, dest=(text_x, cy))
        cy += att_h + 15
    if body:
        draw_message(canvas, text_x, cy, body, QUOTE_FONT_SIZE, qlh, TEXT_COLOR)
        cy += body_h + 4
    draw_message(canvas, text_x, cy, author, AUTHOR_FONT_SIZE, alh, author_color(uid))

    out = canvas.convert("RGB")
    if out.height > 2000:
        sc = 2000 / out.height
        out = out.resize((int(out.width * sc), 2000), Image.LANCZOS)
    buf = io.BytesIO()
    out.save(buf, format="JPEG", quality=95)
    buf.seek(0)
    dbg("RENDER", f"done {out.size} bytes={buf.getbuffer().nbytes}")
    return buf


# ---------- Data extraction ----------
async def download_avatar(client, entity):
    try:
        pb = await client.download_profile_photo(entity, file=bytes)
        if pb:
            dbg("AVATAR", "downloaded", len(pb), "bytes")
            return Image.open(io.BytesIO(pb)).convert("RGBA")
        dbg("AVATAR", "no profile photo")
    except Exception as e:
        dbg("AVATAR", "download failed:", type(e).__name__, e)
    return None


def name_from_entity(ent):
    fn = getattr(ent, "first_name", "") or ""
    ln = getattr(ent, "last_name", "") or ""
    title = getattr(ent, "title", "") or getattr(ent, "username", "") or ""
    return f"{fn} {ln}".strip() or title or "Unknown", getattr(ent, "id", 0) or 0


def is_from_bot(m):
    fid = getattr(m, "from_id", None)
    return BOT_ID is not None and getattr(fid, "user_id", None) == BOT_ID


async def extract_author(client, m):
    uid, name, avatar = 0, "Unknown", None
    from_id = getattr(m, "from_id", None)
    if from_id is not None:
        try:
            ent = await client.get_entity(from_id)
            name, uid = name_from_entity(ent)
            avatar = await download_avatar(client, ent)
        except Exception as e:
            dbg("SENDER", "get_entity failed:", type(e).__name__, e)
    else:
        dbg("SENDER", "message has no from_id")
    return name, avatar, uid


async def get_media(client, m):
    media = getattr(m, "media", None)
    if isinstance(media, types.MessageMediaPhoto):
        try:
            mb = await client.download_media(media, file=bytes)
            if mb:
                dbg("MEDIA", "photo downloaded", len(mb), "bytes")
                return Image.open(io.BytesIO(mb)).convert("RGBA"), None
        except Exception as e:
            dbg("MEDIA", "photo download failed:", type(e).__name__, e)
        return None, None
    doc = getattr(media, "document", None) if isinstance(media, types.MessageMediaDocument) else None
    if doc is not None and getattr(m, "video", False):
        duration = None
        for a in doc.attributes:
            if isinstance(a, types.DocumentAttributeVideo):
                duration = int(a.duration)
        try:
            tb = await client.download_media(m, file=bytes, thumb=-1)
            if tb:
                dbg("MEDIA", "video first frame downloaded", len(tb), "bytes", "duration", duration)
                return Image.open(io.BytesIO(tb)).convert("RGBA"), duration
            dbg("MEDIA", "video has no thumbnail")
        except Exception as e:
            dbg("MEDIA", "video thumb failed:", type(e).__name__, e)
        return None, duration
    return None, None


async def card_for_message(client, m, author_ent=None):
    if author_ent is not None:
        name, uid = name_from_entity(author_ent)
        avatar = await download_avatar(client, author_ent)
    else:
        name, avatar, uid = await extract_author(client, m)
    media, duration = await get_media(client, m)
    return render_clip_card(name, avatar, m.message or "", m.entities or [], media, uid, duration)


async def card_for_fake(client, author_msg, body, body_ents):
    name, avatar, uid = await extract_author(client, author_msg)
    return render_clip_card(name, avatar, body, body_ents, None, uid)


# ---------- Send ----------
async def upload_photo(client, img_bytes, filename="clip.jpg"):
    uploaded = await client.upload_file(io.BytesIO(img_bytes), file_name=filename)
    dbg("UPLOAD", "file uploaded, id:", getattr(uploaded, "id", None))
    media_resp = await client(functions.messages.UploadMediaRequest(
        peer=types.InputPeerSelf(),
        media=types.InputMediaUploadedPhoto(file=uploaded),
    ))
    photo = getattr(media_resp, "photo", None)
    if photo is None:
        raise RuntimeError("UploadMediaRequest returned no photo")
    dbg("UPLOAD", "photo id:", photo.id)
    return types.InputPhoto(id=photo.id, access_hash=photo.access_hash,
                            file_reference=photo.file_reference)


async def send_guest_photo(client, query_id, img_bytes):
    input_photo = await upload_photo(client, img_bytes)
    result = types.InputBotInlineResultPhoto(
        id=uuid.uuid4().hex[:16], type="photo", photo=input_photo,
        send_message=types.InputBotInlineMessageMediaAuto(
            message=CAPTION_TEXT, entities=CAPTION_ENTITIES, reply_markup=None),
    )
    dbg("SEND", "guest photo qid=", query_id)
    await client(functions.messages.SetBotGuestChatResultRequest(query_id=query_id, result=result))
    dbg("SEND", "guest photo OK")


async def send_guest_text(client, query_id, text, entities=None):
    result = types.InputBotInlineResult(
        id=uuid.uuid4().hex[:16], type="article", title=text[:32],
        send_message=types.InputBotInlineMessageText(message=text, entities=entities or []),
    )
    dbg("SEND", "guest text qid=", query_id, "text=", text)
    await client(functions.messages.SetBotGuestChatResultRequest(query_id=query_id, result=result))


async def reply_card(event, buf):
    await event.reply(CAPTION_TEXT, file=named_buf(buf.getvalue()),
                      formatting_entities=CAPTION_ENTITIES)


def no_reply_entities():
    return [types.MessageEntityItalic(offset=utf16len(NO_REPLY_HEAD), length=utf16len(NO_REPLY_TAIL))]


# ---------- Reply resolution ----------
async def resolve_replied_message(client, update, message):
    reply_hdr = getattr(message, "reply_to", None)
    if reply_hdr is None:
        dbg("RESOLVE", "no reply header on message (not a reply)")
        return None, "no_reply_header", None

    reply_id = getattr(reply_hdr, "reply_to_msg_id", None)
    quote_text = getattr(reply_hdr, "quote_text", None)
    dbg("RESOLVE", f"reply_to_msg_id={reply_id} quote_text={quote_text!r}")

    refs = getattr(update, "reference_messages", None) or []
    for m in refs:
        if getattr(m, "id", None) == reply_id and not isinstance(m, types.MessageEmpty):
            dbg("RESOLVE", "FOUND in update.reference_messages")
            return m, "update.reference_messages", quote_text

    if reply_id:
        try:
            got = await client.get_messages(message.peer_id, ids=reply_id)
            if got and not isinstance(got, list):
                return got, "get_messages", quote_text
        except Exception as e:
            dbg("RESOLVE", f"get_messages failed: {type(e).__name__}: {e}")
        try:
            res = await client(functions.messages.GetMessagesRequest(id=[reply_id]))
            for m in getattr(res, "messages", []) or []:
                if getattr(m, "id", None) == reply_id and not isinstance(m, types.MessageEmpty):
                    return m, "raw_GetMessages", quote_text
        except Exception as e:
            dbg("RESOLVE", f"raw GetMessages failed: {type(e).__name__}: {e}")

    if quote_text:
        return None, "quote_text_only", quote_text
    return None, "unresolved", None


# ---------- Channel database (db.json in DB_CHANNEL) ----------
# Bots cannot read channel history, so the db.json message id is kept in a local file.
def read_db_id():
    try:
        with open(DB_STATE_FILE) as f:
            return int(f.read().strip())
    except Exception:
        return None


def write_db_id(mid):
    with open(DB_STATE_FILE, "w") as f:
        f.write(str(mid))


def is_db_msg(m):
    doc = getattr(m, "document", None)
    return bool(doc) and any(getattr(a, "file_name", None) == DB_FILENAME for a in doc.attributes)


async def db_message(client):
    mid = DB_STATE["msg_id"] or read_db_id()
    if not mid:
        return None
    try:
        m = await client.get_messages(DB_CHANNEL, ids=mid)
        if m and is_db_msg(m):
            DB_STATE["msg_id"] = mid
            return m
        dbg("DB", "stored db id no longer points at db.json", mid)
    except Exception as e:
        dbg("DB", "get by id failed:", type(e).__name__, e)
    return None


async def load_db(client):
    m = await db_message(client)
    if m is None:
        return None
    raw = await client.download_media(m, file=bytes)
    try:
        ids = json.loads(raw)
        dbg("DB", f"loaded {len(ids)} users")
        return ids
    except Exception as e:
        dbg("DB", "could not parse db.json:", e)
        return []


async def save_db(client, ids):
    old = DB_STATE["msg_id"] or read_db_id()
    payload = json.dumps(sorted(set(ids))).encode()
    sent = await client.send_file(DB_CHANNEL, named_buf(payload, DB_FILENAME), force_document=True)
    DB_STATE["msg_id"] = sent.id
    write_db_id(sent.id)
    dbg("DB", f"saved {len(set(ids))} users as msg {sent.id}")
    if old and old != sent.id:
        try:
            await client.delete_messages(DB_CHANNEL, [old])
            dbg("DB", "old db.json deleted", old)
        except Exception as e:
            dbg("DB", "delete old failed:", type(e).__name__, e)


async def add_user(client, uid):
    async with DB_LOCK:
        ids = await load_db(client)
        if ids is None:
            dbg("DB", "not initialised; type /init in the channel first")
            return
        if uid in ids:
            return
        ids.append(uid)
        await save_db(client, ids)


async def all_users(client):
    async with DB_LOCK:
        return await load_db(client) or []


async def send_clone(client, uid, msg):
    if msg.media:
        await client.send_file(uid, msg.media, caption=msg.message or "",
                               formatting_entities=msg.entities or None)
    else:
        await client.send_message(uid, msg.message or "", formatting_entities=msg.entities or None)


# ---------- DM helpers ----------
async def resolve_user_ref(client, ref):
    ref = (ref or "").strip()
    if not ref:
        return None
    try:
        if ref.lstrip("-").isdigit():
            return await client.get_entity(int(ref))
        if ref.startswith("@"):
            ref = ref[1:]
        return await client.get_entity(ref)
    except Exception as e:
        dbg("DM", f"resolve {ref!r} failed: {type(e).__name__}: {e}")
        return None


# ---------- Main ----------
async def main():
    global BOT_ID
    dbg("BOOT", "python", sys.version.split()[0], "telethon", __import__("telethon").__version__)
    client = TelegramClient(SESSION_NAME, API_ID, API_HASH)

    while True:
        try:
            await client.start(bot_token=BOT_TOKEN)
            break
        except errors.FloodWaitError as e:
            dbg("BOOT", f"FloodWait on login, sleeping {e.seconds}s")
            await asyncio.sleep(e.seconds + 5)

    bot_self = await client.get_me()
    BOT_ID = bot_self.id
    dbg("BOOT", f"online as @{bot_self.username} id={bot_self.id}")
    found = await db_message(client)
    dbg("BOOT", "db.json found in channel" if found else "db.json NOT found (type /init in channel)")

    @client.on(events.NewMessage(chats=DB_CHANNEL, pattern=r"^/init"))
    async def on_init(event):
        try:
            await event.delete()
        except Exception as e:
            dbg("INIT", "could not delete /init:", type(e).__name__, e)
        async with DB_LOCK:
            if await db_message(client):
                dbg("INIT", "already initialised, skipping")
                return
            await save_db(client, [])
            dbg("INIT", "database created")

    @client.on(events.NewMessage(incoming=True, pattern=r"^/start"))
    async def on_start(event):
        if not event.is_private:
            return
        dbg("DM", f"/start from={event.sender_id}")
        if event.sender_id != ADMIN_ID:
            await add_user(client, event.sender_id)
        await event.reply(START_TEXT, parse_mode="html",
                          buttons=[Button.inline("Example", b"example")])

    @client.on(events.NewMessage(incoming=True, pattern=r"^/cancel"))
    async def on_cancel(event):
        if not event.is_private:
            return
        cancelled = False
        if PENDING.pop(event.chat_id, None) is not None:
            cancelled = True
        if event.sender_id == ADMIN_ID and ADMIN_STATE.pop(ADMIN_ID, None) is not None:
            cancelled = True
        if cancelled:
            await event.reply("Cancelled.")

    @client.on(events.NewMessage(incoming=True, pattern=r"^/post",
                                 func=lambda e: e.is_private and e.sender_id == ADMIN_ID))
    async def on_post(event):
        dbg("POST", "panel opened")
        await event.reply("Post panel", buttons=[
            [Button.inline("Send message to all users", b"post_all")],
            [Button.inline("Send to specific user by ID", b"post_one")],
        ])

    @client.on(events.CallbackQuery(data=b"post_all"))
    async def on_post_all(event):
        if event.sender_id != ADMIN_ID:
            return
        ADMIN_STATE[ADMIN_ID] = ("all",)
        await event.answer()
        await event.respond("Send the message to broadcast to all users. /cancel to stop.")

    @client.on(events.CallbackQuery(data=b"post_one"))
    async def on_post_one(event):
        if event.sender_id != ADMIN_ID:
            return
        ADMIN_STATE[ADMIN_ID] = ("ask_id",)
        await event.answer()
        await event.respond("Send the user's numeric ID or @username. /cancel to stop.")

    @client.on(events.CallbackQuery(data=b"example"))
    async def on_example(event):
        dbg("EXAMPLE", "button pressed by", event.sender_id)
        try:
            await event.answer()
            sender = await event.get_sender()
            name, uid = name_from_entity(sender)
            avatar = await download_avatar(client, sender)
            buf = render_clip_card(name, avatar, SAMPLE_TEXT, build_sample_entities(), None, uid)
            await client.send_file(event.chat_id, named_buf(buf.getvalue()), caption=CAPTION_TEXT,
                                   formatting_entities=CAPTION_ENTITIES)
            dbg("EXAMPLE", "sent")
        except Exception as e:
            dbg("EXAMPLE", f"EXCEPTION {type(e).__name__}: {e}")
            traceback.print_exc()

    @client.on(events.NewMessage(incoming=True, func=lambda e: e.is_private and not (e.raw_text or "").startswith("/")))
    async def on_dm(event):
        chat = event.chat_id
        msg = event.message
        dbg("DM", f"from={chat} text={(msg.message or '')[:60]!r} fwd={msg.fwd_from is not None} pending={chat in PENDING}")

        if event.sender_id == ADMIN_ID and ADMIN_STATE.get(ADMIN_ID):
            st = ADMIN_STATE[ADMIN_ID]
            try:
                if st[0] == "all":
                    ADMIN_STATE.pop(ADMIN_ID, None)
                    users = await all_users(client)
                    ok = fail = 0
                    for uid in users:
                        try:
                            await send_clone(client, uid, msg)
                            ok += 1
                        except Exception as e:
                            fail += 1
                            dbg("POST", f"send to {uid} failed: {type(e).__name__}: {e}")
                        await asyncio.sleep(0.05)
                    await event.reply(f"Sent to {ok} users. Failed: {fail}.")
                elif st[0] == "ask_id":
                    ent = await resolve_user_ref(client, event.raw_text or "")
                    if ent is None:
                        await event.reply("I couldn't find that user. Send a numeric ID or @username, or /cancel.")
                        return
                    ADMIN_STATE[ADMIN_ID] = ("msg", ent.id)
                    await event.reply("Now send the message for that user.")
                elif st[0] == "msg":
                    ADMIN_STATE.pop(ADMIN_ID, None)
                    await send_clone(client, st[1], msg)
                    await event.reply("Sent.")
            except Exception as e:
                dbg("POST", f"EXCEPTION {type(e).__name__}: {e}")
                traceback.print_exc()
                await event.reply(f"Failed: {e}")
            return

        if event.sender_id != ADMIN_ID:
            await add_user(client, event.sender_id)

        try:
            if chat in PENDING:
                ent = await resolve_user_ref(client, event.raw_text or "")
                if ent is None:
                    await event.reply("I couldn't find that user. Send a @username or numeric ID, or /cancel.")
                    return
                job = PENDING.pop(chat)
                buf = await card_for_message(client, job, ent)
                await reply_card(event, buf)
                dbg("DM", "DONE from pending")
                return

            if msg.fwd_from is not None:
                ent = None
                fid = msg.fwd_from.from_id
                if fid is not None:
                    try:
                        ent = await client.get_entity(fid)
                    except Exception as e:
                        dbg("DM", f"fwd author lookup failed: {type(e).__name__}: {e}")
                if ent is None:
                    PENDING[chat] = msg
                    await event.reply("I can't see who sent this forwarded message. "
                                      "Send me their @username or numeric ID. (/cancel to stop)")
                    return
                buf = await card_for_message(client, msg, ent)
                await reply_card(event, buf)
                dbg("DM", "DONE forwarded")
                return

            sender = await event.get_sender()
            fake = parse_fake(msg.message or "", msg.entities)
            if fake:
                body, body_ents = fake
                name, uid = name_from_entity(sender)
                avatar = await download_avatar(client, sender)
                buf = render_clip_card(name, avatar, body, body_ents, None, uid)
            else:
                buf = await card_for_message(client, msg, sender)
            await reply_card(event, buf)
            dbg("DM", "DONE own text")
        except Exception as e:
            dbg("DM", f"EXCEPTION {type(e).__name__}: {e}")
            traceback.print_exc()
            await event.reply("Something went wrong. Check the bot console.")

    @client.on(events.Raw(types=types.UpdateBotGuestChatQuery))
    async def on_guest(update):
        qid = update.query_id
        dbg("GUEST", "======== UPDATE RECEIVED qid=", qid)
        message = getattr(update, "message", None)
        if message is None:
            dbg("GUEST", "no .message on update")
            return
        dbg("GUEST", "text:", repr(getattr(message, "message", None)))
        try:
            msg, source, quote_text = await resolve_replied_message(client, update, message)
            dbg("GUEST", f"RESOLVED via {source}; have_msg={msg is not None}")

            if msg is not None:
                if is_from_bot(msg):
                    dbg("GUEST", "reply targets the bot itself -> ignored")
                    return
                fake = parse_fake(getattr(message, "message", "") or "",
                                  getattr(message, "entities", None))
                if fake:
                    buf = await card_for_fake(client, msg, *fake)
                else:
                    buf = await card_for_message(client, msg)
                await send_guest_photo(client, qid, buf.getvalue())
                dbg("GUEST", "DONE sent")
                return

            if quote_text:
                buf = render_clip_card("User", None, quote_text, None, None, 0)
                await send_guest_photo(client, qid, buf.getvalue())
                dbg("GUEST", "DONE quote fallback sent")
                return

            if source == "no_reply_header":
                await send_guest_text(client, qid, NO_REPLY_TEXT, no_reply_entities())
            else:
                await send_guest_text(client, qid, "Could not fetch the replied message. Check console.")
        except Exception as e:
            dbg("GUEST", f"EXCEPTION {type(e).__name__}: {e}")
            traceback.print_exc()
            try:
                await send_guest_text(client, qid, "Error, check bot console.")
            except Exception as e2:
                dbg("GUEST", "could not send error text:", e2)

    @client.on(events.NewMessage(incoming=True, func=lambda e: not e.is_private and e.chat_id != DB_CHANNEL))
    async def on_group(event):
        if event.out or not bot_self.username:
            return
        text = event.raw_text or ""
        if f"@{bot_self.username}".lower() not in text.lower():
            return
        dbg("GROUP", f"chat={event.chat_id} text={text[:60]!r} is_reply={event.is_reply}")
        if not event.is_reply:
            await event.reply(NO_REPLY_TEXT, formatting_entities=no_reply_entities())
            return
        replied = await event.get_reply_message()
        if not replied:
            dbg("GROUP", "reply target not found")
            return
        if is_from_bot(replied):
            dbg("GROUP", "reply targets the bot itself -> ignored")
            return
        try:
            fake = parse_fake(event.message.message or "", event.message.entities)
            if fake:
                buf = await card_for_fake(client, replied, *fake)
            else:
                buf = await card_for_message(client, replied)
            await reply_card(event, buf)
            dbg("GROUP", "DONE")
        except Exception as e:
            dbg("GROUP", f"EXCEPTION {type(e).__name__}: {e}")
            traceback.print_exc()

    dbg("BOOT", "ready")
    await client.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())
