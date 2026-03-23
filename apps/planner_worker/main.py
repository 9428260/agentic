import argparse
import json

from packages.common.workflow import ingest_sample, run_planning


def main() -> None:
    parser = argparse.ArgumentParser(description="Run planner worker once")
    parser.add_argument("--site-id", default="site_001")
    parser.add_argument("--sample", default="data/samples/site_001_ingest.json")
    args = parser.parse_args()

    ingest_sample(args.sample)
    result = run_planning(args.site_id)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
