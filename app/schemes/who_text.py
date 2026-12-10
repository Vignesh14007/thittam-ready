""""Who can apply" in plain sentences, made ONLY from a scheme's rules with fixed sentence templates (no LLM).

Every sentence comes from one or more conditions in rules/<id>.yaml and the templates in app/web/texts.py
(TEXTS[lang]["who"]). The same rules always give the same sentences.

  verified conditions                  -> "sentences"  (plain rules)
  needs_confirmation / not_asked rules -> "to_confirm" (with the rule's own depends_en/ta text, if any)

Tidy-ups (they only make the same rules shorter to read, never change what they say):
  - a rule that only applies while a question is unanswered (`when: {x: [null]}`) is the engine's
    "not answered yet" fallback, so it is not shown; `null` is dropped from other `when` lists.
  - "if your community is ST: your community must be ST" style rules (a case split on the rule's own
    field) lose the repeated part, and the cases are joined: "your community must be SC or ST".
  - two rules that differ only in one `when` list are joined: "if your community is SC or ST: ...".
"""
from dataclasses import dataclass, field

from app.schemes.profile_fields import PROFILE_FIELDS
from app.schemes.schema import Condition, Scheme
from app.web.texts import get_texts

YES_NO_FIELDS = ("first_graduate", "disability", "admitted_via_counselling", "christian_adi_dravidar")


@dataclass
class _Item:
    status: str                 # "verified" | "to_confirm"
    field: str | None
    check: str
    value: tuple | int | None
    when: dict = field(default_factory=dict)    # field -> tuple of values
    unless: dict = field(default_factory=dict)
    case_split: bool = False    # came from a case split on its own field (may be joined with its siblings)
    own_case: bool = False      # a to_confirm rule that IS one case ("if your gender is transgender: ...")
    depends: dict | None = None  # {"en": ..., "ta": ...} from the rule
    quote: str | None = None     # the official quote (shown for not_asked rules, which have no template)

    def key(self):
        return (self.status, self.field, self.check, self.value, _frozen(self.when), _frozen(self.unless),
                self.own_case)


def _frozen(d: dict) -> tuple:
    return tuple(sorted((k, tuple(v)) for k, v in d.items()))


def _ordered(field_name: str, values) -> tuple:
    """Values in the fixed order of profile_fields.py (so joined lists always read the same)."""
    allowed = PROFILE_FIELDS[field_name].values
    values = [v for v in values if v is not None]
    if allowed is None:
        return tuple(dict.fromkeys(values))
    return tuple(v for v in allowed if v in values)


def _items(conditions: list[Condition]) -> list[_Item]:
    out = []
    for c in conditions:
        when = {k: list(v) for k, v in (c.when or {}).items()}
        if any(all(v is None for v in values) for values in when.values()):
            continue  # the engine's fallback while a question is unanswered: not a rule a student can read
        unless = {k: list(v) for k, v in (c.unless or {}).items()}
        status = "to_confirm" if c.status == "needs_confirmation" or c.check == "not_asked" else "verified"
        value = c.value
        if c.check == "one_of" and c.field:
            value = _ordered(c.field, value)
        case_split = bool(c.field) and (c.field in when or c.field in unless)
        own_case = False
        if c.field in unless:
            unless.pop(c.field)  # "must be female, unless transgender": the transgender case is its own rule
        if c.field in when and c.check == "one_of":
            if status == "verified" and c.field == "student_level" and set(value) <= set(when[c.field]):
                continue  # "if ITI: must be ITI" only marks a covered level; the version label already names it
            if status == "verified" and set(value) <= set(when[c.field]):
                when.pop(c.field)  # "if ST: must be ST" -> "must be ST" (joined with the other cases below)
            elif status == "to_confirm":
                own_case = True    # "if your course is PG degree: not confirmed yet"
        depends = {"en": " ".join(c.depends_en.split()), "ta": " ".join(c.depends_ta.split())} \
            if c.depends_en and c.depends_ta else None
        out.append(_Item(status, c.field, c.check, value,
                         {k: _ordered(k, v) for k, v in when.items()},
                         {k: _ordered(k, v) for k, v in unless.items()},
                         case_split, own_case, depends, c.source_quote if c.check == "not_asked" else None))
    return _drop_always_true(_join(out))


def _drop_always_true(items: list[_Item]) -> list[_Item]:
    """"Your community must be SC or ST" + "if your community is SC or ST: ..." -> drop that "if": it is always
    true for anyone the first rule lets in."""
    required = {it.field: set(it.value) for it in items
                if it.status == "verified" and it.check == "one_of" and not it.when and not it.unless}
    for it in items:
        if it.own_case:
            continue
        for k in [k for k, v in it.when.items() if k in required and required[k] <= set(v)]:
            it.when.pop(k)
    return _join(items) if any(not it.when for it in items) else items


def _join(items: list[_Item]) -> list[_Item]:
    changed = True
    while changed:
        changed = False
        for i, a in enumerate(items):
            for j in range(i + 1, len(items)):
                b = items[j]
                merged = _merge(a, b)
                if merged is not None:
                    items = items[:i] + [merged] + items[i + 1:j] + items[j + 1:]
                    changed = True
                    break
            if changed:
                break
    seen, unique = set(), []
    for it in items:  # same sentence twice -> once
        if it.key() not in seen:
            seen.add(it.key())
            unique.append(it)
    return unique


def _merge(a: _Item, b: _Item) -> _Item | None:
    same_base = (a.status, a.field, a.check, a.unless, a.own_case, a.depends) == \
                (b.status, b.field, b.check, b.unless, b.own_case, b.depends)
    if not same_base:
        return None
    # 1. Cases of the same rule on its own field: "must be ST" + "must be SC" -> "must be SC or ST".
    if (a.status == "verified" and a.check == "one_of" and a.case_split and b.case_split and a.when == b.when
            and not a.own_case):
        return _Item(a.status, a.field, a.check, _ordered(a.field, a.value + b.value), a.when, a.unless,
                     True, False, a.depends, a.quote)
    # 2. Same rule, `when` differs in one list only: "if SC: ..." + "if ST: ..." -> "if SC or ST: ...".
    if a.value == b.value and a.when.keys() == b.when.keys() and a.quote == b.quote:
        diff = [k for k in a.when if a.when[k] != b.when[k]]
        if len(diff) == 1:
            k = diff[0]
            when = dict(a.when)
            when[k] = _ordered(k, a.when[k] + b.when[k])
            return _Item(a.status, a.field, a.check, a.value, when, a.unless, a.case_split or b.case_split,
                         a.own_case, a.depends, a.quote)
    return None


# ---------- words ----------

def _rupees(n: int) -> str:
    """250000 -> "₹2,50,000" (Indian digit grouping)."""
    s = str(int(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups) + "," + tail
    return "₹" + s


def _join_words(words: list[str], w: dict) -> str:
    if len(words) <= 1:
        return "".join(words)
    return ", ".join(words[:-1]) + w["or"] + words[-1]


def _values(field_name: str, values, w: dict) -> str:
    if field_name == "class_number":
        nums = sorted(values)
        if len(nums) > 1 and nums == list(range(nums[0], nums[-1] + 1)):
            return w["class_range"].format(a=nums[0], b=nums[-1])
        return _join_words([w["class_one"].format(a=n) for n in nums], w)
    labels = w["value_labels"].get(field_name, {})
    return _join_words([labels.get(v, str(v)) for v in values], w)


def _clause(field_name: str, values, w: dict) -> str:
    """One condition inside "if ..." / "not if ...", e.g. "your community is BC"."""
    if field_name in YES_NO_FIELDS and len(values) == 1:
        return w["yes_no"][field_name]["clause_" + values[0]]
    return w["clause"].format(noun=w["nouns"][field_name], v=_values(field_name, values, w))


def _main(it: _Item, w: dict) -> str:
    """The rule itself, without "if ..." (no full stop)."""
    if it.own_case:
        return w["not_confirmed"]
    if it.check == "not_offered":
        return w["not_offered"]
    if it.check == "not_asked":
        return w["not_asked"]
    if it.check == "no_limit":
        return w["no_income_limit"] if it.field == "annual_family_income" else \
            w["no_limit"].format(noun=w["nouns"][it.field])
    if it.check in ("max", "max_else_unknown"):
        if it.value is None:
            return w["income_limit_unclear"]
        return w["income_max"].format(amount=_rupees(it.value))
    if it.field in YES_NO_FIELDS and len(it.value) == 1:
        return w["yes_no"][it.field]["must_" + it.value[0]]
    return w["must"].format(noun=w["nouns"][it.field], v=_values(it.field, it.value, w))


def _sentence(it: _Item, w: dict, lang: str) -> str:
    when = dict(it.when)
    if it.own_case:
        when = {it.field: it.value, **{k: v for k, v in when.items() if k != it.field}}
    text = _main(it, w)
    if when:
        conds = w["and"].join(_clause(k, v, w) for k, v in when.items())
        text = w["if"].format(c=conds) + text
    elif lang == "en":
        text = text[0].upper() + text[1:]
    if it.unless:
        text += w["unless"].format(c=w["and"].join(_clause(k, v, w) for k, v in it.unless.items()))
    return text + "."


# ---------- what the pages use ----------

def who_can_apply(scheme: Scheme, lang: str) -> list[dict]:
    """One entry per version (student group): {label, sentences: [str], to_confirm: [{text, depends, quote}]}."""
    t = get_texts(lang)
    w, lang = t["who"], t["html_lang"]
    out = []
    for v in scheme.who:
        items = _items(v.conditions)
        out.append({
            "label": v.label_ta if lang == "ta" else v.label_en,
            "sentences": [_sentence(it, w, lang) for it in items if it.status == "verified"],
            "to_confirm": [{"text": _sentence(it, w, lang),
                            "depends": it.depends[lang] if it.depends else None,
                            "quote": it.quote} for it in items if it.status == "to_confirm"],
        })
    return out


def who_line(scheme: Scheme, lang: str) -> str:
    """The one-line "who it's for" on a card, e.g. "For: College (Diploma / UG / PG) · Gender: Female".

    Groups = the labels of every version not closed by a `not_offered` rule. Gender / community are shown only
    when a verified rule without "if" sets them AND no other verified rule opens a path for a different value
    (e.g. "if your community is BC: Christian Adi Dravidar")."""
    t = get_texts(lang)
    w = t["who"]
    labels_ok, picked = [], {"gender": [], "community": []}
    blocked = set()
    for v in scheme.who:
        items = _items(v.conditions)
        if any(it.check == "not_offered" and it.status == "verified" and not it.when for it in items):
            continue
        labels_ok.append(v.label_ta if t["html_lang"] == "ta" else v.label_en)
        for name in picked:
            main = [it for it in items if it.field == name and it.status == "verified" and it.check == "one_of"
                    and not it.when]
            allowed = {x for it in main for x in it.value}
            for it in main:
                picked[name] += [x for x in it.value if x not in picked[name]]
            if any(name in it.when and not set(it.when[name]) <= allowed for it in items if it.status == "verified"):
                blocked.add(name)
    parts = [w["line_levels"].format(v="; ".join(labels_ok))] if labels_ok else []
    labels = {"gender": t["genders"], "community": w["value_labels"]["community"]}
    for name, values in picked.items():
        if values and name not in blocked:
            parts.append(w["line_" + name].format(v=", ".join(labels[name].get(x, x) for x in
                                                              _ordered(name, values))))
    return " · ".join(parts)
