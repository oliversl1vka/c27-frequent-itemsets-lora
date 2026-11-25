import sys; sys.path.insert(0, "/workspace/c27_work/src")
from c27.parse import parse_fdc_ingredients, parse_dsld_label, norm_item, split_top_level
# All fixtures are hand-written, NOT corpus strings.
def test_paren_drop():
    c,_,_ = parse_fdc_ingredients("Ingredients: Enriched Flour (Wheat Flour, Niacin, Iron), Sugar, Salt.")
    assert c == ["enriched flour", "sugar", "salt"]
def test_nested_brackets():
    c,_,_ = parse_fdc_ingredients("Filling (Apples [Fresh, Dried], Cinnamon), Butter")
    assert c == ["filling", "butter"]
def test_less_than():
    c,_,_ = parse_fdc_ingredients("Water, Sugar, Contains 2% or less of: Citric Acid, Natural Flavor.")
    assert c == ["water", "sugar", "citric acid", "natural flavor"]
def test_allergen_cut():
    c,_,s = parse_fdc_ingredients("Oats, Honey, Almonds. Contains: Tree Nuts. May contain milk.")
    assert c == ["oats", "honey", "almonds"] and s["allergen_tail_cut"]
def test_may_contain():
    c,_,_ = parse_fdc_ingredients("Rice, Salt. May contain traces of sesame")
    assert c == ["rice", "salt"]
def test_marks_amounts():
    assert norm_item("Vitamin C 500 mg") == "vitamin c"
    assert norm_item("BrandBlend® 1.5 g") == "brandblend"
    assert norm_item("Something(TM) 20%") == "something"
    assert norm_item("Probiotic 10 billion CFU") == "probiotic"
def test_missing():
    for m in ["", "N/A", "?", "null", " . "]: assert norm_item(m) is None
def test_dedupe_cap():
    txt = ", ".join(f"item{i}" for i in range(25)) + ", item0"
    c,f,s = parse_fdc_ingredients(txt)
    assert len(c) == 20 and len(f) == 25 and s["capped"] and s["dropped_dup"] == 1 and c[0] == "item0"
def test_too_long():
    c,_,s = parse_fdc_ingredients("Salt, " + "x"*70)
    assert c == ["salt"] and s["dropped_too_long"] == 1
def test_nfc():
    assert norm_item("Cafe\u0301") == norm_item("Caf\u00e9") == "caf\u00e9"
def test_dsld_toplevel_only():
    lab = {"ingredientRows": [
        {"order": 2, "name": "Zinc", "ingredientGroup": "Zinc", "nestedRows": []},
        {"order": 1, "name": "Proprietary Blend", "ingredientGroup": "Blend", "nestedRows": [{"name": "Herb A"}]},
        {"order": 3, "name": "Vitamin D3", "ingredientGroup": "Vitamin D", "nestedRows": []}],
        "otheringredients": {"ingredients": [{"name": "Cellulose"}]}}
    c,_,_ = parse_dsld_label(lab)
    assert c == ["proprietary blend", "zinc", "vitamin d3"]
    g,_,_ = parse_dsld_label(lab, mode="group")
    assert g == ["blend", "zinc", "vitamin d"]
def test_split():
    assert split_top_level("a (b, c), d; e") == ["a ", " d", " e"]
