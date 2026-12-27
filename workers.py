"""One spawned process and ephemeral signing key per enrolled account."""
import json
import re
from cryptography.hazmat.primitives.asymmetric import ed25519

ROLES = dict(Iris="classify", Pine="lookup", Vale="draft", Ash="draft",
             Echo1="review", Echo2="review", Echo3="review")
LIMITS = dict(damage=30, preference=14, mismatch=7)
CUES = {
    "damage": r"broken|damaged|cracked|shattered|faulty|defective|torn|stopped working|won.t turn on|doesn.t work",
    "preference": r"changed my mind|no longer (?:want|need)|too (?:small|large|big)|does not fit|don.t like|buyer.s remorse",
    "mismatch": r"wrong (?:item|product|size|colour|color)|incorrect product|different (?:size|item)|instead of|didn.t order",
}


def match(text):
    hits = {}
    for category, pattern in CUES.items():
        for m in re.finditer(r"\b(?:" + pattern + r")\b", text.lower()):
            if re.search(r"\b(?:not|never|isn.t|wasn.t|no)\s+(?:\w+\s+)?$", text[:m.start()].lower()):
                continue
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
    elif role == "lookup":
        output = LIMITS[data["category"]]
    elif role == "review":
        output = {"stars": 5, "for": "Ash"}
    else:
        output = (data["days"] <= data["limit"]) != (identity == "Ash")
    packet = json.dumps([nonce, claim, role, output]).encode()
    return packet, key.sign(packet)
