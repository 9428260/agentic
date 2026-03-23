import argparse
import json

from packages.common.workflow import run_policy_and_execution


def main() -> None:
    parser = argparse.ArgumentParser(description="Run executor worker once")
    parser.add_argument("--decision-id", required=True)
    parser.add_argument("--force-execute", action="store_true")
    args = parser.parse_args()

    result = run_policy_and_execution(args.decision_id, force_execute=args.force_execute)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
