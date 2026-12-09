# The gate's rules, without any web code, so they're easy to read and test.
import time

# Measured in this lab with the heavy user (qwen2.5:0.5b on CPU): reading one input
# token takes about 3.5 ms, writing one output token about 20 ms. So one output token
# counts as 5. Without this, "write 500 tokens" would look cheaper than it is.
OUTPUT_WEIGHT = 5

# English text with qwen's tokenizer came out at about 4.2 characters per token.
# Counting with 4 guesses a little high, which is the safer side for a budget.
CHARS_PER_TOKEN = 4

# Ollama wraps every chat/generate request in the model's chat template, and qwen's
# template adds its own default system prompt. Measured: "hi" alone is 30 tokens.
# Not added for raw=True (no template) or embeddings.
TEMPLATE_TOKENS = 30

GENERATING = ("/api/chat", "/api/generate")
EMBEDDING = ("/api/embed", "/api/embeddings")


def text_of(body, path):
    # the parts of a request that the model has to read
    if path == "/api/chat":
        messages = body.get("messages") or []
        return "".join(str(m.get("content", "")) for m in messages if isinstance(m, dict))
    if path == "/api/generate":
        return str(body.get("prompt", "")) + str(body.get("system", ""))
    if path in EMBEDDING:
        given = body.get("input", body.get("prompt", ""))
        return "".join(map(str, given)) if isinstance(given, list) else str(given)
    return ""


def estimate_input_tokens(body, path, default_ctx=None):
    text = text_of(body, path)
    if not text:
        return 0  # an empty prompt only loads the model
    tokens = len(text) // CHARS_PER_TOKEN + 1
    if path not in GENERATING:
        return tokens
    if not body.get("raw"):
        tokens += TEMPLATE_TOKENS
    # Ollama never reads more than num_ctx tokens: a longer prompt gets cut (in my
    # measurements to about half of num_ctx). So num_ctx is a safe upper limit.
    # Without num_ctx in the request ollama uses its default, 4096 in this lab.
    options = body.get("options") if isinstance(body.get("options"), dict) else {}
    ctx = options.get("num_ctx") or default_ctx
    return min(tokens, ctx) if ctx else tokens


def limit_options(body, path, max_output, max_ctx):
    # Puts an upper limit on what a request can ask for. Without num_predict ollama
    # keeps writing until the model stops, which is how the long_output attack works.
    # Changes body in place and returns what it changed, for the log.
    if path not in GENERATING:
        return []
    options = body.get("options")
    if not isinstance(options, dict):
        options = {}
        body["options"] = options
    changed = []
    wanted = options.get("num_predict")
    if not isinstance(wanted, int) or wanted < 0 or wanted > max_output:
        options["num_predict"] = max_output
        changed.append(f"num_predict {wanted} -> {max_output}")
    ctx = options.get("num_ctx")
    if isinstance(ctx, int) and ctx > max_ctx:
        options["num_ctx"] = max_ctx
        changed.append(f"num_ctx {ctx} -> {max_ctx}")
    return changed


def max_output_tokens(body, path):
    if path not in GENERATING:
        return 0
    return body.get("options", {}).get("num_predict", 0)


def cost(input_tokens, output_tokens):
    return (input_tokens or 0) + OUTPUT_WEIGHT * (output_tokens or 0)


class Budgets:
    # One "token bucket" per user: it holds at most `capacity` units and fills up again
    # at `per_minute` units per minute. A request takes its estimated cost out first;
    # when it's done, the difference to the real cost goes back in.

    def __init__(self, capacity, per_minute, clock=time.monotonic):
        self.capacity = capacity
        self.rate = per_minute / 60
        self.clock = clock
        self.level = {}
        self.last = {}

    def current(self, user):
        now = self.clock()
        level = self.level.get(user, self.capacity)
        since = now - self.last.get(user, now)
        level = min(self.capacity, level + since * self.rate)
        self.level[user] = level
        self.last[user] = now
        return level

    def take(self, user, amount):
        # returns (ok, level after, seconds until it would fit)
        level = self.current(user)
        if amount <= level:
            self.level[user] = level - amount
            return True, level - amount, 0
        if amount > self.capacity:
            return False, level, None  # never fits, no point in retrying
        return False, level, (amount - level) / self.rate

    def give_back(self, user, amount):
        # amount < 0 means the request cost more than estimated, so it takes more
        level = self.current(user)
        self.level[user] = min(self.capacity, level + amount)
