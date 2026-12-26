import json
from pathlib import Path

from evaluation.score import RESULTS, table_row

README = Path(__file__).parent.parent / "README.md"


def test_readme_has_the_saved_results() -> None:
    readme = README.read_text(encoding="utf-8")
    results = json.loads((RESULTS / "final.json").read_text(encoding="utf-8"))
    for name, numbers in results["final part"]["methods"].items():
        assert table_row(name, numbers) in readme
