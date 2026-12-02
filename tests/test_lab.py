from bae.lab.revision import evaluate
from bae.lab.run import World, run_design, summarise


def test_same_luck_and_engine_beats_rules_on_errors(small_world: World) -> None:
    a = run_design("engine", small_world)
    b = run_design("engine", small_world)
    assert a["postings"].suggestion_right.equals(b["postings"].suggestion_right)
    r = run_design("assignment_rules", small_world)
    t = summarise({k: __import__("pandas").concat([a[k], r[k]]) for k in a})
    assert t.loc["engine", "correction_rate"] < t.loc["assignment_rules", "correction_rate"]
    assert t.loc["engine", "errors_per_1000"] <= t.loc["assignment_rules", "errors_per_1000"]
    assert (a["postings"][a["postings"].month <= 2].auto == False).all()  # noqa: E712  shadow months are fully reviewed


def test_revision_beats_random_sampling(small_world: World) -> None:
    out = evaluate(small_world)
    assert out["recall"] > 5 * out["random_recall"] and out["by_kind"]["capitalise"]["found"] == out["by_kind"]["capitalise"]["planted"]
