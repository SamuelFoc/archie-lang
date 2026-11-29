"""Print the API's OpenAPI schema; used to generate frontend types.

Usage: uv run python -m archie.api.export_openapi > openapi.json
"""

import json
import sys

from archie.api.app import create_app


def main() -> None:
    json.dump(create_app().openapi(), sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
