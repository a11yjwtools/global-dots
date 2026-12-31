"""
Builds the public Global Dots Symbol Finder website into the folder `public/`.

Published files:
    public/index.html                - the Symbol Finder page
    public/data.json                 - the symbols (Section 5 of rules.txt) and their translations
    public/dictionary-template.txt   - a blank dictionary listing every English meaning

VISIT STATISTICS (optional, private to you)
    Put your Umami website id in Source/analytics.json:
        { "umami_website_id": "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx" }
    The page then counts visits anonymously (no cookies) and also records which
    language people translate into. Leave the id empty to switch statistics off.

ADDING A LANGUAGE
    Create  Languages/<CODE>/dictionary.txt  (for example Languages/ZH/dictionary.txt).
    That is all: every folder with a dictionary.txt appears on the website automatically.
    The language name is taken from, in this order:
        1. Languages/languages.json        { "ZH": "Chinese" }
        2. the first line of the dictionary "# Chinese Language Dictionary (Language Code: ZH)"
        3. the folder name
    To hide a language without deleting it, put  "ZH": false  in languages.json.

DICTIONARY LINES
    English meaning = translation        (a full-width ＝ or a Tab also works)
    Lines starting with # are notes. UTF-8, UTF-16 and Chinese (GB18030) files are all accepted.

GitHub runs this automatically (see .github/workflows/pages.yml) and shows a
report on each run's summary page. To try it on your computer:  python build_site.py
"""
import json
import os
import re
import shutil
from datetime import datetime, timedelta, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, "public")
RULES = os.path.join(BASE, "Source", "rules.txt")
MEANINGS = os.path.join(BASE, "Source", "symbol_meanings.json")
LANG_DIR = os.path.join(BASE, "Languages")
LANGS = os.path.join(LANG_DIR, "languages.json")
ANALYTICS = os.path.join(BASE, "Source", "analytics.json")
STATE = os.path.join(BASE, "Source", "symbol_state.json")
SHOW_DAYS = 30   # how long a "New" / "Revised" label stays on a symbol

SPECIAL = {"HOLYSPIRIT": "holy spirit", "HOWMANY": "how many", "TIMEPASSING": "time passing",
           "JEHOVAHSWITNESSES": "Jehovah's Witnesses", "KINGDOMHALL": "Kingdom Hall",
           "JEHOVAH’S WITNESSES": "Jehovah's Witnesses", "JEHOVAH'S WITNESSES": "Jehovah's Witnesses",
           "KINGDOM HALL": "Kingdom Hall", "ASSEMBLY HALL": "Assembly Hall"}
PROPER = {"JEHOVAH", "JESUS", "ADAM", "EVE", "SATAN", "TIMOTHY", "REVELATION", "BIBLE",
          "HEAVEN", "PARADISE"}
KNOWN_NAMES = {"S": "Spanish", "P": "Portuguese", "F": "French", "G": "German", "I": "Italian",
               "ZH": "Chinese", "CH": "Chinese", "CHS": "Chinese", "CN": "Chinese", "JA": "Japanese",
               "KO": "Korean", "RU": "Russian", "AR": "Arabic", "HI": "Hindi", "EN": "English"}
RULE_RE = re.compile(r"^1 \[([^\]]+)\]=(.*)$")
SEP_RE = re.compile(r"\s*(?:=|＝|\t)\s*")

report = []          # lines for the build summary
warnings = []


def read_text(path):
    """Read a text file whatever its encoding (UTF-8, UTF-16, GB18030, Windows-1252)."""
    with open(path, "rb") as f:
        raw = f.read()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    for enc in ("utf-8-sig", "gb18030", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def read_json(path, default):
    try:
        return json.loads(read_text(path))
    except (OSError, ValueError) as e:
        if os.path.exists(path):
            warnings.append(f"`{os.path.relpath(path, BASE)}` could not be read ({e}); it was ignored.")
        return default


def is_word(w):
    """A word key is letters/digits, and may be a compound with spaces, hyphens or an apostrophe (HOW MANY, DO-WHAT, JEHOVAH’S WITNESSES)."""
    return bool(re.fullmatch(r"[A-Z0-9][A-Z0-9 '’\-]*", w)) and bool(re.search(r"[A-Z]", w))


def default_english(w):
    if not is_word(w):
        return w
    if w in SPECIAL:
        return SPECIAL[w]
    return " ".join(x.capitalize() if x in PROPER else x.lower() for x in w.split(" "))


def read_rules():
    lines = read_text(RULES).splitlines()
    start = next((i for i, l in enumerate(lines) if "SECTION 5" in l), None)
    if start is None:
        raise SystemExit("rules.txt has no SECTION 5")
    out = []
    for line in lines[start:]:
        if line.startswith("# These rules creates the space"):
            break
        m = RULE_RE.match(line.rstrip())
        if not m or not m.group(1).strip():
            continue
        rhs = m.group(2).rstrip()
        if re.search(r"\s-$", rhs):
            rhs = re.sub(r"\s+-$", "", rhs)
        code = rhs.replace("|", "").strip()
        if code:
            out.append((m.group(1), code))
    return out


def read_dict(path):
    """Return ({english_lower: translation}, header_name)."""
    entries, name = {}, None
    for line in read_text(path).splitlines():
        s = line.strip().lstrip("﻿")
        if not s:
            continue
        if s.startswith("#"):
            m = re.match(r"#\s*(.+?)\s+Language Dictionary", s, re.I)
            if m and not name:
                name = m.group(1).strip()
            continue
        parts = SEP_RE.split(s, maxsplit=1)
        if len(parts) == 2 and parts[0].strip() and parts[1].strip():
            entries.setdefault(parts[0].strip().strip('"').lower(), parts[1].strip().strip('"'))
    return entries, name


def discover_languages():
    """Every Languages/<folder>/dictionary.txt is a language; languages.json only adds names or hides."""
    names = read_json(LANGS, {})
    names = {str(k).upper(): v for k, v in names.items()} if isinstance(names, dict) else {}
    found = []
    if os.path.isdir(LANG_DIR):
        for folder in sorted(os.listdir(LANG_DIR)):
            if folder.startswith((".", "_")):
                continue
            path = os.path.join(LANG_DIR, folder)
            if not os.path.isdir(path):
                continue
            dict_file = next((f for f in os.listdir(path) if f.lower() == "dictionary.txt"), None)
            if not dict_file:
                warnings.append(f"`Languages/{folder}` has no `dictionary.txt`; it was skipped.")
                continue
            code = folder.upper()
            if code == "E":
                warnings.append("`Languages/E` was skipped: E is reserved for English.")
                continue
            if names.get(code) is False:
                report.append(f"- {code}: hidden (set to false in languages.json)")
                continue
            entries, header = read_dict(os.path.join(path, dict_file))
            name = names.get(code) if isinstance(names.get(code), str) and names.get(code).strip() else None
            name = name or header or KNOWN_NAMES.get(code) or (folder if len(folder) > 3 else code)
            found.append({"code": code, "name": name, "entries": entries})
    for code in names:
        if names[code] is not False and code not in {l["code"] for l in found}:
            warnings.append(f"languages.json lists `{code}` but there is no `Languages/{code}/dictionary.txt`.")
    return found


def write_summary(text):
    print(text)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(text + "\n")


def track_changes(symbols):
    """Compare the symbols in rules.txt with the ones seen on the previous build.
    A symbol that was not there before is NEW; one whose dots changed is REVISED.
    Each gets a label for SHOW_DAYS days. What was seen is remembered in Source/symbol_state.json,
    which the GitHub workflow saves back to the repository after each build.
    The very first build only records the current symbols (nothing is labelled)."""
    today = os.environ.get("GD_TODAY") or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    now = datetime.strptime(today, "%Y-%m-%d")
    until_of = lambda since: (datetime.strptime(since, "%Y-%m-%d") + timedelta(days=SHOW_DAYS)).strftime("%Y-%m-%d")
    state = read_json(STATE, None)
    old = state.get("symbols") if isinstance(state, dict) and isinstance(state.get("symbols"), dict) else None
    out, added, revised = {}, [], []
    for s in symbols:
        w, code = s["word"], s["code"]
        prev = old.get(w) if old is not None else None
        entry = {"code": code}
        if old is None:
            pass                                             # first run: baseline only
        elif prev is None:
            entry.update(flag="new", since=today); added.append(w)
        else:
            entry.update({k: prev[k] for k in ("flag", "since") if k in prev})
            if prev.get("code") != code:
                if entry.get("flag") != "new":               # a symbol still labelled New stays New
                    entry.update(flag="revised", since=today)
                else:
                    entry["since"] = today
                revised.append(w)
        if entry.get("flag"):
            entry["until"] = until_of(entry["since"])
            if entry["until"] <= today:                      # the month is over: back to normal
                for k in ("flag", "since", "until"):
                    entry.pop(k, None)
        if entry.get("flag"):
            s["flag"], s["flag_until"] = entry["flag"], entry["until"]
        out[w] = entry
    text = json.dumps({"_note": "Written automatically by build_site.py. Do not edit.", "show_days": SHOW_DAYS,
                       "symbols": out}, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    try:
        with open(STATE, "r", encoding="utf-8") as f:
            same = f.read() == text
    except OSError:
        same = False
    if not same:
        with open(STATE, "w", encoding="utf-8") as f:
            f.write(text)
    if old is None:
        report.append("- New/Revised labels: first build, current symbols recorded (nothing labelled)")
    else:
        n = sum(1 for e in out.values() if e.get("flag") == "new"); r = sum(1 for e in out.values() if e.get("flag") == "revised")
        report.append(f"- New/Revised labels: {n} New and {r} Revised symbols currently labelled (each for {SHOW_DAYS} days)")
        if added: report.append(f"- Newly detected: {', '.join(added)}")
        if revised: report.append(f"- Revised, newly detected: {', '.join(revised)}")


def main():
    meanings = read_json(MEANINGS, {})
    langs = discover_languages()
    symbols = []
    for word, code in read_rules():
        info = meanings.get(word, {})
        category = info.get("category") or ("word" if is_word(word) else "punctuation")   # 0-9 are numbers, not words (is_word needs a letter)
        english = info.get("english") or default_english(word)
        symbols.append({"word": word, "code": code, "english": english, "category": category, "tr": {}})

    words = [s for s in symbols if s["category"] != "punctuation"]
    english_set = {s["english"].lower() for s in words}
    rows = []
    for lang in langs:
        hits = 0
        for s in words:
            t = lang["entries"].get(s["english"].lower())
            if t:
                s["tr"][lang["code"]] = t
                hits += 1
        missing = [s["english"] for s in words if lang["code"] not in s["tr"]]
        rows.append(f"| {lang['name']} | {lang['code']} | {len(lang['entries'])} | {hits} of {len(words)} | "
                    + (", ".join(missing[:12]) + (" …" if len(missing) > 12 else "") if missing else "—") + " |")
        if lang["entries"] and hits == 0:
            sample = ", ".join(list(lang["entries"])[:5])
            warnings.append(f"**{lang['name']}**: none of its {len(lang['entries'])} lines match a symbol. "
                            f"The left side must be the English meaning (e.g. `love = …`). First lines found: {sample}")
        elif not lang["entries"]:
            warnings.append(f"**{lang['name']}**: no `English = translation` lines were found in its dictionary.")

    track_changes(symbols)
    data = {"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "languages": [{"code": l["code"], "name": l["name"]} for l in langs],
            "symbols": symbols}

    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    version = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    page = read_text(os.path.join(BASE, "index.html")).replace("__BUILD_VERSION__", version)
    # Anonymous visit statistics (Umami). Only added when Source/analytics.json has a website id.
    stats = read_json(ANALYTICS, {})
    site_id = str(stats.get("umami_website_id", "")).strip() if isinstance(stats, dict) else ""
    if site_id:
        src = str(stats.get("umami_script", "https://cloud.umami.is/script.js")).strip()
        tag = (f'<script defer src="{src}" data-website-id="{site_id}"></script>'
               '<script>window.GD_ANALYTICS=true;</script>')
        page = page.replace("<!--ANALYTICS-->", tag, 1)
        report.append("- Visit statistics: on (Umami)")
    else:
        report.append("- Visit statistics: off (add your Umami website id to Source/analytics.json to turn them on)")
    with open(os.path.join(OUT, "index.html"), "w", encoding="utf-8") as f:
        f.write(page)
    with open(os.path.join(OUT, "data.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(OUT, "dictionary-template.txt"), "w", encoding="utf-8") as f:
        f.write("# NAME Language Dictionary (Language Code: CODE)\n"
                "# Replace NAME and CODE above, then write the translation after each = sign.\n"
                "# Save as UTF-8 in Languages/CODE/dictionary.txt\n\n")
        for e in sorted({s["english"] for s in words}, key=str.lower):
            f.write(f"{e} = \n")

    write_summary("## Global Dots Symbol Finder build\n")
    write_summary(f"**{len(symbols)} symbols** ({len(words)} words or signs) and **{len(langs) + 1} languages** (English + {len(langs)}).\n")
    if rows:
        write_summary("| Language | Code | Lines in dictionary | Symbols translated | Still missing |\n|---|---|---|---|---|")
        for r in rows:
            write_summary(r)
    for r in report:
        write_summary(r)
    if warnings:
        write_summary("\n### Please check\n")
        for w in warnings:
            write_summary(f"- ⚠️ {w}")


if __name__ == "__main__":
    main()
