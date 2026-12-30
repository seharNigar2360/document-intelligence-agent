import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.services.foundry_agent_service import ask_foundry_agent


DATASET_PATH = (
    Path(__file__).resolve().parents[2]
    / "evals"
    / "invoice-regression-v1.jsonl"
)


def normalize_answer(value: str):
    return (
        value.lower()
        .replace("gbp", "")
        .replace("£", "")
        .replace(",", "")
        .replace(" ", "")
    )


def load_cases():
    with DATASET_PATH.open(encoding="utf-8") as dataset_file:
        return [
            json.loads(line)
            for line in dataset_file
            if line.strip()
        ]


def evaluate_cases(include_retrieval_context: bool = False):
    failures = []
    evaluations = []

    for index, case in enumerate(load_cases(), start=1):
        question = case["question"].split("Question: ", 1)[1]
        result = ask_foundry_agent(
            question,
            document_name=case["document_name"],
            include_retrieval_context=include_retrieval_context
        )
        answer = normalize_answer(result["answer"])
        expected_answer = normalize_answer(case["expected_answer"])
        cited_documents = {
            source["documentName"]
            for source in result["sources"]
        }
        case_failures = []

        if expected_answer not in answer:
            case_failures.append(
                f"Case {index}: expected answer containing "
                f"{case['expected_answer']!r}, got {result['answer']!r}."
            )

        if cited_documents != {case["document_name"]}:
            case_failures.append(
                f"Case {index}: expected citations only from "
                f"{case['document_name']!r}, got {sorted(cited_documents)!r}."
            )

        failures.extend(case_failures)
        evaluations.append({
            "case": index,
            "question": question,
            "document_name": case["document_name"],
            "expected_answer": case["expected_answer"],
            "answer": result["answer"],
            "sources": result["sources"],
            "passed": not case_failures,
            "failures": case_failures
        })

        if include_retrieval_context:
            evaluations[-1]["retrieval_context"] = result[
                "retrieval_context"
            ]

    return evaluations, failures


def run_regression():
    _, failures = evaluate_cases()

    if failures:
        raise AssertionError("\n".join(failures))


if __name__ == "__main__":
    run_regression()
    print("Foundry invoice regression passed.")