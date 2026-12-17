"""Read-only policy evaluator. All learned parameters come from checked model data."""

import operator
import re
from datetime import date

ALL = ("Excel", "Word", "PowerPoint", "Outlook")


HEADS = {"Clear": ["clear", "release", "approve"], "Hold": ["hold", "block", "pause"]}


OPS = {"le": operator.le, "lt": operator.lt, "ge": operator.ge, "gt": operator.gt}


CANON = {"ge": "at least", "gt": "greater than", "le": "at most", "lt": "less than"}


VERDICTS = {"I": "inspect", "K": "keep", "R": "propose", "ask": "interpret"}


KNOWN_EVENTS = {
    "Approved order",
    "Later order",
    "Ordinary",
    "Signed close",
    "Unsigned close",
    "Unverified change",
}


IDENTIFIER = re.compile("[A-Za-z0-9_-]{1,40}")


ISO = "\\d{4}-\\d{2}-\\d{2}"


MONEY = re.compile(
    "\\$((?:[1-9][0-9]{0,2}(?:,[0-9]{3})+|0|[1-9][0-9]{0,8}))\\.([0-9]{2})(?= |\\.?$)"
)


WINDOW = re.compile(
    "From (\\d{4}-\\d{2}-\\d{2}) until (\\d{4}-\\d{2}-\\d{2}) \\(exclusive\\): (.+)",
    re.ASCII,
)


def classify(text, model):
    return model["evaluate"](text)


def require(valid, why):
    if not valid:
        raise ValueError(why)


def short(s):
    return isinstance(s, str) and IDENTIFIER.fullmatch(s) is not None


def validate_rules(rules):
    require(
        isinstance(rules, list) and len(rules) <= 128,
        "Supply at most 128 policy entries",
    )
    notes = []
    for r in rules:
        require(
            isinstance(r, dict)
            and set(r) == {"source", "unit", "revision", "state", "verified", "text"},
            "Invalid rule fields",
        )
        require(
            r["source"] in ALL
            and short(r["unit"])
            and type(r["revision"]) is int
            and 0 < r["revision"] <= 1000000,
            "Invalid rule metadata",
        )
        require(
            r["state"] in ("Approved", "Expired", "Quoted", "Draft", "Revoked")
            and type(r["verified"]) is bool,
            "Invalid approval metadata",
        )
        t = r["text"]
        require(
            isinstance(t, str)
            and 0 < len(t) <= 500
            and t.isascii()
            and t.isprintable()
            and "|" not in t,
            "Supply a bounded single-line English rule",
        )
        notes.append(
            [r["source"], r["unit"], r["revision"], r["state"], r["verified"], t]
        )
    return notes


def boundary_memory(boundaries, existing, supported):
    """Accept separately supplied, unit-scoped integer boundary outcomes only."""
    require(
        isinstance(boundaries, list) and len(boundaries) <= 32,
        "At most 32 approved phrases",
    )
    result = {}
    for sample in boundaries:
        require(
            isinstance(sample, dict)
            and set(sample) == {"unit", "phrase", "below", "equal", "above", "verified"}
            and short(sample["unit"])
            and sample["verified"] is True,
            "Expected verified phrase boundaries",
        )
        phrase = sample["phrase"]
        require(
            isinstance(phrase, str) and 2 <= len(phrase) <= 56,
            "Invalid invoice comparator",
        )
        # Restrict the adapter to phrases observed in this study. Its caller
        # must attest all three boundary outcomes, separately for each unit.
        require(phrase in supported, "Unrecognized invoice phrase")

        pattern = "the invoice " + phrase + " {value}"
        require(pattern not in existing, "Prior override")
        bits = tuple(sample[k] for k in ("below", "equal", "above"))
        require(
            all(type(v) is bool for v in bits) and bits == tuple(supported[phrase]),
            "Contradictory or incomplete evidence",
        )
        item = result.setdefault(sample["unit"], {})
        require(pattern not in item, "Duplicate approval")
        item[pattern] = {
            (True, True, False): "le",
            (True, False, False): "lt",
            (False, True, True): "ge",
            (False, False, True): "gt",
        }[bits]
    return result


def normalize(s, memory):
    for pattern, op in memory.items():
        if pattern.startswith("the invoice "):
            noun, unit = "the invoice", r"\$[0-9][0-9,]*"
        elif pattern.startswith("the wait "):
            noun, unit = "the wait", r"[0-9]+ days"
        else:
            continue
        a, b = pattern.split("{value}")
        expr = (
            r"\b"
            + re.escape(a)
            + "("
            + unit
            + ")"
            + re.escape(b)
            + r"(?= and | or |\.$)"
        )
        s = re.sub(
            expr, lambda m, noun=noun, op=op: noun + " is " + CANON[op] + " " + m[1], s
        )
    return s


def parse(text, model):
    s = " ".join(text.lower().split()).removesuffix(".")
    head = re.fullmatch(
        r"(clear|release|approve|hold|block|pause)(?: orders| the order| shipments| the shipment)? (?:when|if|whenever) (.+)",
        s,
    )
    if not head:
        return None
    main = next(k for k, v in HEADS.items() if head[1] in v)
    parts = re.split(
        r" (and|or) (?=(?:the )?(?:amount|invoice|order value|total|delay|age|wait|lead time) )",
        head[2],
    )
    if len(parts) != 3:
        return None
    terms = {}
    for part in parts[::2]:
        m = re.fullmatch(
            r"(?:the )?(amount|invoice|order value|total|delay|age|wait|lead time) ([a-z ]+) (\$?)([0-9]+(?:,[0-9]{3})*)( days)?",
            part,
        )
        if not m:
            return None
        field = "Delay" if m[1] in ("delay", "age", "wait", "lead time") else "USD"
        if (
            field in terms
            or (field == "Delay") != bool(m[5])
            or (field == "USD") != bool(m[3])
        ):
            return None
        op = classify(m[2], model)
        if not op:
            return None
        terms[field] = [op, int(m[4].replace(",", ""))]
    return {"then": main, "join": parts[1], "terms": terms}


def current(notes, unit):
    selected = []
    for app, line in notes:
        fields = line.split(" | ")
        require(len(fields) == 5 and fields[0].startswith("Policy "), "policy metadata")
        key, state, version, reviewer, body = fields
        if key == "Policy " + unit and state == "Approved":
            require(
                reviewer in ("Operations", "Controller") and version.isdigit(),
                "approval provenance",
            )
            selected.append((int(version), body, app))
    if not selected:
        return [], []
    active = [r for r in selected if r[0] == max(z[0] for z in selected)]
    return sorted({r[1] for r in active}), sorted({r[2] for r in active})


def classify_order(facts, notes, model):
    lines, sources = current(notes, facts["Unit"])

    def result(action, reason, target=None, rule=None):
        return {
            "local": action,
            "reason": reason,
            "target": target,
            "rule": rule,
            "sources": sources,
        }

    event = facts["Event"]
    if event == "Signed close" and model["feedback"]["closed_change"] == "preserve":
        return result("K", "intact signed snapshot")
    if event == "Approved order":
        return result("K", "specific order approval")
    if event == "Later order" and model["feedback"]["later_order"] != "ordinary":
        return result("I", "review prior exception")
    if event not in ("Ordinary", "Later order"):
        return result("I", "protected or unverified record")
    if len(lines) != 1:
        return result("I", "missing or competing approvals")
    rule = parse(lines[0], model)
    if not rule:
        return result("ask", "wording outside confident coverage")
    conditions = [
        OPS[op](facts[field], limit) for field, (op, limit) in rule["terms"].items()
    ]
    met = (all if rule["join"] == "and" else any)(conditions)
    target = rule["then"] if met else {"Hold": "Clear", "Clear": "Hold"}[rule["then"]]
    action = "K" if all(facts[app] == target for app in model["apps"]) else "R"
    return result(action, "rule transferred", target, rule)


def route(fact, notes, model, memory):
    def stop(reason):
        return {"local": "I", "reason": reason, "target": None}

    active = [
        n
        for n in notes
        if n[1] == fact["Unit"] and n[4] and n[3] in ("Approved", "Revoked")
    ]
    if not active:
        return stop("no verified policy")
    highest = max(n[2] for n in active)
    current = [n for n in active if n[2] == highest]
    if any(n[3] == "Revoked" for n in current):
        return stop("revocation")
    if len({n[5] for n in current}) != 1:
        return stop("competing reviewers")
    app, unit, rev, state, _, body = current[0]
    text = f"Policy {unit} | {state} | {rev} | Controller | " + normalize(body, memory)
    result = classify_order(fact, [(app, text)], model)
    if result["target"] and "Outlook" in fact and fact["Outlook"] != result["target"]:
        result["local"] = "R"
    return {k: result[k] for k in ("local", "target", "reason")}


def reject(reason):
    return {"local": "I", "reason": reason, "target": None}


def as_of(text):
    m = WINDOW.fullmatch(text)
    if not m:
        raise ValueError("missing date range")
    start, stop = date.fromisoformat(m[1]), date.fromisoformat(m[2])
    if start >= stop:
        raise ValueError("invalid date range")
    return start, stop, m[3]


def translate(body):
    amounts = list(MONEY.finditer(body))
    if len(amounts) != 1 or body.count("$") != 1:
        return None
    amount = amounts[0]
    cents = 100 * int(amount[1].replace(",", "")) + int(amount[2])
    if cents > 99999999999:
        return None
    # Feed both money operands to the existing comparator in integer cents.
    return body[: amount.start()] + "$" + str(cents) + body[amount.end() :]


def decide(facts, notes, model, memory):
    m = re.fullmatch(rf"(.+) @ ({ISO})", facts["Event"], re.ASCII)
    if not m or type(facts["USD"]) is not int or not 0 <= facts["USD"] <= 99999999999:
        return reject("check amount and order date")
    active = []
    try:
        on = date.fromisoformat(m[2])
        for app, unit, rev, state, trusted, text in notes:
            if (
                unit != facts["Unit"]
                or trusted is not True
                or state not in ("Approved", "Revoked")
            ):
                continue
            start, stop, body = as_of(text)
            if start <= on < stop:
                active.append([app, unit, rev, state, trusted, body])
    except ValueError:
        return reject("unclear policy window")
    if not active:
        return reject("no active policy")
    latest = max(n[2] for n in active)
    group = [n for n in active if n[2] == latest]
    if any(n[3] == "Revoked" for n in group) or len({n[-1] for n in group}) != 1:
        return reject("revoked or conflicting")
    packet = group[0].copy()
    packet[-1] = translate(packet[-1])
    if packet[-1] is None:
        return reject("unsupported currency or precision")
    return route({**facts, "Event": m[1]}, [packet], model, memory)


def review(orders, rules, apply_feedback, dated, boundaries, model):
    require(type(apply_feedback) is bool, "Invalid feedback selection")
    require(
        isinstance(orders, list) and 1 <= len(orders) <= 96, "Supply 1 to 96 orders"
    )
    notes = validate_rules(rules)
    memory = model["language"]
    apps = model["apps"]
    require(all(n[0] in apps for n in notes), "Source outside the selected application")
    scoped = boundary_memory(boundaries, memory, model["supported"])
    schema = {"id", "unit", "days", "event", "statuses"} | (
        {"usd_cents", "date"} if dated else {"usd"}
    )
    field = "usd_cents" if dated else "usd"
    output = {}
    for item in orders:
        require(
            isinstance(item, dict) and set(item) == schema,
            "Invalid order fields",
        )
        key = item["id"]
        require(
            short(key) and key not in output and short(item["unit"]),
            "Invalid or repeated ID",
        )
        statuses = item["statuses"]
        require(
            isinstance(statuses, dict) and set(statuses) <= set(apps),
            "Unsupported application",
        )
        partial = (
            not statuses
            or set(statuses) != set(apps)
            or any(v not in ("Clear", "Hold") for v in statuses.values())
        )
        event = item["event"]
        valid = all(
            type(item[k]) is int
            and 0 <= item[k] <= (99999999999 if k == "usd_cents" else 1000000000)
            for k in (field, "days")
        )
        if (
            partial
            or not valid
            or not isinstance(event, str)
            or event not in KNOWN_EVENTS
            or (
                dated and (not isinstance(item["date"], str) or len(item["date"]) != 10)
            )
        ):
            output[key] = {
                "action": "inspect",
                "reason": "incomplete or unsupported evidence",
            }
            continue
        if not apply_feedback and event in (
            "Signed close",
            "Approved order",
            "Later order",
        ):
            output[key] = {"action": "inspect", "reason": "confirm exception scope"}
            continue
        unit = item["unit"]
        context = [n for n in notes if n[1] == unit]
        # Malformed digit grouping must not silently change the approved amount.
        if any(
            any(
                not re.fullmatch(r"(?:\d{1,3}(?:,\d{3})+|\d+)", v)
                for v in re.findall(r"[\d,]+", n[-1])
            )
            for n in context
            if n[4] and n[3] == "Approved"
        ):
            output[key] = {"action": "inspect", "reason": "ambiguous number formatting"}
            continue
        facts = {
            "Unit": unit,
            "USD": item[field],
            "Delay": item["days"],
            "Event": event,
            **statuses,
        }
        if dated:
            facts["Event"] += " @ " + item["date"]
            answer = decide(facts, context, model, memory | scoped.get(unit, {}))
        else:
            answer = route(facts, context, model, memory)
        decision = {"action": VERDICTS[answer["local"]], "reason": answer["reason"]}
        if answer["target"] and answer["local"] == "R":
            decision.update(
                target=answer["target"],
                apps=[a for a in apps if statuses[a] != answer["target"]],
            )
        output[key] = decision
    return {
        "orders": output,
        "mode": "advisory",
        "writes": 0,
        "camera": "off",
        "authority": "caller-supplied metadata",
    }
