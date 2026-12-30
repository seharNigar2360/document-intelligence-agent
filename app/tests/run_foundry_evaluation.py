import json
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

from app.tests.test_foundry_regression import evaluate_cases


RESULTS_DIRECTORY = (
    Path(__file__).resolve().parents[2]
    / "evals"
    / "results"
)


def write_foundry_dataset(evaluations, started_at):
    dataset_path = RESULTS_DIRECTORY / (
        f"foundry-invoice-evaluation-v1-"
        f"{started_at.strftime('%Y%m%dT%H%M%SZ')}.jsonl"
    )

    with dataset_path.open("w", encoding="utf-8") as dataset_file:
        for evaluation in evaluations:
            dataset_file.write(json.dumps({
                "query": evaluation["question"],
                "response": evaluation["answer"],
                "context": evaluation["retrieval_context"],
                "ground_truth": evaluation["expected_answer"],
                "document_name": evaluation["document_name"]
            }) + "\n")

    return dataset_path


def run_evaluation():
    started_at = datetime.now(timezone.utc)
    started = perf_counter()
    evaluations, failures = evaluate_cases(
        include_retrieval_context=True
    )
    duration_seconds = perf_counter() - started

    RESULTS_DIRECTORY.mkdir(parents=True, exist_ok=True)
    dataset_path = write_foundry_dataset(evaluations, started_at)

    report = {
        "name": "invoice-regression-v1",
        "started_at": started_at.isoformat(),
        "duration_seconds": round(duration_seconds, 3),
        "total_cases": len(evaluations),
        "passed_cases": sum(
            evaluation["passed"]
            for evaluation in evaluations
        ),
        "failed_cases": sum(
            not evaluation["passed"]
            for evaluation in evaluations
        ),
        "passed": not failures,
        "foundry_dataset": str(dataset_path),
        "evaluations": evaluations
    }

    report_path = RESULTS_DIRECTORY / (
        f"invoice-regression-v1-"
        f"{started_at.strftime('%Y%m%dT%H%M%SZ')}.json"
    )
    report_path.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8"
    )

    print(f"Evaluation report: {report_path}")
    print(f"Foundry dataset: {dataset_path}")
    print(
        f"Passed {report['passed_cases']} of "
        f"{report['total_cases']} cases in "
        f"{report['duration_seconds']} seconds."
    )

    if failures:
        raise AssertionError("\n".join(failures))


if __name__ == "__main__":
    run_evaluation()