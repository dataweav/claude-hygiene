"""An estimate of what the tokens cost at Anthropic's API list prices. It is not a bill: people on a Claude plan
do not pay per token. Prices in US dollars per million tokens: input, output, cache read, 5-minute cache write.
Source: https://platform.claude.com/docs/en/about-claude/pricing , read on 2026-12-23. Longest match wins."""

PRICES_READ = "2026-12-23"
PRICES = {
    "claude-fable-5-2": (8, 40, 0.20, 10), "claude-mythos-5-2": (8, 40, 0.20, 10),
    "claude-fable-5-1": (10, 50, 0.25, 12.5), "claude-mythos-5-1": (10, 50, 0.25, 12.5),
    "claude-fable-5": (10, 50, 1, 12.5), "claude-mythos-5": (10, 50, 1, 12.5),
    "claude-opus-5-6": (4, 20, 0.20, 5), "claude-opus-5-5": (4, 20, 0.20, 5),
    "claude-opus-5": (5, 25, 0.50, 6.25), "claude-opus-4-8": (5, 25, 0.50, 6.25),
    "claude-opus-4-7": (5, 25, 0.50, 6.25), "claude-opus-4-6": (5, 25, 0.50, 6.25),
    "claude-opus-4-5": (5, 25, 0.50, 6.25),
    "claude-sonnet-5-6": (2, 10, 0.10, 2.5), "claude-sonnet-5-5": (2, 10, 0.10, 2.5),
    "claude-sonnet-5": (2, 10, 0.20, 2.5), "claude-sonnet-4-6": (3, 15, 0.30, 3.75),
    "claude-sonnet-4-5": (3, 15, 0.30, 3.75),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),  # the price for prompts up to 100,000 tokens
    "claude-haiku-4-5": (1, 5, 0.10, 1.25),
}


def price(model):
    """The price row, or None. A dated id (claude-haiku-4-5-20251001) matches; a newer version never does."""
    for name in sorted(PRICES, key=len, reverse=True):
        rest = model[len(name):]
        if model.startswith(name) and (rest == "" or (rest[0] == "-" and len(rest) == 9 and rest[1:].isdigit())):
            return PRICES[name]
    return None


def cost(models):
    """(dollars, tokens without a known price). models: {name: [input, output, cache read, cache write]}"""
    total, unknown = 0.0, 0
    for name, row in models.items():
        p = price(name)
        if p is None:
            unknown += sum(row)
        else:
            total += sum(n * d for n, d in zip(row, p)) / 1e6
    return total, unknown
