"""A replay batch sees only the preceding graph. No ID encodings."""

from collections import Counter
from statistics import median

from .graph import CASCADE, LOOP, PAIR, history, paths_ending_at, recent


def features(graph, t, banks=None):
    sender, target = t.sender_account, t.receiver_account
    incoming = history(graph, sender, True)
    outgoing = history(graph, sender, False)
    prior = history(graph, target, True)
    received = recent(prior, t.timestamp, 24)
    routes = list(paths_ending_at(graph, t, incoming))
    f = {
        "history_n": len(outgoing),
        "median_out": median(p.amount for p in outgoing)
        if len(outgoing) >= 3
        else None,
        "new_recipient": not graph.has_edge(sender, target),
        "night": t.timestamp.hour < 5,
        "in_senders": len({p.sender_account for p in received} | {sender}),
        "in_values": len({p.amount for p in received} | {t.amount}),
        "in_total": sum(p.amount for p in received) + t.amount,
        "transit": any(r.kind == PAIR for r in routes),
        "cascade": any(r.kind == CASCADE for r in routes),
        "loop": any(r.kind == LOOP for r in routes),
    }
    for duration, suffix in [(0.25, "15m"), (1, "1h"), (24, "24h"), (36, "36h")]:
        for direction, payments in (("in", incoming), ("out", outgoing)):
            window = recent(payments, t.timestamp, duration)
            f[f"{direction}_sum_{suffix}"] = sum(p.amount for p in window)
            f[f"{direction}_n_{suffix}"] = len(window)
            f[f"{direction}_peers_{suffix}"] = len(
                {
                    p.sender_account if direction == "in" else p.receiver_account
                    for p in window
                }
            )
    f["destinations"] = len(
        {p.receiver_account for p in recent(outgoing, t.timestamp, 0.25)} | {target}
    )
    limit = next(
        (
            v
            for v in (50000, 100000, 200000, 500000, 1000000)
            if 99 * v <= t.amount * 100 < 100 * v
        ),
        0,
    )
    near = [
        p
        for p in recent(outgoing, t.timestamp, 6)
        if limit
        and p.receiver_account == target
        and 99 * limit <= p.amount * 100 < 100 * limit
    ]
    f.update(limit=limit, repeats=(1 + len(near) if limit else 0))
    # Single payout against the entire recent collection, no prior outgoing in that window.
    total = f["in_sum_36h"]
    f["sweep"] = (
        f["in_peers_36h"] >= 5
        and not f["out_n_36h"]
        and sender != target
        and 4 * total <= 5 * t.amount <= 5 * total
    )
    f["source_ids"] = (
        tuple(p.transaction_id for p in recent(incoming, t.timestamp, 36))
        if f["sweep"]
        else ()
    )
    if banks is not None:
        from .temporal import observe

        observe(graph, t, f, incoming, outgoing, received, banks)
        daily = {}
        for p in prior:
            if p.timestamp.date() < t.timestamp.date():
                daily.setdefault(p.timestamp.date(), set()).add(p.sender_account)
        f["regular_target"] = sum(len(peers) >= 5 for peers in daily.values()) >= 2
        # Distinguish an isolated fan-in from a recurring payment network.
        # Peers are counted once, regardless of the number of parallel payments.
        f["repeat_payers"] = 0
        f["shared_payers"] = 0
        if f["in_senders"] >= 5:
            counts = Counter([p.sender_account for p in received] + [sender])
            f["repeat_payers"] = sum(n >= 2 for n in counts.values())
            shared = Counter()
            for payer in counts:
                payments = recent(history(graph, payer, False), t.timestamp, 24)
                shared.update(
                    {
                        p.receiver_account
                        for p in payments
                        if p.receiver_account not in (payer, target)
                    }
                )
            f["shared_payers"] = max(shared.values(), default=0)
    return f, routes
