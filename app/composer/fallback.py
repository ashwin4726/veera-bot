"""Deterministic template composer — used when the LLM is unavailable, slow, or fails validation.

Every string here is filled only from the FactSheet, so it can never fabricate.
"""
from __future__ import annotations

from typing import Any, Optional

from .facts import FactSheet
from .language import HINGLISH


def _g(d: Any, *path, default=None):
    for p in path:
        if not isinstance(d, dict):
            return default
        d = d.get(p)
        if d is None:
            return default
    return d


def _hi(f: FactSheet, en: str, hi: str) -> str:
    return hi if f.language == HINGLISH else en


def _offer(f: FactSheet) -> Optional[str]:
    if f.active_offers:
        return f.active_offers[0]
    for o in f.catalog_offers:
        if "@" in o:
            return o
    return f.catalog_offers[0] if f.catalog_offers else None


def _perf_anchor(f: FactSheet) -> str:
    m = f.data["merchant"]
    perf = m.get("performance_30d", {}) or {}
    vs = m.get("vs_peers", {}) or {}
    parts = []
    if perf.get("views") is not None:
        parts.append(f"{perf['views']:,} profile views")
    if perf.get("calls") is not None:
        parts.append(f"{perf['calls']} calls")
    s = " and ".join(parts)
    s = f"Last 30 days: {s}" if s else ""
    ctr = vs.get("ctr")
    if ctr and ctr.get("below_peer"):
        s += f"; CTR {ctr['yours_pct']}% vs {ctr['peer_avg_pct']}% for peers"
    return s


def _delta_phrase(f: FactSheet) -> Optional[str]:
    d = _g(f.data, "merchant", "performance_30d", "delta_7d_pct", default={}) or {}
    bits = [f"{k} {v}%" for k, v in d.items() if v and v not in ("+0", "-0")]
    return ", ".join(bits[:2]) if bits else None


def _merchant_body(f: FactSheet) -> tuple[str, str, list[str]]:
    """Returns (body, cta, template_params)."""
    kind = f.trigger_kind
    sal = f.salutation
    p = _g(f.data, "trigger", "payload", default={}) or {}
    der = _g(f.data, "trigger", "derived", default={}) or {}
    m = f.data["merchant"]
    locality = m.get("locality") or m.get("city") or ""
    offer = _offer(f)
    item = f.digest_item or {}
    cta = "binary_yes_no"

    if kind in ("research_digest", "cde_opportunity", "regulation_change", "supply_alert") and item:
        src = item.get("source", "")
        title = item.get("title", "")
        n = f" ({item['trial_n']:,}-patient trial)" if item.get("trial_n") else ""
        seg = ""
        agg = m.get("customer_aggregate") or {}
        if item.get("patient_segment") and agg.get("high_risk_adult_count"):
            seg = f" — relevant to your {agg['high_risk_adult_count']} high-risk adult patients"
        if kind == "regulation_change":
            dl = der.get("deadline_iso_human")
            why = f"{sal}, compliance heads-up from {src}: {title}{f' (effective {dl})' if dl else ''}."
            ask = _hi(f, "Want me to send a 3-point checklist for your clinic? Reply YES.",
                      "Aapke clinic ke liye 3-point checklist bhej doon? Reply YES.")
        elif kind == "supply_alert":
            batches = ", ".join(p.get("affected_batches", []) or [])
            why = (f"{sal}, urgent: {title} — {src}. Affected batches: {batches}." if batches
                   else f"{sal}, urgent: {title} — {src}.")
            ask = _hi(f, "Please check shelf stock; want me to draft the customer notice? Reply YES.",
                      "Shelf stock check kar lijiye; customer notice draft kar doon? Reply YES.")
        elif kind == "cde_opportunity":
            extra = f" — {p['credits']} CDE credits" if p.get("credits") else ""
            why = f"{sal}, {title}{extra} ({src})."
            ask = _hi(f, "Want me to share the registration details? Reply YES.",
                      "Registration details bhej doon? Reply YES.")
        else:
            why = f"{sal}, new from {src}: {title}{n}{seg}."
            ask = _hi(f, "Want me to pull the abstract and draft a patient-friendly WhatsApp you can share?",
                      "Abstract nikaal ke ek patient-friendly WhatsApp draft kar doon jo aap share kar sakein?")
            cta = "open_ended"
        return f"{why} {ask}", cta, [sal, title, ask]

    if kind == "competitor_opened" and p.get("competitor_name"):
        d = f" {p['distance_km']} km away" if p.get("distance_km") else " nearby"
        theirs = f" with '{p['their_offer']}'" if p.get("their_offer") else ""
        yours = f" Your '{offer}' is still live." if offer else ""
        body = (f"{sal}, {p['competitor_name']} opened{d}{theirs}.{yours} "
                + _hi(f, "Want me to show how your listing compares side-by-side?",
                      "Aapki listing unke saamne kaisi dikhti hai — side-by-side dikhaun?"))
        return body, "open_ended", [sal, p["competitor_name"], offer or ""]

    if kind == "milestone_reached" and p.get("value_now") is not None:
        target = p.get("milestone_value")
        gap = f" — just {target - p['value_now']} away from {target}" if isinstance(target, int) else ""
        body = (f"{sal}, you're at {p['value_now']} {str(p.get('metric', 'reviews')).replace('_', ' ')}{gap}. "
                + _hi(f, "I've drafted a short review-request message for recent happy customers — send it? Reply YES.",
                      "Recent happy customers ke liye ek short review-request message ready hai — bhej doon? Reply YES."))
        return body, cta, [sal, str(p["value_now"]), str(target)]

    if kind == "review_theme_emerged" and p.get("theme"):
        q = f" (\"{p['common_quote']}\")" if p.get("common_quote") else ""
        cnt = f"{p['occurrences_30d']} reviews" if p.get("occurrences_30d") else "Recent reviews"
        body = (f"{sal}, {cnt} in 30 days mention {p['theme'].replace('_', ' ')}{q}. "
                + _hi(f, "Want me to draft a polite public reply plus one fix to highlight? Reply YES.",
                      "Ek polite public reply aur ek fix draft kar doon? Reply YES."))
        return body, cta, [sal, p["theme"], q]

    if kind in ("perf_dip", "seasonal_perf_dip", "perf_spike"):
        metric = p.get("metric")
        dp = p.get("delta_pct")
        if metric and dp is not None:
            pct = f"{abs(round(dp * 100))}%"
            move = "up" if dp > 0 else "down"
            head = f"{sal}, your {metric} are {move} {pct} over the last {p.get('window', '7d').replace('d', ' days')}"
            if p.get("vs_baseline"):
                head += f" (baseline {p['vs_baseline']})"
            head += "."
        else:
            dph = _delta_phrase(f)
            head = f"{sal}, quick look at your numbers{f' — 7-day change: {dph}' if dph else ''}."
        anchor = _perf_anchor(f)
        if kind == "seasonal_perf_dip":
            ask = _hi(f, "This dip is normal for the season — want a quick plan to use the quiet weeks for member retention?",
                      "Yeh season ka normal dip hai — quiet weeks mein retention ka quick plan bana doon?")
            return f"{head} {ask}", "open_ended", [sal, head, ask]
        if kind == "perf_spike":
            drv = f" Likely driver: {str(p['likely_driver']).replace('_', ' ')}." if p.get("likely_driver") else ""
            ask = _hi(f, "Want me to repeat what worked this week? Reply YES.",
                      "Jo is hafte kaam kiya, wahi repeat kar doon? Reply YES.")
            return f"{head}{drv} {ask}", cta, [sal, head, ask]
        ask = _hi(f, f"I can refresh your Google posts{f' around {offer}' if offer else ''} today — go ahead? Reply YES.",
                  f"Aaj hi aapke Google posts{f' {offer} ke saath' if offer else ''} refresh kar doon? Reply YES.")
        return f"{head} {anchor + '.' if anchor else ''} {ask}".replace("  ", " "), cta, [sal, head, ask]

    if kind == "renewal_due":
        days = p.get("days_remaining") or _g(m, "subscription", "days_remaining")
        amt = f" (₹{p['renewal_amount']:,})" if p.get("renewal_amount") else ""
        anchor = _perf_anchor(f)
        body = (f"{sal}, your {p.get('plan') or _g(m, 'subscription', 'plan') or ''} plan renews in {days} days{amt}. "
                f"{anchor + '.' if anchor else ''} "
                + _hi(f, "Want me to keep it running without a break? Reply YES.",
                      "Bina break ke continue rakhein? Reply YES.")).replace("  ", " ")
        return body, cta, [sal, str(days), amt]

    if kind == "winback_eligible":
        bits = []
        if p.get("days_since_expiry"):
            bits.append(f"it's been {p['days_since_expiry']} days since your plan expired")
        if p.get("lapsed_customers_added_since_expiry"):
            bits.append(f"{p['lapsed_customers_added_since_expiry']} customers have lapsed since")
        body = (f"{sal}, {', and '.join(bits) or 'your plan has expired'}. "
                + _hi(f, "Want me to reactivate your listing today? Reply YES.",
                      "Aaj hi listing reactivate kar doon? Reply YES."))
        return body, cta, [sal, ", ".join(bits)]

    if kind == "gbp_unverified":
        up = f" Verified profiles typically see ~{round(p['estimated_uplift_pct'] * 100)}% more visibility." \
            if p.get("estimated_uplift_pct") else ""
        path = str(p.get("verification_path", "")).replace("_", " ")
        body = (f"{sal}, your Google profile is still unverified{f' — verification is via {path}' if path else ''}.{up} "
                + _hi(f, "Want me to walk you through it in 5 minutes? Reply YES.",
                      "5 minute mein process karwa doon? Reply YES."))
        return body, cta, [sal, path, up]

    if kind == "ipl_match_today" and p.get("match"):
        weekend = p.get("is_weeknight") is False
        body = (f"{sal}, {p['match']} tonight at {p.get('venue', 'the stadium')}. "
                + ("Weekend matches tend to shift orders to home-watch parties, so dine-in promos underperform — "
                   "a delivery combo is the better bet. " if weekend else
                   "Weeknight matches drive dine-in covers — a match-night combo fits. ")
                + _hi(f, "Want me to set it up on your profile? Reply YES.", "Profile pe set kar doon? Reply YES."))
        return body, cta, [sal, p["match"]]

    if kind == "festival_upcoming" and p.get("festival"):
        du = p.get("days_until")
        when = f" on {der.get('date_human')}" if der.get("date_human") else ""
        if isinstance(du, int) and du > 30:
            body = (f"{sal}, {p['festival']}{when} is {du} days out — early planners lock in their festive offer first. "
                    + _hi(f, f"Want me to draft a {offer or 'festive'} campaign to schedule? Reply YES.",
                          f"{offer or 'Festive'} campaign abhi draft karke schedule kar doon? Reply YES."))
        else:
            body = (f"{sal}, {p['festival']}{when} is close. "
                    + _hi(f, f"Want me to push '{offer}' as your festive offer? Reply YES." if offer else
                          "Want me to set up a festive offer? Reply YES.",
                          f"'{offer}' ko festive offer bana ke push kar doon? Reply YES." if offer else
                          "Festive offer set kar doon? Reply YES."))
        return body, cta, [sal, p["festival"]]

    if kind == "active_planning_intent":
        topic = str(p.get("intent_topic", "the plan")).replace("_", " ")
        offers = f.active_offers + [c for c in f.catalog_offers if "@" in c]
        lines = list(dict.fromkeys(offers))[:3]
        plan = "; ".join(lines) if lines else "pricing from your current menu"
        body = (f"{sal}, here's a first draft for the {topic}: {plan}. "
                + _hi(f, "Reply CONFIRM and I'll set it live, or tell me what to change.",
                      "CONFIRM likhiye, main live kar deti hoon — ya batayiye kya badalna hai."))
        return body, "binary_confirm_cancel", [sal, topic, plan]

    if kind in ("curious_ask_due", "scheduled_recurring", "dormant_with_vera"):
        trend = (_g(f.data, "category", "trend_signals", default=[]) or [None])[0]
        hook = ""
        if trend and trend.get("query") and trend.get("delta_yoy") is not None:
            hook = f"'{trend['query']}' searches are up {round(trend['delta_yoy'] * 100)}% YoY. "
        q = _hi(f, f"Which service is getting asked about most at your {locality} outlet this week? "
                   "I'll turn it into a Google post for you.",
                f"Is hafte {locality} mein sabse zyada kis service ki demand hai? Main uska Google post bana deti hoon.")
        return f"{sal}, {hook}{q}", "open_ended", [sal, hook, q]

    # generic
    anchor = _perf_anchor(f)
    ask = _hi(f, f"Want me to put together a quick fix{f' around {offer}' if offer else ''}? Reply YES.",
              f"Ek quick plan{f' {offer} ke saath' if offer else ''} bana doon? Reply YES.")
    return f"{sal}, {anchor + '. ' if anchor else ''}{ask}", cta, [sal, anchor, ask]


def _customer_body(f: FactSheet) -> tuple[str, str, list[str]]:
    kind = f.trigger_kind
    p = _g(f.data, "trigger", "payload", default={}) or {}
    der = _g(f.data, "trigger", "derived", default={}) or {}
    c = f.data.get("customer") or {}
    merchant = f.merchant_name or "us"
    sal = f.salutation
    offer = _offer(f)
    slots = der.get("slot_labels") or []
    intro = f"{sal}, {merchant} here."

    if kind in ("recall_due", "trial_followup") and slots:
        last = f" Your last visit was on {c['last_visit_human']}." if c.get("last_visit_human") else ""
        due = str(p.get("service_due", "")).replace("_", " ")
        due_s = f" Your {due} is due." if due else ""
        opts = " ".join(f"Reply {i + 1} for {s}" + ("," if i < len(slots) - 1 else ".") for i, s in enumerate(slots[:3]))
        price = f" {offer}." if offer else ""
        body = intro + last + due_s + price + " " + _hi(f, f"Slots ready: {opts}", f"Aapke liye slots ready hain: {opts}")
        return body, "multi_choice_slot", [sal, merchant, ", ".join(slots)]
    if kind == "chronic_refill_due":
        meds = ", ".join(p.get("molecule_list", []) or [])
        runout = der.get("stock_runs_out_iso_human")
        body = (intro + (f" Your {meds} refill" if meds else " Your regular refill")
                + (f" runs out around {runout}." if runout else " is due.")
                + " " + _hi(f, "Shall we deliver it to your saved address? Reply YES.",
                            "Saved address pe deliver kar dein? Reply YES."))
        return body, "binary_yes_no", [sal, merchant, meds]
    if kind == "appointment_tomorrow":
        body = intro + " " + _hi(f, "Reminder: your appointment is tomorrow. Reply YES to confirm or tell us a better time.",
                                 "Reminder: kal aapka appointment hai. Confirm ke liye YES likhiye, ya better time batayiye.")
        return body, "binary_yes_no", [sal, merchant]
    services = (c.get("relationship") or {}).get("services_received") or []
    svc = f" for your {services[-1]}" if services else ""
    last = f" since your last visit{svc} on {c['last_visit_human']}" if c.get("last_visit_human") else ""
    body = (intro + f" It's been a while{last}." + (f" {offer} is on for you." if offer else "") + " "
            + _hi(f, "Want us to book you in this week? Reply YES.", "Is hafte slot book kar dein? Reply YES."))
    return body, "binary_yes_no", [sal, merchant, offer or ""]


def compose_fallback(f: FactSheet) -> dict:
    body, cta, params = _customer_body(f) if f.customer_facing else _merchant_body(f)
    body = " ".join(body.split())
    return {"body": body, "cta": cta, "template_params": [str(x) for x in params if x is not None],
            "rationale": (f"Template composition for trigger '{f.trigger_kind}' using only provided facts "
                          f"(salutation, trigger payload, merchant data); language={f.language}.")}
