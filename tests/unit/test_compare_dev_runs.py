from tools.compare_dev_runs import compare


def row(item, passed, top1="a", outcome="cause_list"):
    return {"item_id": item, "passed": passed, "top1": top1, "outcome": outcome}


def test_identical_runs_have_nothing_moving():
    run = {"GD-01": row("GD-01", True), "GD-02": row("GD-02", False)}
    result = compare([run, dict(run), dict(run)])
    assert result["passed_per_run"] == [1, 1, 1]
    assert result["same_everywhere"] == 2 and result["moving"] == []


def test_a_flipped_pass_and_a_changed_top_cause_are_listed():
    first = {"GD-01": row("GD-01", True), "GD-02": row("GD-02", True, top1="a")}
    second = {"GD-01": row("GD-01", False), "GD-02": row("GD-02", True, top1="b")}
    result = compare([first, second])
    assert [m["item"] for m in result["moving"]] == ["GD-01", "GD-02"]
    assert result["passed_per_run"] == [2, 1]


def test_only_incidents_present_in_every_run_are_compared():
    result = compare([{"GD-01": row("GD-01", True), "GD-02": row("GD-02", True)}, {"GD-01": row("GD-01", True)}])
    assert result["items"] == 1
