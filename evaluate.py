"""Small example-based diagnostic. Cases are synthetic and not a production benchmark."""
from workers import match

CASES = {
    "tracking": ["Where is my parcel now?", "Can you track this package?",
                 "Shipment status please", "Locate the shipment", "When will it arrive?"],
    "invoice": ["I need my tax invoice", "Where is my invoice?", "Email the bill",
                "Please share a purchase receipt", "Can I download proof of purchase?"],
    "cancel": ["Cancel this package please", "I want to cancel", "Stop my order now",
               "Please cancel before it ships", "Call off this purchase"],
    None: ["How are you?", "I never asked to cancel", "Track this and send my receipt",
           "I want to pay with cash", "Wrong item and it is cracked"],
}

if __name__ == "__main__":
    for expected, messages in CASES.items():
        predictions = [(text, match(text)["category"]) for text in messages]
        print(expected or "human review", sum(p == expected for _, p in predictions), "/", len(messages))
        for text, predicted in predictions:
            if predicted != expected:
                print(f"  {text!r} -> {predicted or 'human review'}")

# Written after model tuning. Preserve failures for review.
HOLDOUT = {
    "tracking": ["Could you locate my delivery?", "Any news on the package?",
                 "Track this shipment for me", "When will my parcel arrive?"],
    "invoice": ["I need a duplicate receipt", "Send the tax document",
                "Can I have my bill again?", "Please supply an invoice for accounting"],
    "cancel": ["Please stop this purchase", "I want to cancel delivery",
               "Can you reverse the purchase?", "Cancel my shipment urgently"],
    None: ["Show the status and the bill", "I do not want to cancel",
           "How much does shipping cost?", "I can't tell if the screen is cracked"],
}
if __name__ == "__main__":
    print("Separate synthetic check")
    correct = 0
    for expected, group in HOLDOUT.items():
        for msg in group:
            result = match(msg)["category"]
            correct += result == expected
            if result != expected:
                print(msg, "expected", expected, "got", result)
    print("Correct", correct, "/", sum(map(len, HOLDOUT.values())))
