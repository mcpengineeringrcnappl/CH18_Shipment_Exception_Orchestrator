"""Chapter 18 domain acceptance checks."""
import copy
import jsonschema
import pytest
from companion.config import PROFILE, domain
from companion.policy import DomainError


def record_fixture():
    return {**copy.deepcopy(PROFILE["records"][0]), "version": 1, "source": "sandbox://fixture", "observed_at": "2026-11-10"}


def test_capabilities_return_distinct_typed_shipment_results():
    record = record_fixture()
    results = {}
    for descriptor in PROFILE["capabilities"]:
        handler, _ = domain.CAPABILITIES[descriptor["name"]]
        results[descriptor["name"]] = handler(record, descriptor["example_parameters"])
    assert results["shipment_tracking"].carrier_event == "arrived at sandbox terminal"
    assert results["warehouse_slot_lookup"].slot_available
    assert results["customs_document_status"].cleared
    assert results["exception_case_draft"].allowed
    assert results["exception_case_draft"].proposed_patch == {"exception_case": "reviewed_draft"}
    assert len({type(result) for result in results.values()}) == len(PROFILE["capabilities"])


def test_exception_draft_requires_customs_and_slot_prerequisites():
    record = record_fixture()
    record["data"]["slot_available"] = False
    result = domain.exception_case_draft(record, {"case_reason": "Coordinate alternate slot"})
    assert not result.allowed
    assert result.proposed_patch == {}
    with pytest.raises(DomainError, match="reason is required"):
        domain.exception_case_draft(record_fixture(), {"case_reason": " "})


def test_capability_schemas_reject_undeclared_inputs():
    for descriptor in PROFILE["capabilities"]:
        jsonschema.validate(descriptor["example_parameters"], descriptor["parameter_schema"])
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate({"execute_external_action": True}, descriptor["parameter_schema"])


def test_all_domain_entities_and_capabilities_are_declared():
    assert PROFILE["chapter"] == 18
    assert len(PROFILE["entities"]) >= 4
    assert len(PROFILE["capabilities"]) == 4
    jsonschema.validate(PROFILE["records"][0]["data"], PROFILE["record_schema"])
