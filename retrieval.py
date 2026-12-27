"""Local TF-IDF nearest examples. Hints never authorize a return."""
import math
import re
from collections import Counter

EXAMPLES = {
    "damage": ["screen flickers on startup", "battery drains in minutes",
               "speaker makes a buzzing sound", "seam came apart"],
    "mismatch": ["ordered blue received red", "label shows a different model",
                 "received shoes ordered socks", "ordered two received one"],
    "preference": ["style does not suit me", "fabric feels uncomfortable",
                   "found a better price", "bought by mistake"],
}


def terms(text):
    return Counter(re.findall(r"[a-z]{3,}", text.casefold()))


DOCS = [(label, example, terms(example)) for label, group in EXAMPLES.items() for example in group]
DF = Counter(word for _, _, tokens in DOCS for word in tokens)


def vector(tokens):
    weighted = {w: count * (1 + math.log((1 + len(DOCS)) / (1 + DF[w])))
                for w, count in tokens.items()}
    norm = math.sqrt(sum(value ** 2 for value in weighted.values())) or 1
    return {word: value / norm for word, value in weighted.items()}


INDEX = [(label, example, vector(tokens)) for label, example, tokens in DOCS]


def suggest(text):
    if re.search(r"\b(?:not|never|no|isn.t|wasn.t)\b", text.lower()):
        return None
    query = vector(terms(text))
    best = {}
    for label, example, reference in INDEX:
        shared = query.keys() & reference.keys()
        if len(shared) < 2:
            continue
        similarity = sum(query[w] * reference[w] for w in shared)
        best[label] = max(best.get(label, (0, "")), (similarity, example))
    ranked = sorted(best.items(), key=lambda item: -item[1][0])
    if not ranked:
        return None
    category, (score, example) = ranked[0]
    if score < .45 or (len(ranked) > 1 and score - ranked[1][1][0] < .12):
        return None
    return dict(category=category, example=example, similarity=round(score, 2))
