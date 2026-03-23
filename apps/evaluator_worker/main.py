import argparse
import json

from packages.common.workflow import run_evaluation


def main() -> None:
    parser = argparse.ArgumentParser(description="Run evaluator worker once")
    parser.add_argument("--decision-id", required=True)
    args = parser.parse_args()

    result = run_evaluation(args.decision_id)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
