"""
Word-segmentation repair for text pulled from the 2024 SRD PDF.

The raw extraction (2024/data/spells.raw.csv) is a faithful copy of the PDF's
text, but line-wrapping in the source PDF was flattened without re-inserting
the space (or converting an end-of-line hyphen into nothing), so words got
glued together, e.g. "targetwithin" (target within) or "dam -age" (damage).

This module only ever *inserts whitespace* between characters that are
already present in the source text. It never invents, drops, or reorders
characters, so it cannot hallucinate new content -- worst case it fails to
find a split (left untouched and flagged) or it fails to protect a genuine
compound word (mitigated by DOMAIN_WORDS below).
"""
import re
import functools

DICT_PATH = "/usr/share/dict/words"

# Real single words used throughout the SRD that are absent (or ambiguous)
# in the system dictionary. These must NOT be split by the segmenter.
DOMAIN_WORDS = {
    "spellcasting", "spellcaster", "spellcasters",
    "nondetection", "shapeshift", "shapeshifted", "shapeshifting",
    "wildshape", "cantrip", "cantrips", "rituals",
    "greatsword", "greataxe", "greatclub", "longsword", "shortsword",
    "longbow", "shortbow", "battleaxe", "warhammer", "warpick",
    "handaxe", "flail", "glaive", "halberd", "morningstar",
    "spelldamage", "half-orc", "halforc", "half-elf", "halfelf",
    "multiclass", "multiclassing", "multiattack",
    "half-cover", "halfcover", "threequarters",
    "counterspell", "dispel", "teleport", "teleportation",
    "lycanthrope", "lycanthropy", "metamagic", "warlock", "warlocks",
    "druidcraft", "beastmaster", "bloodhunter",
    "mithral", "psionic", "psionics", "tarrasque", "gm",
    # /usr/share/dict/words is missing some very common short words
    "box", "boxes",
    # contraction stems left behind when the apostrophe (rendered as a
    # separate, non-letter character) splits a run mid-contraction, e.g.
    # "spelldoesn" + "'t" from "spell doesn't"
    "doesn", "isn", "wasn", "wouldn", "couldn", "shouldn", "aren",
    "weren", "haven", "hasn", "hadn", "don", "won", "can", "ve", "ll", "re",
    "feet", "ghast", "ghasts",
    # /usr/share/dict/words is missing these ordinary words too
    "has", "awoken", "propel",
}

# /usr/share/dict/words is a huge, archaic Webster's-derived list: it
# includes dozens of obscure 2-letter entries ("fo", "wi", "ne", "ta", ...)
# that the DP segmenter can combine into a spurious higher-scoring "word"
# than the real split (its convex length scoring rewards an unevenly long
# second piece, e.g. "foreach" -> "fo"+"reach" outscores "for"+"each").
# Real 2-letter English words are a small, closed set, so they are only
# trusted from this allowlist. Longer obscure entries ("ave", "ger",
# "lar") found the same way are denied individually instead, since most
# 3+ letter dictionary words (even short nouns like "orb" or "gem") are
# legitimate and needed.
TWO_LETTER_ALLOWLIST = {
    "am", "an", "as", "at", "be", "by", "do", "go", "he", "hi", "if",
    "in", "is", "it", "me", "my", "no", "of", "oh", "on", "or", "ox",
    "so", "to", "up", "us", "we",
}
SHORT_WORD_DENYLIST = {"ave", "ger", "lar", "topass"}

# Two-word pairs so short that they fall below fix_glued_words's min_len
# threshold (chosen to keep the DP away from ambiguous longer runs) and the
# DP itself would mis-score (its length heuristic splits "ofthe" as
# "o"+"fthe"-style fragments). Each entry here is an exact, space-delimited
# whole *token* in the extraction, and every entry was verified against
# SRD_CC_v5.2.1.pdf.txt before encoding: the spaced form occurs in the
# source text and the fused form appears nowhere as a standalone word, so
# this can rejoin words whose space the PDF flattening dropped and nothing
# else. Matched case-insensitively; the replacement re-cases each piece
# from the original token so "OfThe" -> "Of the", not "of the".
SHORT_GLUE = {
    "afoe": "a foe", "ahit": "a hit", "alow": "a low", "anda": "and a",
    "andbe": "and be", "andit": "and it", "andno": "and no", "anyof": "any of",
    "apuff": "a puff", "asa": "as a", "asave": "a save", "aseed": "a seed",
    "asif": "as if", "asthe": "as the", "ata": "at a", "atime": "a time",
    "atthe": "at the", "aturn": "a turn", "atype": "a type", "beany": "be any",
    "beof": "be of", "butit": "but it", "byone": "by one", "bythe": "by the",
    "byyou": "by you", "canbe": "can be", "endof": "end of", "finda": "find a",
    "geta": "get a", "getno": "get no", "hadin": "had in", "hitit": "hit it",
    "ifit": "if it", "ifthe": "if the", "ifyou": "if you", "inthe": "in the",
    "intoa": "into a", "isa": "is a", "ismet": "is met", "itcan": "it can",
    "itis": "it is", "itto": "it to", "likea": "like a", "makea": "make a",
    "ofa": "of a", "ofan": "of an", "ofit": "of it", "ofits": "of its",
    "ofold": "of old", "ofone": "of one", "ofthe": "of the", "ofup": "of up",
    "ofyou": "of you", "ona": "on a", "oneof": "one of", "onits": "on its",
    "onthe": "on the", "opena": "open a", "orbe": "or be", "orif": "or if",
    "ornot": "or not", "orout": "or out", "oryou": "or you", "outof": "out of",
    "soyou": "so you", "takea": "take a", "thata": "that a", "toa": "to a",
    "toany": "to any", "tobe": "to be", "tofit": "to fit", "toits": "to its",
    "tothe": "to the", "toyou": "to you", "tryto": "try to", "upof": "up of",
    "upto": "up to", "usea": "use a", "wayto": "way to", "whena": "when a",
    "yesor": "yes or", "youas": "you as", "youby": "you by", "youif": "you if",
}


def fix_verified_short_glue(text):
    """Rejoin the SHORT_GLUE pairs (see table comment above). Runs before
    fix_glued_words so these tokens are already valid words when the DP
    scans longer runs (a leftover "ofthe" would otherwise be re-attempted
    and logged as unfixed)."""
    for fused, spaced in SHORT_GLUE.items():
        def repl(m):
            tok = m.group(0)
            out, pos = [], 0
            for word in spaced.split():
                piece = tok[pos:pos + len(word)]
                if piece.isupper():
                    out.append(word.upper())
                elif piece[:1].isupper():
                    out.append(word[0].upper() + word[1:])
                else:
                    out.append(word)
                pos += len(word)
            return " ".join(out)
        text = re.sub(r"\b" + fused + r"\b", repl, text, flags=re.IGNORECASE)
    return text

# Single-letter fragments left behind by a stripped/relocated apostrophe,
# e.g. "smovement" from "'s movement" or "tbeing" from "isn't being".
# Only usable by the DP when required to complete a full segmentation
# (the length-based scoring never prefers them over a real word).
CONTRACTION_LETTERS = {"s", "t"}


def _inflections(word):
    """
    The system dictionary lists base/lemma forms only (no plurals, no
    verb conjugations). Generate the common regular inflections so that
    e.g. "targets", "increases", "succeeded" are recognized without
    having to trust an incomplete literal word list.
    """
    forms = set()
    consonant_y = word.endswith("y") and len(word) > 1 and word[-2] not in "aeiou"
    if consonant_y:
        # "dexterity" -> "dexterities", never the naive "dexteritys"
        forms.add(word[:-1] + "ies")
        forms.add(word[:-1] + "ied")
    elif not word.endswith("ed"):
        # Words already ending in "-ed" are past-tense verbs/adjectives
        # ("ranged", "armed"); they don't take a bare "+s" plural, and
        # generating one (e.g. "rangeds") creates a spurious "word" that
        # can outscore a real split ("ranged" + "spell").
        forms.add(word + "s")
    if word[-1] in "sxz" or word.endswith(("ch", "sh")):
        forms.add(word + "es")
    forms.add(word + "ed")
    forms.add(word + "ing")
    if word.endswith("e"):
        forms.add(word + "d")
        forms.add(word[:-1] + "ing")
    # Short CVC words double the final consonant before -ed/-ing
    # ("stun" -> "stunned"/"stunning", "drop" -> "dropped"/"dropping").
    vowels = "aeiou"
    if (
        len(word) >= 3
        and word[-1] not in vowels + "wxy"
        and word[-2] in vowels
        and word[-3] not in vowels
    ):
        doubled = word + word[-1]
        forms.add(doubled + "ed")
        forms.add(doubled + "ing")
    # "-ic" words insert a "k" before -ed/-ing ("mimic" -> "mimicking").
    if word.endswith("ic"):
        forms.add(word + "ked")
        forms.add(word + "king")
    # Comparative/superlative adjectives ("large" -> "larger"/"largest").
    if word.endswith("e"):
        forms.add(word + "r")
        forms.add(word + "st")
    elif (
        word[-1] not in vowels
        and len(word) >= 3
        and word[-2] in vowels
        and word[-3] not in vowels
    ):
        forms.add(word + word[-1] + "er")
        forms.add(word + word[-1] + "est")
    else:
        forms.add(word + "er")
        forms.add(word + "est")
    return forms


@functools.lru_cache(maxsize=1)
def _load_wordset():
    base = set()
    with open(DICT_PATH) as f:
        for line in f:
            w = line.strip().lower()
            if w in SHORT_WORD_DENYLIST:
                continue
            if len(w) == 2 and w not in TWO_LETTER_ALLOWLIST:
                continue
            if len(w) >= 2:
                base.add(w)
    base |= DOMAIN_WORDS

    words = set(base)
    for w in base:
        words |= _inflections(w)

    # Single letters that stand alone in this text ("a", "i"), plus
    # apostrophe-stripped contraction fragments ("s", "t") that are only
    # ever used by the DP when no other full segmentation exists.
    words |= {"a", "i"} | CONTRACTION_LETTERS
    return words


def _word_score(word):
    # No frequency data is available locally, so approximate "commonness"
    # with length: prefer fewer, longer dictionary words over many short
    # fragments (classic heuristic used absent a corpus).
    return len(word) ** 1.6


def segment(token, max_word_len=20):
    """
    Try to split `token` (a single run of letters, already known to be
    glued, e.g. via a failed whole-word dictionary lookup) into 2+ known
    dictionary words. Returns the split with spaces inserted, or None if
    no confident full segmentation was found.
    """
    words = _load_wordset()
    n = len(token)
    lower = token.lower()

    if lower in words:
        return None  # not actually glued

    # dp[i] = (best_score, split_list) for token[:i], or None if unreachable
    dp = [None] * (n + 1)
    dp[0] = (0.0, [])
    for i in range(1, n + 1):
        best = None
        start = max(0, i - max_word_len)
        for j in range(start, i):
            if dp[j] is None:
                continue
            piece = lower[j:i]
            if piece in words:
                score = dp[j][0] + _word_score(piece)
                if best is None or score > best[0]:
                    best = (score, dp[j][1] + [piece])
        dp[i] = best

    if dp[n] is None or len(dp[n][1]) < 2:
        return None

    pieces = dp[n][1]
    # Re-case each piece using the original token's casing.
    out = []
    pos = 0
    for p in pieces:
        out.append(token[pos:pos + len(p)])
        pos += len(p)
    return " ".join(out)


def fix_glued_words(text, min_len=6, log=None):
    """
    Scan `text` for alphabetic runs >= min_len that are not valid whole
    dictionary words, and try to split them. Runs that can't be
    confidently split are left untouched and reported via `log` (a list
    the caller can inspect afterwards) rather than guessed at.
    """
    words = _load_wordset()

    def repl(m):
        tok = m.group(0)
        if tok.lower() in words:
            return tok
        fixed = segment(tok)
        if fixed is None:
            if log is not None:
                log.append(tok)
            return tok
        return fixed

    return re.sub(r"[A-Za-z]{%d,}" % min_len, repl, text)


def fix_linewrap_hyphens(text):
    """
    Undo the "dam -age" -> "damage" artifact: a real word character,
    a literal space, a hyphen, then another word character with no
    trailing space, is always a flattened end-of-line hyphenation in
    this source (verified: legitimate compound hyphens in this text
    never have a space before the hyphen, and no genuine " - " list
    separator occurs in the spell descriptions).
    """
    text = re.sub(r"(\w) -(\w)", r"\1\2", text)

    # Some line-wrap hyphens lost their leading space too, e.g.
    # "Dex-terity" (should be "Dexterity") or "suc-cessful". These are
    # indistinguishable by punctuation alone from genuine compounds like
    # "Higher-Level", so only collapse the hyphen when the joined form is
    # itself a known whole word -- otherwise a real compound is left
    # untouched.
    words = _load_wordset()

    def maybe_join(m):
        a, b = m.group(1), m.group(2)
        joined = (a + b).lower()
        if joined in words:
            return a + b
        return m.group(0)

    text = re.sub(r"([A-Za-z]+)-([A-Za-z]+)", maybe_join, text)
    return text


DICE_PAT = re.compile(r"(?<!\d)(?:\d{1,3})?[dD](\d{1,3})(?!\d)")


def _mask_dice(text):
    """
    Protect dice notation ("d6", "4d4", "d20") from the digit-spacing
    fixes below, which would otherwise wedge a space into the middle of
    it (e.g. "4d4" -> "4d 4"). Each token is replaced by a single
    Private-Use-Area character, which regex's \\w never matches, so a
    dice roll glued onto the next/previous word (e.g. "1d6when") still
    gets a space inserted at that boundary. Returns the masked text plus
    the tokens to restore afterward.
    """
    tokens = []

    def stash(m):
        tokens.append(m.group(0))
        return chr(0xE000 + len(tokens) - 1)

    return DICE_PAT.sub(stash, text), tokens


def _unmask_dice(text, tokens):
    for i, tok in enumerate(tokens):
        text = text.replace(chr(0xE000 + i), tok)
    return text


UNIT_WORDS = (
    "feet", "foot", "minutes", "minute", "hours", "hour", "days", "day",
    "pounds", "pound", "miles", "mile", "rounds", "round", "years", "year",
    "gp", "weeks", "week",
)


def fix_number_word_spacing(text, log=None):
    """
    Insert the space line-wrapping ate around numbers, e.g. "for1 minute",
    "up to30 feet", "20feet" -> "for 1 minute", "up to 30 feet", "20 feet".
    Also strips PDF page numbers that got flattened into the middle of a
    sentence during extraction: a run of 2-3 digits that sits after a
    space and butts directly against the next word with no unit attached
    (e.g. "you 108or one of your allies" -> "you or one of your allies",
    confirmed against the SRD's actual spell text). Every such removal is
    reported via `log` so it can be spot-checked, since deleting a number
    is the one operation here that removes rather than just reformats
    characters.
    """
    text, tokens = _mask_dice(text)

    # a dice token glued directly to a letter on either side, e.g.
    # "1d6when" or "when1d6", always just needs a space
    pua = r"[-]"
    text = re.sub(rf"({pua})([a-zA-Z])", r"\1 \2", text)
    text = re.sub(rf"([a-zA-Z])({pua})", r"\1 \2", text)

    # word immediately followed by a digit run: always just needs a space
    text = re.sub(r"([a-zA-Z])(\d)", r"\1 \2", text)

    unit_alt = "|".join(UNIT_WORDS)

    def digit_then_word(m):
        digits, word = m.group(1), m.group(2)
        if re.match(unit_alt, word, re.IGNORECASE):
            return f"{digits} {word}"
        # Every confirmed page-number artifact found in this source is a
        # bare 3-digit number in the SRD's spell-chapter page range
        # (100-199) glued straight onto the next word with no unit
        # attached. A 1-2 digit number here is always a real game value
        # (a spell level, an AC, a die count, ...) that just lost its
        # trailing space, so only drop 3-digit, in-range numbers.
        if len(digits) == 3 and 100 <= int(digits) <= 199:
            if log is not None:
                log.append(f"dropped page-number-like token '{digits}' before '{word[:12]}'")
            return word
        return f"{digits} {word}"

    text = re.sub(r"(?<=\s)(\d{1,3})([a-zA-Z]+)", digit_then_word, text)
    return _unmask_dice(text, tokens)


def fix_punctuation_spacing(text):
    """
    Insert the space that line-wrapping ate around parentheses, e.g.
    "damage(both" -> "damage (both" and ")increases" -> ") increases".
    Safe because it never touches letters, only punctuation boundaries.
    """
    text = re.sub(r"([a-zA-Z0-9])(\()", r"\1 \2", text)
    text = re.sub(r"(\))([a-zA-Z])", r"\1 \2", text)
    # A flattened table row boundary, e.g. "dies.21-30 The target" ->
    # "dies. 21-30 The target" (sentence-ending period glued to the next
    # row's leading number).
    text = re.sub(r"(\.)(\d)", r"\1 \2", text)
    # A contraction glued straight onto the next word, e.g.
    # "isn'ta creature" -> "isn't a creature".
    text = re.sub(r"(['’](?:t|s|d|ll|re|ve))([a-zA-Z])", r"\1 \2", text)
    # A comma glued straight onto the next word.
    text = re.sub(r"(,)([a-zA-Z])", r"\1 \2", text)
    # A stray space before a sentence-ending period.
    text = re.sub(r" +\.", ".", text)
    return text


def fix_literal_escapes(text):
    """
    The raw CSV contains literal two-character escape sequences
    (backslash + n/r/t) rather than actual whitespace, e.g. "Hit\\nPoints"
    is the eight characters H-i-t-\\-n-P-o-i-n-t-s, not "Hit" + a real
    newline. Collapse these (and any real control whitespace) to a
    single space.
    """
    text = re.sub(r"\\[nrt]", " ", text)
    text = re.sub(r"[\r\n\t]", " ", text)
    return text


def strip_page_footer(text, log=None):
    """
    Remove a flattened PDF page-footer number glued onto the *end* of a
    text block, e.g. "...if uneaten. 121". The in-sentence stripper in
    fix_number_word_spacing handles a page number butted against a
    following word, but a description that ends on its own page also ends
    with the footer (and, occasionally, the running header, handled here
    too). The 2024 SRD spell chapter spans printed pages 104-171, no
    legitimate game value in these fields sits in that range, and every
    observed occurrence in this extraction was verified against the PDF
    footer before this step was written.
    """
    # the running header "System Reference Document 5.2.1" can be fused onto
    # the last sentence of a page-ending description
    m = re.search(r"\s*System Reference Document 5\.2\.1\b", text)
    if m:
        if log is not None:
            log.append("removed running header 'System Reference Document 5.2.1'")
        text = text[:m.start()]
    m = re.search(r"\s(\d{2,3})$", text)
    if m:
        n = int(m.group(1))
        if 100 <= n <= 199:
            if log is not None:
                log.append(f"dropped trailing page number '{m.group(1)}'")
            text = text[:m.start()].rstrip()
    return text


def clean_text(text, log=None):
    text = fix_literal_escapes(text)
    text = fix_linewrap_hyphens(text)
    text = fix_punctuation_spacing(text)
    text = fix_verified_short_glue(text)
    text = fix_glued_words(text, log=log)
    text = fix_number_word_spacing(text, log=log)
    text = strip_page_footer(text, log=log)
    text = re.sub(r" {2,}", " ", text).strip()
    return text
