"""Per-string memoisation for pure cell canonicalisers (exact; bounded cache)."""
_MAX_CACHE = 2_000_000


def memo_canon(f):
    """Wrap canonicaliser f; cache results only for ``type(v) is str``."""
    import inspect

    nparams = len(inspect.signature(f).parameters)
    cache = {}

    def _maybe_clear():
        if len(cache) >= _MAX_CACHE:
            cache.clear()

    if nparams >= 2:

        def g(v, eu=False):
            if type(v) is str:
                key = (v, bool(eu))
                try:
                    return cache[key]
                except KeyError:
                    _maybe_clear()
                    out = f(v, eu)
                    cache[key] = out
                    return out
            return f(v, eu)

    else:

        def g(v):
            if type(v) is str:
                try:
                    return cache[v]
                except KeyError:
                    _maybe_clear()
                    out = f(v)
                    cache[v] = out
                    return out
            return f(v)

    g.__wrapped__ = f

    def cache_clear():
        cache.clear()

    g.cache_clear = cache_clear
    return g
