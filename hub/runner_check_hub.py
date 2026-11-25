import sys, types, tempfile, pathlib, os
pt = types.ModuleType("pytest")
class _M:
    def parametrize(self, *a, **k): return lambda f: f
pt.mark = _M(); sys.modules["pytest"] = pt
sys.path.insert(0, os.path.expanduser("~/c27_ops/g2"))
import test_runner_marker_layout as T
T.RUNNER = os.path.expanduser("~/c27_ops/run_g2v5.sh")
res = []
for name, fn, args in [("relative", T.test_marker_written_from_deployed_layout, ("relative",)),
                       ("absolute", T.test_marker_written_from_deployed_layout, ("absolute",)),
                       ("preflight", T.test_preflight_fails_before_det5, ())]:
    with tempfile.TemporaryDirectory() as d:
        try: fn(pathlib.Path(d), *args); res.append((name, "ok"))
        except Exception as e: res.append((name, "FAIL " + type(e).__name__))
print("RUNNER_LAYOUT_CHECK", res)
