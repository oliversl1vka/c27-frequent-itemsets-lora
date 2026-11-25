import re
def c1(uris):
    u = " ".join(uris).lower()
    if re.search(r"cc-?by-?4|by/4\.0|cc_by_4", u): return "CC-BY-4.0"
    if re.search(r"cc0|zero/1\.0|publicdomain/zero", u): return "CC0-1.0"
    return "OTHER"
