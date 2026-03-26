import json
from pathlib import Path

from tools.benchmarks.run_benchmark import run_benchmark


def test_benchmark_harness_offline_outputs(tmp_path, monkeypatch):
    db = tmp_path / "app.sqlite3"
    monkeypatch.setenv("PMA_DB_PATH", str(db))
    monkeypatch.setenv("PMA_APP_SECRET", "bench-test-secret")
    monkeypatch.setenv("PMA_WEB_ORIGINS", "http://localhost:3000")

    manifests = tmp_path / "manifests"
    manifests.mkdir(parents=True, exist_ok=True)
    (manifests / "01.csv").write_text("Title,Qty,Unit Cost\nApple iPad 9th gen,1,100\n", encoding="utf-8")
    (manifests / "02.csv").write_text("Title,Qty,Unit Cost\nUnknown Ambig Item,1,\n", encoding="utf-8")

    out_dir = tmp_path / "out"
    res = run_benchmark(
        manifests_path=manifests,
        output_dir=out_dir,
        auto_pick_mode="standard",
        allow_partial=True,
        max_manifests=10,
        offline_stub=True,
    )
    assert "summary" in res
    assert "rows" in res
    assert (out_dir / "bench_results.json").exists()
    assert (out_dir / "bench_results.csv").exists()
    rows = json.loads((out_dir / "bench_results.json").read_text(encoding="utf-8"))
    assert len(rows) == 2
    assert all("manifest" in r for r in rows)
    assert all("needs_review_count" in r for r in rows)

