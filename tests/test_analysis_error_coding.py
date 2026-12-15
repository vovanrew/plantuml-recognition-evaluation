"""Tests for analysis/error_coding.py (the human coding page and the comparison of two codings)."""
import collections
import json

import pytest

from analysis import build_error_sample as B
from analysis import error_coding as E

CODEBOOK = B.CODEBOOK.read_text(encoding="utf-8")
PRIMARY = [c["code"] for c in E.codebook_codes(CODEBOOK) if not c["secondary_only"]]


def _case(cid="E001", cls="compiled_low_structural"):
    return {"case": cid, "primary_type": "class", "tier": 3, "class": cls}


def _diff():
    c = collections.Counter
    return {"nodes": {"matched": c(["a"]), "missed": c(["b"]), "spurious": c()},
            "edges": {"matched": c(), "missed": c(["a -> b : inheritance"]), "spurious": c()}}


# --------------------------------------------------------------------------- #
# the instructions
# --------------------------------------------------------------------------- #
def test_codebook_codes_are_the_sample_codes():
    codes = E.codebook_codes(CODEBOOK)
    assert PRIMARY == B.CODES
    assert [c["code"] for c in codes if c["secondary_only"]] == ["note"]
    assert all(c["use"] for c in codes) and all(c["name"] for c in codes if not c["secondary_only"])


def test_markdown_html_keeps_every_code_row_and_escapes():
    page = E.markdown_html(CODEBOOK)
    assert page.count("<tr>") == len(E.codebook_codes(CODEBOOK)) + 1
    assert "<h3>The codes</h3>" in page and "<b>one primary code</b>" in page
    assert E.markdown_html("a <b> `x<y`") == "<p>a &lt;b&gt; <code>x&lt;y</code></p>"


def test_guide_uses_only_the_codebook_codes_and_the_page_buttons():
    guide = E.GUIDE.read_text(encoding="utf-8")
    page = E.PAGE
    for button in ("Save answers", "Load a saved file", "Next uncoded", "Ask the author",
                   "Show the removed lines", "Columns one under another", "Coding instructions"):
        assert button in guide and button in page
    named = set(__import__("re").findall(r"\bcode ([A-Z]\d?)\b", guide))
    assert named and named <= set(PRIMARY)
    assert "<h3>A small example</h3>" in E.markdown_html(guide)


# --------------------------------------------------------------------------- #
# the cases
# --------------------------------------------------------------------------- #
def test_parse_case_reads_back_a_low_structural_case():
    gt = "@startuml\nA --|> B\n```\n## Renderer\n@enduml"
    shown = ["@startuml", "A ..> B", "@enduml"]
    text = B.case_markdown(_case(), gt + "\n\n", shown, 2, "", _diff(), 0.5, 0.0)
    c = E.parse_case(text)
    assert (c["case"], c["type"], c["tier"], c["class"]) == ("E001", "class", 3, "compiled_low_structural")
    assert c["gt"] == gt and c["answer"] == "\n".join(shown) and c["n_stripped"] == 2
    assert c["evidence_title"] == "Structural diff"
    assert c["evidence"][0] == "Element F1 0.500 · Relationship F1 0.000" and len(c["evidence"]) == 7


def test_parse_case_reads_back_a_compile_fail():
    note = "The answer has no `@enduml`."
    text = B.case_markdown(_case("E002", "compile_fail"), "@startuml\n@enduml", ["@startuml"], 0,
                           note, None, 0.0, 0.0)
    c = E.parse_case(text)
    assert c["class"] == "compile_fail" and c["outcome"] == "compile fail"
    assert c["evidence_title"] == "Renderer" and c["evidence"] == [note]


def test_evidence_html_escapes_names_and_marks_the_kind():
    page = E.evidence_html(["- nodes missed (1): `<img src=x>`", "Renderer: `a<b`"])
    assert page == ('<p class="missed"><b>nodes missed (1):</b> <code>&lt;img src=x&gt;</code></p>'
                    "<p>Renderer: <code>a&lt;b</code></p>")


def test_evidence_html_keeps_a_backquote_inside_a_key_or_a_line():
    diff = B._counter_lines(collections.Counter(["list`1", "list`1", "a"]))
    assert E.evidence_html([f"- nodes spurious (3): {diff}", "- edges missed (0): none"]) == (
        '<p class="spurious"><b>nodes spurious (3):</b> <code>a</code>, <code>list`1</code> ×2</p>'
        '<p class="missed"><b>edges missed (0):</b> none</p>')
    note = "The answer has no `@enduml`. Renderer: error at line 5 of the answer block: `A o-- B`2`"
    assert E.evidence_html([note]) == ("<p>The answer has no <code>@enduml</code>. Renderer: error "
                                       "at line 5 of the answer block: <code>A o-- B`2</code></p>")


def test_coder_order_is_seeded_per_coder():
    ids = [f"E{n:03d}" for n in range(1, 41)]
    assert E.coder_order(ids, "H1") == E.coder_order(list(reversed(ids)), "H1")
    assert sorted(E.coder_order(ids, "H1")) == ids
    assert E.coder_order(ids, "H1") != E.coder_order(ids, "H2")


# --------------------------------------------------------------------------- #
# the coding page
# --------------------------------------------------------------------------- #
def _sample(tmp_path, answers):
    """A drawn sample folder with one low-structural case per answer text."""
    cases = [_case(f"E{n:03d}") for n in range(1, len(answers) + 1)]
    (tmp_path / "cases").mkdir()
    for c, answer in zip(cases, answers):
        text = B.case_markdown(c, "@startuml\n@enduml", answer.split("\n"), 1, "", _diff(), 0.5, 0.0)
        (tmp_path / "cases" / f"{c['case']}.md").write_text(text, encoding="utf-8")
        (tmp_path / "cases" / f"{c['case']}.stripped.txt").write_text("skinparam x\n", encoding="utf-8")
        (tmp_path / "cases" / f"{c['case']}.png").write_bytes(b"png")
    (tmp_path / "error_codebook.md").write_text(CODEBOOK, encoding="utf-8")
    keys = {"seed": 1, "codebook_sha256": E.sha256(tmp_path / "error_codebook.md"),
            "cases": [dict(c, model_id="model-x", run_dir="run-x", key="k" + c["case"]) for c in cases]}
    (tmp_path / "keys.json").write_text(json.dumps(keys), encoding="utf-8")
    return keys


def test_sheet_holds_the_cases_and_nothing_of_the_key(tmp_path):
    _sample(tmp_path, ["@startuml\nA -> B\n@enduml", "</script><script>alert(1)</script>"])
    E.build_sheet(tmp_path, "H1", tmp_path / "sheet")
    page = (tmp_path / "sheet" / "index.html").read_text(encoding="utf-8")
    assert sorted(p.name for p in (tmp_path / "sheet" / "img").iterdir()) == ["E001.png", "E002.png"]
    assert page.count("</script>") == 1 and "alert(1)" in page
    assert "model-x" not in page and "run-x" not in page and "kE001" not in page
    assert "skinparam x" in page and "The codes" in page and "Guide for the coder" in page
    assert (tmp_path / "sheet" / "GUIDE.md").read_bytes() == E.GUIDE.read_bytes()
    assert not [p for p in ("__CODER__", "__IDS__", "__CODES__", "__CASES__", "__CODEBOOK__",
                            "__GUIDE__", "__OPEN__") if p in page]


def test_sheet_refuses_a_changed_codebook(tmp_path):
    _sample(tmp_path, ["@startuml\n@enduml"])
    (tmp_path / "error_codebook.md").write_text(CODEBOOK + "\nMore.\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        E.build_sheet(tmp_path, "H1", tmp_path / "sheet")


# --------------------------------------------------------------------------- #
# the comparison
# --------------------------------------------------------------------------- #
IDS = ["E001", "E002", "E003", "E004"]


def _coding(*primaries):
    return {cid: {"primary": p, "reason": f"reason {cid}"} for cid, p in zip(IDS, primaries)}


def test_read_coding_takes_a_file_a_folder_and_a_list(tmp_path):
    full = _coding("C1", "S1", "S2", "M?")
    (tmp_path / "one.json").write_text(json.dumps(full), encoding="utf-8")
    (tmp_path / "parts").mkdir()
    for n, half in enumerate((IDS[:2], IDS[2:])):
        (tmp_path / "parts" / f"batch_{n}.json").write_text(
            json.dumps({cid: full[cid] for cid in half}), encoding="utf-8")
    (tmp_path / "table.json").write_text(
        json.dumps([dict(full[cid], case=cid) for cid in IDS]), encoding="utf-8")
    for name in ("one.json", "parts", "table.json"):
        assert E.read_coding(tmp_path / name, IDS, PRIMARY) == full


def test_read_coding_refuses_a_gap_an_unknown_case_and_an_unknown_code(tmp_path):
    f = tmp_path / "c.json"
    for coding in (_coding("C1", "S1", "S2"),
                   dict(_coding("C1", "S1", "S2", "M"), E999={"primary": "C1"}),
                   _coding("C1", "S1", "S2", "note"),
                   _coding("C1", "S1", "S2", "X9")):
        f.write_text(json.dumps(coding), encoding="utf-8")
        with pytest.raises(ValueError):
            E.read_coding(f, IDS, PRIMARY)


def test_compare_counts_agreement_the_table_and_the_differing_cases():
    cases = [_case("E001", "compile_fail"), _case("E002", "compile_fail"), _case("E003"), _case("E004")]
    a, b = _coding("C1", "C2", "S1", "S2"), _coding("C1", "C1", "S1", "M?")
    rep = E.compare(cases, a, b, PRIMARY)
    assert (rep["all"]["agree"], rep["all"]["n"]) == (2, 4)
    assert rep["all"]["kappa"] == pytest.approx((0.5 - 0.1875) / (1 - 0.1875))
    assert rep["by_class"]["compile_fail"]["agree"] == 1
    assert rep["by_class"]["compiled_low_structural"]["agree"] == 1
    assert rep["codes"] == ["C1", "C2", "S1", "S2", "M?"]
    assert rep["table"][0] == [1, 0, 0, 0, 0] and rep["table"][1] == [1, 0, 0, 0, 0]
    assert sum(map(sum, rep["table"])) == 4
    assert [d["case"] for d in rep["differ"]] == ["E002", "E004"]
    page = E.compare_markdown(rep, "H1", "H2")
    assert "| All | 2 of 4 (0.500" in page and "| E004 | class | 3 | compiled_low_structural | S2: reason E004 | M?: reason E004 |" in page


# --------------------------------------------------------------------------- #
# the report of the coder's file (build_error_sample report)
# --------------------------------------------------------------------------- #
def _key_cases():
    return [dict(_case("E001", "compile_fail"), model_id="m1"),
            dict(_case("E002"), model_id="m1", primary_type="sequence", tier=1),
            dict(_case("E003"), model_id="m2")]


def _final(**over):
    coded = {"E001": {"primary": "C1", "secondary": ["S6"], "reason": "r1"},
             "E002": {"primary": "S1", "secondary": ["S3", "note"], "reason": "r2"},
             "E003": {"primary": "S1", "secondary": ["S3"], "reason": "r3", "ask_author": True}}
    coded.update(over)
    return coded


def test_report_counts_primary_codes_strata_and_secondary_codes():
    page = B.report_markdown(_key_cases(), _final())
    assert "| Model | C1 | S1 | Cases |" in page
    assert "| m1 | 1 | 1 | 2 |" in page and "| m2 | 0 | 1 | 1 |" in page and "| All | 1 | 2 | 3 |" in page
    assert "| Compile fail | 1 | 0 | 1 |" in page and "| Sequence diagrams | 0 | 1 | 1 |" in page
    assert "| Tier 1 | 0 | 1 | 1 |" in page and "| Tier 3 | 1 | 1 | 2 |" in page
    assert "S3 2, S6 1, note 1" in page
    assert page.rstrip().endswith("E003")


def test_report_refuses_a_gap_an_open_code_and_an_unknown_code(tmp_path):
    f = tmp_path / "H1.json"
    good = _final()
    f.write_text(json.dumps(good), encoding="utf-8")
    assert B.read_final(f, _key_cases()) == good
    for coded in ({k: v for k, v in good.items() if k != "E003"},
                  _final(E003={"primary": "M?", "secondary": []}),
                  _final(E003={"primary": "S1", "secondary": ["X1"]})):
        f.write_text(json.dumps(coded), encoding="utf-8")
        with pytest.raises(SystemExit):
            B.read_final(f, _key_cases())
