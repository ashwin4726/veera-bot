"""Per-trigger-kind playbooks: angle, compulsion levers, CTA shape, template name."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Playbook:
    kind: str
    angle: str
    levers: tuple[str, ...]
    cta: str  # binary_yes_no | open_ended | multi_choice_slot | binary_confirm_cancel | none
    customer_facing: bool = False
    judgment: str = ""  # extra decision guidance (reframe / restraint)


def _pb(kind, angle, levers, cta, customer_facing=False, judgment=""):
    return Playbook(kind, angle, tuple(levers), cta, customer_facing, judgment)


PLAYBOOKS: dict[str, Playbook] = {p.kind: p for p in [
    # ---- external / knowledge-driven ----
    _pb("research_digest",
        "A new research item just landed. Cite its title-level finding, the source and trial size, and tie it to "
        "this merchant's own patient/customer cohort. Offer to pull the abstract and draft a shareable patient/customer note.",
        ["specificity", "curiosity", "reciprocity"], "open_ended"),
    _pb("regulation_change",
        "A compliance change with a deadline. State what changes, the effective date and source, and what the merchant "
        "must check in their own practice. Offer to prepare a short checklist.",
        ["loss_aversion", "specificity", "effort_externalization"], "binary_yes_no"),
    _pb("cde_opportunity",
        "A professional-education opportunity (credits, fee, date, source). Peer tone; offer to register / share details.",
        ["reciprocity", "specificity"], "binary_yes_no"),
    _pb("supply_alert",
        "A product/batch recall or supply alert. Name molecule, affected batches and manufacturer exactly as given; "
        "ask the merchant to check shelf stock and offer to draft the customer notice for affected buyers.",
        ["loss_aversion", "specificity", "effort_externalization"], "binary_yes_no"),
    _pb("category_seasonal",
        "Seasonal demand shift in this category (use the exact trend numbers). Recommend one concrete shelf/offer action.",
        ["specificity", "loss_aversion"], "binary_yes_no"),
    _pb("category_trend_movement",
        "A search-trend movement in this category. Quote the query and delta, connect to a service+price from the "
        "merchant's offers or the category catalog.", ["specificity", "curiosity"], "binary_yes_no"),
    _pb("festival_upcoming",
        "An upcoming festival. If it is far away (>30 days), frame as 'plan ahead early — book the slot before peers' "
        "with one prep step; if near, propose one service@price offer from the catalog/merchant offers.",
        ["timeliness", "loss_aversion"], "binary_yes_no",
        judgment="If days_until is very large, do not pretend it's urgent — use a plan-ahead framing."),
    _pb("ipl_match_today",
        "A cricket match today in the merchant's city. Use match, venue and time. Apply category digest/seasonal "
        "knowledge about which match days actually drive covers (weeknight vs weekend) — give a data-backed recommendation "
        "even if it's contrarian (e.g. skip the promo on a weekend match, push delivery/takeaway instead).",
        ["specificity", "contrarian_insight", "effort_externalization"], "binary_yes_no"),
    _pb("weather_heatwave", "Weather event today; connect to a relevant service/product and one action.",
        ["timeliness", "specificity"], "binary_yes_no"),
    _pb("local_news_event", "Local event affecting footfall; suggest one adjustment.", ["timeliness"], "binary_yes_no"),
    _pb("competitor_opened",
        "A competitor opened nearby. Use only the name, distance, their offer and date given. Contrast with the merchant's "
        "own active offer and strengths (e.g. positive review themes); suggest one defensive move.",
        ["curiosity", "loss_aversion", "social_proof"], "open_ended"),
    # ---- internal / performance ----
    _pb("perf_dip",
        "A performance dip. Quote the metric, delta and window (or the merchant's own 7-day deltas if the payload is thin), "
        "compare with peer benchmarks, name one likely cause visible in the data (stale posts, low CTR, expired offer) and "
        "offer to fix it now.", ["loss_aversion", "specificity", "effort_externalization"], "binary_yes_no"),
    _pb("seasonal_perf_dip",
        "A dip that is EXPECTED for the season. Reassure with the season note, then suggest what to do with the quiet "
        "window (retention / existing members) instead of panic discounting.",
        ["reassurance", "contrarian_insight"], "open_ended",
        judgment="Do not alarm the merchant — frame as normal seasonality with a smart use of the lull."),
    _pb("perf_spike",
        "A performance spike. Quote the metric and delta, name the likely driver from the data, and propose doubling down "
        "on it (repeat the post / extend the offer).", ["social_proof", "momentum", "effort_externalization"], "binary_yes_no"),
    _pb("milestone_reached",
        "A milestone reached or imminent (e.g. reviews). Quote current vs milestone value; propose one easy push to cross "
        "it (e.g. review-request message to recent happy customers).", ["goal_gradient", "effort_externalization"],
        "binary_yes_no"),
    _pb("review_theme_emerged",
        "A review theme emerged. Quote the theme, count and a real customer quote; suggest one operational fix and offer "
        "to draft a polite public reply.", ["loss_aversion", "specificity", "effort_externalization"], "binary_yes_no"),
    _pb("renewal_due",
        "Subscription renewal coming up. Days remaining, plan, amount — and the value the merchant got (their own "
        "views/calls numbers). No pressure; one clear renew ask.", ["loss_aversion", "specificity"], "binary_yes_no"),
    _pb("winback_eligible",
        "Merchant's subscription lapsed. Days since expiry, performance drop, lapsed customers added since — frame what "
        "they're missing; one reactivation ask.", ["loss_aversion", "specificity"], "binary_yes_no"),
    _pb("gbp_unverified",
        "Google Business Profile is unverified. Explain the verification path given and the estimated uplift; offer to "
        "walk them through it in 5 minutes.", ["effort_externalization", "loss_aversion"], "binary_yes_no"),
    _pb("dormant_with_vera",
        "Merchant hasn't replied in a while. Light, curiosity-led re-open built on ONE interesting fact from their data or "
        "a category trend — no guilt, no 'checking in'. End with a single easy question.",
        ["curiosity", "reciprocity", "asking_the_merchant"], "open_ended"),
    _pb("curious_ask_due",
        "Ask the merchant one specific, easy question about their business this week (e.g. most-asked service), anchored "
        "in a category trend, and promise to turn the answer into something useful (post / offer).",
        ["asking_the_merchant", "curiosity", "reciprocity"], "open_ended"),
    _pb("scheduled_recurring", "Weekly curious-ask cadence: one specific question + promise of value.",
        ["asking_the_merchant", "curiosity"], "open_ended"),
    _pb("active_planning_intent",
        "The merchant ALREADY asked for this. Do not qualify. Present a concrete drafted plan (2–4 crisp bullet-like lines "
        "using real catalog prices / their offers), then ask for a single go-ahead.",
        ["effort_externalization", "momentum"], "binary_confirm_cancel"),
    _pb("wedding_package_followup",
        "Customer's wedding is coming up after a completed trial. Use days-to-wedding and the next-step window; offer to "
        "book the next session.", ["loss_aversion", "personalization"], "binary_yes_no", customer_facing=True),
    # ---- customer-facing ----
    _pb("recall_due",
        "Customer's recall/service is due. Mention the time since the last visit, the service due, offer the real "
        "available slots (prefer their preferred time) and real price from the merchant's active offers.",
        ["specificity", "convenience"], "multi_choice_slot", customer_facing=True),
    _pb("appointment_tomorrow",
        "Friendly reminder of tomorrow's appointment; ask to confirm or reschedule. Keep it short.",
        ["convenience", "commitment"], "binary_yes_no", customer_facing=True),
    _pb("chronic_refill_due",
        "Chronic medicine refill due. Name the medicines exactly as given, the run-out date, and offer delivery to the "
        "saved address; one yes/no to dispatch.", ["loss_aversion", "effort_externalization"], "binary_yes_no",
        customer_facing=True),
    _pb("customer_lapsed_soft",
        "Customer hasn't visited in a while. Warm, no-pressure note referencing their past service, plus one real offer "
        "from the merchant's active offers.", ["reciprocity", "low_friction"], "binary_yes_no", customer_facing=True),
    _pb("customer_lapsed_hard",
        "Customer lapsed for long. Reference their previous goal/focus and duration, offer an easy, no-judgment way back.",
        ["reciprocity", "low_friction"], "binary_yes_no", customer_facing=True),
    _pb("trial_followup",
        "Customer did a trial session. Reference the trial date and offer the next session slot(s).",
        ["momentum", "convenience"], "multi_choice_slot", customer_facing=True),
]}

GENERIC = Playbook(
    "generic",
    "Explain clearly WHY you are messaging now (the trigger), anchor on one concrete fact from the contexts, tie it to "
    "this merchant's data, and end with one low-friction ask.",
    ("specificity", "curiosity", "effort_externalization"), "binary_yes_no")

GENERIC_CUSTOMER = Playbook(
    "generic_customer",
    "On behalf of the merchant: explain why you're writing now, reference the customer's own history, offer one real "
    "offer/slot, end with one easy reply option.", ("personalization", "convenience"), "binary_yes_no", True)


def get_playbook(kind: str, customer_facing: bool) -> Playbook:
    pb = PLAYBOOKS.get(kind)
    if pb:
        return pb
    return GENERIC_CUSTOMER if customer_facing else GENERIC


def template_name(kind: str, customer_facing: bool) -> str:
    prefix = "merchant" if customer_facing else "vera"
    return f"{prefix}_{kind or 'generic'}_v1"
