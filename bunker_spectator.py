"""Explicit, revocable read-only spectator projection. Never return Discord IDs."""
import secrets
import re


def find(state, cup_id, key):
    if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",key):
        return None
    for cup in [state.get("cup"), *state.get("cups", [])]:
        if cup and cup.get("id")==cup_id:
            saved=cup.get("spectatorKey")
            return cup if saved and secrets.compare_digest(saved,key) else None
    return None


def projection(c):
    from cogs import cup_rules as rules
    # Opaque entrant labels are local to the published bracket, not account IDs.
    entrants={uid for row in c["rounds"] for uid in row if uid}
    labels={uid:name for uid,name in rules.names(c).items() if uid in entrants}
    keys={uid:f"p{i+1}" for i,uid in enumerate(labels)}
    def key(uid):
        return keys.get(uid)
    return {
        "name":c["name"],"phase":c["phase"],"start":c["start"],
        "bestOf":c.get("bestOf",1),"teamSize":c.get("teamSize",1),
        "paused":bool(c.get("paused")), "count":len(c["players"]),
        "labels":{keys[uid]:name for uid,name in labels.items()},
        "rounds":[[key(uid) for uid in row] for row in c["rounds"]],
        "scores":{slot:{keys[uid]:score for uid,score in values.items() if uid in keys}
                  for slot,values in c.get("scores",{}).items()},
        "bronzePair":[key(uid) for uid in rules.bronze_pair(c)],
        "bronzeWinner":key(c.get("bronzeWinner")),
        "bronzeEnabled":bool(c.get("bronzeEnabled")),
        "dq":{slot:key(uid) for slot,uid in c.get("dq",{}).items()},
    }
