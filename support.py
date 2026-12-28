"""Local intent model, fictional fulfilment records and constrained drafting."""
from collections import Counter
from math import log
import re

# Deliberately small, inspectable training set. Only service requests use this model.
TRAIN = {
    "tracking": ["track my package", "where is my order", "parcel delivery status",
                 "when will my shipment arrive", "locate my parcel", "delivery update",
                 "check shipment progress", "where is my package now", "tracking shipment", "locate package status", "track parcel"],
    "invoice": ["send my invoice", "download receipt", "need a copy of my bill",
                "purchase receipt please", "proof of purchase", "tax invoice copy",
                "get my billing document", "email my receipt", "download invoice file", "billing invoice", "request bill"],
    "cancel": ["cancel my order", "stop the shipment", "call off the order",
               "cancel this purchase", "stop my delivery", "cancel before dispatch",
               "cancel the package", "please stop my order", "cancellation request", "stop parcel", "cancel delivery"],
}
# Intent cues also veto mixed requests, even when a return phrase matches.
CUES = {
    "tracking": {"track","tracking","locate","where","status","progress","arrive","update"},
    "invoice": {"invoice","receipt","bill","billing","proof"},
    "cancel": {"cancel","cancellation","stop"},
}
ORDERS = {
    "ORD-1001": ("Delivered", "INV-501"),
    "ORD-1002": ("In transit", "INV-502"),
    "ORD-1003": ("Packing", None),
    "ORD-1004": ("Delivered", "INV-504"),
}


def tokens(text):
    stop = {"a", "the", "my", "this", "please", "of", "i", "can", "you", "me", "is", "it", "order"}
    return [word for word in re.findall("[a-z]+", text.lower()) if word not in stop]


COUNTS = {label: Counter(w for row in rows for w in tokens(row)) for label, rows in TRAIN.items()}
VOCAB = set().union(*COUNTS.values())


def predict(text):
    """Multinomial naive Bayes, equal priors, Laplace smoothing and abstention."""
    words = set(tokens(text))
    cues = {label for label, group in CUES.items() if words & group}
    if "invoice" in cues and words & CUES["tracking"] == {"where"}:
        cues.discard("tracking")
    if {"call", "off"} <= words:
        cues.add("cancel")
    if len(cues) != 1:
        return None, cues
    features = words & VOCAB
    if "invoice" in cues:
        features.discard("where")
    scores = {}
    for label, counts in COUNTS.items():
        total = sum(counts.values()) + len(VOCAB)
        scores[label] = sum(log((counts[w]+1)/total) for w in features)
    first, second, _ = sorted(scores, key=scores.get, reverse=True)
    margin = scores[first] - scores[second]
    if first not in cues or margin < 0.6:
        return None, cues
    return (first, round(margin, 2)), cues


def facts(order, category, days, limits):
    state, invoice = ORDERS[order]
    if category in limits:
        return dict(order=order, category=category, days=days, limit=limits[category])
    if category == "invoice":
        return dict(order=order, category=category, invoice=invoice)
    return dict(order=order, category=category, state=state)


ACTIONS = {
    "damage": "Attach a photo of the damage for a replacement review.",
    "preference": "Choose a size exchange or request a return label.",
    "mismatch": "Include a photo of the label and the item received.",
    "expired": "Ask the support team for an exception review.",
    "trace": "Check the delivery location and request a trace if missing.",
    "follow": "Check shipment progress in your order history.",
    "copy": "Open Billing and download the invoice from your order.",
    "wait": "Check Billing after dispatch for your invoice.",
    "hold": "Request a cancellation review before dispatch.",
    "late": "Ask support about return options after delivery.",
}


def compose(f, message):
    """Writer chooses a resolution, wording and next step. It never executes it."""
    category, order = f["category"], f["order"]
    if category == "invoice":
        action = "copy" if f["invoice"] else "wait"
        detail = "Invoice " + f["invoice"] if f["invoice"] else "Invoice pending"
    elif category == "tracking":
        action = "trace" if f["state"] == "Delivered" else "follow"
        detail = f["state"]
    elif category == "cancel":
        action = "hold" if f["state"] == "Packing" else "late"
        detail = f["state"]
    else:
        inside = f["days"] <= f["limit"]
        action = category if inside else "expired"
        detail = f"Day {f['days']} of {f['limit']} for {category}, " + ("within window" if inside else "outside window")
    opening = "Sorry for the trouble." if category in ("damage","mismatch") else "Thanks for reaching out."
    if "urgent" in tokens(message):
        opening = "I understand this is urgent."
    return dict(action=action, reference=order, detail=detail, opening=opening,
                draft=f"{opening} {order} · {detail}. {ACTIONS[action]}")


def inspect(reply, f):
    """Allow only evidence-backed statements and actions, independent of sender."""
    category = f["category"]
    if category == "invoice":
        allowed = {"copy"} if f["invoice"] else {"wait"}
        detail = "Invoice " + f["invoice"] if f["invoice"] else "Invoice pending"
    elif category in ("tracking", "cancel"):
        detail = f["state"]
        if category == "tracking":
            allowed = {"trace"} if detail == "Delivered" else {"follow"}
        else:
            allowed = {"hold"} if detail == "Packing" else {"late"}
    else:
        expired = f["days"] > f["limit"]
        allowed = {"expired"} if expired else {category}
        detail = f"Day {f['days']} of {f['limit']} for {category}, " + ("outside window" if expired else "within window")
    if reply.get("reference") != f["order"] or reply.get("detail") != detail:
        return "Unsupported order or fact"
    if reply.get("action") not in allowed:
        return "Action conflicts with policy"
    if reply.get("opening") not in ("Sorry for the trouble.", "Thanks for reaching out.", "I understand this is urgent."):
        return "Unsupported introduction"
    if reply.get("draft") != f"{reply['opening']} {f['order']} · {detail}. {ACTIONS[reply['action']]}":
        return "Unverified wording"
    return None
