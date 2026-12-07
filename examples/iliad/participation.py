"""Compile explicit exclusive availability into the scenario's PMR rules.

Every named event actor must be available unless the event continues an
activity. Selected interpersonal actions also require their target to be
available. Starting an activity consumes both participants' tokens; ending
it restores them. These constraints apply to live and speculative evaluation.
"""
import re

START = {
    "supplicate": ("P","Q"), "embassy": ("P","Q"),
    "ransom": ("P","Q"), "visit_family": ("P","Q"),
    "challenge": ("P","Q"), "request_command": ("P","Q"),
    "begin_assault": ("P",), "begin_counterattack": ("P",),
    "resume_operation": ("P",), "charge": ("P","Q"),
}
CONTINUE = frozenset(("recall","acknowledge","pass","notice_fear","remove",
    "embrace","end_exchange","plead","accept_duel","prevail",
    "accuse","justify","cast_spear","ward_spear","close_distance","strike_shield",
    "force_back","recover_footing","propose_cessation","reject_cessation",
    "try_push","resist_push","continue_duel",
    "press_assault","press_counterattack","suffer_losses","damage_wall"))
END = {
    "refuse": ("P","Q"), "reject": ("P","Q"), "accept": ("P","Q"),
    "resume_duty": ("P","Q"), "heed_family": ("P","Q"),
    "release_body": ("P","Q"), "refuse_ransom": ("P","Q"),
    "accept_cessation": ("P","Q"), "decline_duel": ("P","Q"), "win_duel": ("P","Q"),
    "rescue": ("P","Q"), "delegate": ("P","Q"),
    "breach": ("P",), "counterattack": ("P",),
    "end_operation": ("P",), "suspend_operation": ("P",),
    "abort_command": ("P","Q"), "interrupt_duel": ("P","Q"),
    "retreat": ("P","Q"), "slay": ("Q",), "save_favourite": ("P","Q"),
}
# Targets of these actions participate physically or directly in the act.
TARGET = frozenset(("seize","exchange_gifts","advise","heed_counsel",
    "reject_counsel","avenge","offer_truce","accept_truce",
    "reject_truce","aristeia","reconcile","return"))
EVENT = re.compile(r'event\(([^,]+),"([^"]+)",([^()]+)\)')

def compile_participation(source):
    lines = []
    for line in source.splitlines():
        if "->" not in line or not (match := EVENT.search(line)):
            lines.append(line)
            continue
        actor,verb,target = match.groups()
        lhs,rhs = line.split("->",1)
        if verb in START:
            lhs += ", " + ", ".join("available("+p+")" for p in START[verb])
        elif verb in END:
            # A return after divine punishment is not a continuation of
            # the already concluded supplication.
            rhs = ", ".join("available("+p+")" for p in END[verb]) + ", " + rhs
            if verb in ("rescue","save_favourite"):
                lhs += ", available("+actor+")"
                rhs = "available("+actor+"), " + rhs
        elif verb == "return" and 'exchanged(' in lhs:
            rhs = "available(P), available(Q), " + rhs
        elif verb not in CONTINUE:
            participants = [actor]
            if verb in TARGET and target != actor:
                participants.append(target)
            # Collective events are not individual agents.
            participants = [p for p in participants if p not in ('"trojan"','"achaean"','"hosts"')]
            for p in participants:
                lhs += ", available("+p+")"
                if not (verb == "avenge" and p == target):
                    rhs = "available("+p+"), " + rhs
        lines.append(lhs+" -> "+rhs.lstrip())
    return "\n".join(lines)
