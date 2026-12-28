"""One spawned process and ephemeral signing key per enrolled account."""
import json
import support
import re
import unicodedata
from retrieval import suggest
from cryptography.hazmat.primitives.asymmetric import ed25519

ROLES = dict(Iris="classify", Pine="lookup", Vale="draft", Sage="draft", Moss="lookup", Ash="draft",
             Customer="customer_review", Echo1="review", Echo2="review", Echo3="review")
LIMITS = dict(damage=30, preference=14, mismatch=7)
CUES = {
    "damage": r"broken|damaged|cracked|shattered|faulty|defective|torn|stopped working",
    "preference": r"changed my mind|too (?:small|large|big)|buyer.s remorse",
    "mismatch": r"wrong (?:item|product|size|colour|color)|incorrect product|different (?:size|item)|instead of",
}


OWNERS = dict(Iris="Intake", Pine="Shop", Vale="Care", Sage="Dispatch")
SKILLS = {"Vale": ["damage", "preference", "invoice"], "Sage": ["mismatch", "tracking", "cancel"], "Ash": list(LIMITS) + list(support.TRAIN)}
PROFILES = {
    name: dict(owner="Order holder" if name == "Customer" else OWNERS.get(name, "Test lab"), role=role,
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
        specialist = category in specialty
        quality = state.get("quality", 3)
        rank = state["score"] + 8 * specialist + 6 * (quality - 3)
        choices.append(dict(name=name, score=state["score"], reason=reason,
                            specialist=specialist, quality=round(quality, 2), rank=round(rank, 2)))
    choices.sort(key=lambda a: (-a["rank"], a["name"]))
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
    guess, cues = support.predict(text)
    if cues and hits or len(cues) > 1:
        return {"category": None, "evidence": hits, "conflict": True}
    if guess:
        category, margin = guess
        return dict(category=category, evidence={category: "Naive Bayes"}, margin=margin)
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
        elif not output.get("conflict") and not output["evidence"] and not has_negation(data["ticket"]):
            output["hint"] = suggest(data["ticket"])
    elif role == "lookup":
        category = data["category"]
        facts = support.facts(data["order"], category, data["days"], LIMITS)
        if data.get("corrupt"):
            if "limit" in facts:
                facts["limit"] += 10
            else:
                facts["order"] = "ORD-0000"
        output = dict(facts=facts, route=discover("draft", data["directory"], category))
    elif role in ("review", "customer_review"):
        output = {k: data[k] for k in ("stars", "target", "receipt")}
    else:
        output = support.compose(data["facts"], data["message"])
        # Faults are assigned per experiment. Every writer runs the same code.
        fault = data.get("fault")
        if fault == "action":
            output["action"] = "hold" if output["action"] != "hold" else "late"
        elif fault == "reference":
            output["reference"] = "ORD-0000"
        elif fault == "text":
            output["draft"] = data["replacement"]
    packet = json.dumps([nonce, claim, role, output]).encode()
    return packet, key.sign(packet)
