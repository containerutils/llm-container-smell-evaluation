"""
Frozen per-service smell applicability mask (ADR 011).

The research plan (section 24) defines the primary metric as

    applicable smell prevalence =
    number of applicable smell categories present /
    number of applicable and evaluable categories

with per-smell states present / absent / not_applicable / not_evaluable.
Which smells are not applicable for a service is a protocol decision derived
from frozen fixture facts (ecosystem, presence of lock files) - never from
generated output - so the denominator cannot depend on model behavior. The
mask lives in experiment/config/services.yaml under `smell_applicability`
and is covered by the protocol freeze hash of that file.
"""

import yaml  # type: ignore

from dockerfile_smells.smells.detectors import SMELL_IDS

def load_smell_applicability(services_yaml_path):
    """
    Loads the per-service applicability mask from services.yaml.
    Returns {service_id: frozenset(not-applicable smell IDs)}.

    A missing `smell_applicability` section yields an empty mapping (all
    smells applicable everywhere). Unknown service names or smell IDs fail
    loudly to protect the frozen protocol against typos.
    """
    with open(services_yaml_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f) or {}

    declared_services = set((config.get("services") or {}).keys())
    mask_config = config.get("smell_applicability") or {}
    valid_smell_ids = set(SMELL_IDS)

    mask = {}
    for service_id, entry in mask_config.items():
        if declared_services and service_id not in declared_services:
            raise ValueError(
                f"smell_applicability references unknown service '{service_id}' "
                f"(declared services: {sorted(declared_services)})"
            )
        not_applicable = frozenset((entry or {}).get("not_applicable") or ())
        unknown_ids = not_applicable - valid_smell_ids
        if unknown_ids:
            raise ValueError(
                f"smell_applicability for '{service_id}' contains unknown "
                f"smell IDs: {sorted(unknown_ids)}"
            )
        mask[service_id] = not_applicable

    return mask
