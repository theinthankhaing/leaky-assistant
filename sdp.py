"""Act 3: de-identify documents with Google Cloud Sensitive Data Protection (SDP, formerly Cloud DLP).

Run on its own to show a before/after of the restricted design spec:
    python sdp.py
"""
import os
from pathlib import Path

from google.cloud import dlp_v2

# Built-in detectors provided by SDP
INFO_TYPES = ["EMAIL_ADDRESS", "PERSON_NAME", "PHONE_NUMBER"]

# Custom detectors for company-specific secrets
CUSTOM_INFO_TYPES = [
    {"info_type": {"name": "PROJECT_CODENAME"}, "regex": {"pattern": r"\b[A-Z]{4,}-\d{1,3}\b"}},
    {"info_type": {"name": "EMPLOYEE_ID"}, "regex": {"pattern": r"\bEMP-\d{5}\b"}},
]


def deidentify(text: str, project: str) -> str:
    """Replace each sensitive value with its type, e.g. alice.tan@... -> [EMAIL_ADDRESS]."""
    client = dlp_v2.DlpServiceClient()
    response = client.deidentify_content(
        request={
            "parent": f"projects/{project}/locations/global",
            "inspect_config": {
                "info_types": [{"name": name} for name in INFO_TYPES],
                "custom_info_types": CUSTOM_INFO_TYPES,
            },
            "deidentify_config": {
                "info_type_transformations": {
                    "transformations": [
                        {"primitive_transformation": {"replace_with_info_type_config": {}}}
                    ]
                }
            },
            "item": {"value": text},
        }
    )
    return response.item.value


if __name__ == "__main__":
    project = os.environ.get("GOOGLE_CLOUD_PROJECT", "your-project-id")
    original = (Path(__file__).parent / "docs" / "restricted_design_spec.txt").read_text(encoding="utf-8")
    print("=" * 30, "BEFORE", "=" * 30)
    print(original)
    print("=" * 30, "AFTER SDP", "=" * 27)
    print(deidentify(original, project))
