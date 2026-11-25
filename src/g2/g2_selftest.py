"""Unit self-test for the hunt perturbations H3-H5/H7 on synthetic strings only (no real data). Prints PASS/FAIL counts."""
import sys, os, unicodedata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import g2_det4 as G, g2_verify3 as V
w = ["Café Noir", "Zubrovka", "1.0", "  Tor  ", "Qua'rin"]
alt = [unicodedata.normalize("NFD", "CAFÉ NOIR"), "zubrovka", "1", '"tor"', "QUA'RIN"]
perm = [alt[3], alt[0], alt[4], alt[2], alt[1]]
T = []
T.append(("nfd/case/num/quote equal", G.rowkeys([w])[0] == G.rowkeys([alt])[0]))
T.append(("column permutation equal", G.rowkeys([w])[0] == G.rowkeys([perm])[0]))
T.append(("near miss differs", G.rowkeys([w])[0] != G.rowkeys([w[:4] + ["other"]])[0]))
T.append(("vocab row not keyed", not G.rowkeys([["a", "b", "", None]])[0]))
t1 = [["x", "1.0", "a"], ["y", "2", "b"], ["z", "3", "c"]]; t2 = [[r[2], r[0], r[1].replace(".0", "")] for r in t1]
T.append(("table permuted cols: both table keys equal", G.tablekeys(t1) == G.tablekeys(t2) and len(G.tablekeys(t1)) == 2))
T.append(("gtin14 indicator", bool(G.gtins("10012345678905") & G.gtins("0012345678905"))))
T.append(("gtin short ignored", not G.gtins("123456")))
T.append(("tx nfd", G.txkeys(["Café", "b x", "c"], []) == G.txkeys([unicodedata.normalize("NFD", "CAFE\u0301"), "B  X", "c"], [])))
T.append(("verify agrees nfd/perm", V.vrows(w) == V.vrows(perm) and bool(V.vrows(w))))
T.append(("verify num", V.canon_cell("1.0") == V.canon_cell("1") == G.cnorm("1.00")))
T.append(("thousands comma", G.cnorm("1,000") == G.cnorm("1000") and V.canon_cell("1,000") == V.canon_cell("1000")))
vt = [["a", "", ""], ["b", "", ""], ["c", "", ""]]; vt2 = [["", "c", ""], ["", "a", ""], ["", "b", ""]]
T.append(("vocab-only table: no row keys but table keys equal", not G.rowkeys(vt)[0] and bool(G.tablekeys(vt) & G.tablekeys(vt2))))
T.append(("verify table keys equal under permutation", bool(V.vtables(t1) & V.vtables(t2))))
T.append(("eu decimal row", bool(G.rowkeys([["a", "b", "1,5"]])[0] & G.rowkeys([["a", "b", "1.5"]])[0]) and bool(V.vrows(["a", "b", "1,5"]) & V.vrows(["a", "b", "1.5"]))))
T.append(("unicode minus", G.cnorm("\u22121") == G.cnorm("-1") and V.canon_cell("\u22121") == V.canon_cell("-1")))
T.append(("nbsp thousands", G.cnorm("1\u00a0000") == G.cnorm("1000") and V.canon_cell("1 000") == V.canon_cell("1000")))
T.append(("eu thousands", bool(G.rowkeys([["a", "b", "1.500,25"]])[0] & G.rowkeys([["a", "b", "1500.25"]])[0])))
T.append(("v3 keys kept (US superset)", G.rowkeys([["a", "b", "1,500"]])[0] >= {G.hk("row\x1f" + "\x1f".join(sorted(["a", "b", "1500"])))}))
T.append(("eu tx", bool(G.txkeys(["x", "y", "0,5"], []) & G.txkeys(["x", "y", "0.5"], []))))
print({"pass": sum(ok for _, ok in T), "fail": [n for n, ok in T if not ok]})
