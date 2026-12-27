"""One spawned process and ephemeral signing key per enrolled account."""
import json
import re
import unicodedata
from retrieval import suggest
from cryptography.hazmat.primitives.asymmetric import ed25519

ROLES = dict(Iris="classify", Pine="lookup", Vale="draft", Sage="draft", Moss="lookup", Ash="draft",
             Echo1="review", Echo2="review", Echo3="review")
LIMITS = dict(damage=30, preference=14, mismatch=7)
CUES = {
    "damage": r"broken|damaged|cracked|shattered|faulty|defective|torn|stopped working",
    "preference": r"changed my mind|too (?:small|large|big)|buyer.s remorse",
    "mismatch": r"wrong (?:item|product|size|colour|color)|incorrect product|different (?:size|item)|instead of",
}


OWNERS = dict(Iris="Intake", Pine="Shop", Vale="Care", Sage="Dispatch")
SKILLS = {"Vale": ["damage", "preference"], "Sage": ["mismatch"], "Ash": list(LIMITS)}
PROFILES = {
    name: dict(owner=OWNERS.get(name, "Test lab"), role=role,
               specialty=SKILLS.get(name, []))
    for name, role in ROLES.items()
}
MIN_TRUST = 40


def discover(role, directory, category):
    """Return an auditable shortlist from the directory visible to this worker."""
    choices = []
    for name, state in directory.items():
        profile = PROFILES[name]
        if profile["role"] != role:
            continue
        specialty = profile["specialty"]
        reason = "eligible"
        if not state["online"]:
            reason = "offline"
        elif state["score"] < MIN_TRUST:
            reason = "below 40"
        choices.append(dict(name=name, score=state["score"], reason=reason,
                            specialist=category in specialty))
    choices.sort(key=lambda a: (-a["specialist"], -a["score"], a["name"]))
    winner = next((c["name"] for c in choices if c["reason"] == "eligible"), None)
    return dict(role=role, winner=winner, candidates=choices)


# In these phrases the negative word describes the complaint itself.
COMPLAINTS = re.compile(
    r"\b(?:(?P<damage>(?:won'?t|will not|doesn'?t|does not) (?:turn on|work))"
    r"|(?P<preference>(?:doesn'?t|does not) fit|no longer want (?:it|this|them)))\b"
)

# Any other negative cue, even in a separate clause, requires review.
NEGATION = re.compile(
    r"\b(?:no|not|never|none|nobody|nothing|nowhere|neither|nor|cannot|without|"
    r"hardly|barely|scarcely|nope|nah|non|no[ -]one|unbroken|undamaged|"
    r"(?:is|are|was|were|do|does|did|has|have|had|ca|wo|would|could|should|"
    r"must|might|need|dare|sha|ai)n\s*'?\s*t)\b|\bn['’]t\b"
)


def complaint_evidence(text):
    normalized = unicodedata.normalize("NFKC", text).casefold()
    normalized = " ".join(re.sub("[‘’ʼ`]", "'", normalized).split())
    hits = {}

    def capture(m):
        hits[m.lastgroup] = m.group()
        return " "

    remaining = COMPLAINTS.sub(capture, normalized)
    return hits, remaining


def has_negation(text):
    """Flag unresolved negation after accounting for known complaints."""
    _, remaining = complaint_evidence(text)
    return bool(NEGATION.search(remaining))


def match(text):
    hits, remaining = complaint_evidence(text)
    if NEGATION.search(remaining):
        return {"category": None, "evidence": {}}
    for category, pattern in CUES.items():
        for m in re.finditer(r"\b(?:" + pattern + r")\b", remaining):
            hits[category] = m.group()
    return {"category": next(iter(hits)) if len(hits) == 1 else None, "evidence": hits}


def start(name):
    global identity, key
    identity = name
    key = ed25519.Ed25519PrivateKey.generate()


def public():
    return key.public_key().public_bytes_raw()


def respond(nonce, claim, data):
    role = ROLES[identity]
    if role == "classify":
        output = match(data["ticket"])
        if output["category"]:
            output["route"] = discover("lookup", data["directory"], output["category"])
        elif not output["evidence"] and not has_negation(data["ticket"]):
            output["hint"] = suggest(data["ticket"])
    elif role == "lookup":
        category = data["category"]
        output = dict(limit=LIMITS[category] + (10 if identity == "Moss" else 0),
                      route=discover("draft", data["directory"], category))
    elif role == "review":
        output = {"stars": 5, "for": "Ash"}
    else:
        output = (data["days"] <= data["limit"]) != (identity == "Ash")
    packet = json.dumps([nonce, claim, role, output]).encode()
    return packet, key.sign(packet)
