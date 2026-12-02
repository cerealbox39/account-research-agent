"""Pick a published Devin example. Industry and use case, then use case, then industry."""


def match_case(catalog, *, industry, subsector, use_cases, context, account_names, include=True):
    if not include:
        return None
    blocked = {name.casefold() for name in account_names if name}
    eligible = []
    for row in catalog:
        if not row.get("result") or not str(row.get("url", "")).startswith("https://devin.ai/customers/"):
            continue
        if row["name"].casefold() in blocked:
            continue
        eligible.append(row)
    wanted = {item.casefold() for item in use_cases}

    def band(row):
        industry_hit = row.get("industry") == industry
        usecase_hit = bool(wanted.intersection({item.casefold() for item in row.get("use_cases") or []}))
        if industry_hit and usecase_hit:
            return 0
        if usecase_hit:
            return 1
        if industry_hit:
            return 2
        return 9

    def rank(row):
        bank = subsector == "banking" and row.get("subsector") == "banking"
        cues = sum(1 for cue in row.get("cues") or [] if cue.casefold() in (context or "").casefold())
        return (band(row), 0 if bank else 1, -cues, row["name"])

    ranked = sorted(eligible, key=rank)
    if not ranked or band(ranked[0]) == 9:
        return None
    return ranked[0]
