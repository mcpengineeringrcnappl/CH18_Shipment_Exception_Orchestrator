"""Typed, read-only shipment context and approval-gated exception drafts."""

from pydantic import BaseModel, ConfigDict, ValidationError

from companion.policy import DomainError


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ShipmentData(BaseModel):
    model_config = ConfigDict(extra="allow")

    shipment: str
    container: str
    customs: str
    slot_available: bool
    carrier_event: str


class CapabilityResult(Contract):
    source: str
    observed_at: str
    limitation: str = "Synthetic shipment fixtures only; no carrier, warehouse, customs, or customer system is contacted."


class ShipmentTrackingResult(CapabilityResult):
    allowed: bool = True
    summary: str
    shipment: str
    container: str | None
    carrier_event: str | None


class WarehouseSlotResult(CapabilityResult):
    allowed: bool = True
    summary: str
    shipment: str
    slot_available: bool
    container: str | None


class CustomsStatusResult(CapabilityResult):
    allowed: bool = True
    summary: str
    shipment: str
    declaration_type: str
    status: str
    cleared: bool


class ExceptionCaseDraftResult(CapabilityResult):
    allowed: bool
    summary: str
    shipment: str
    reason: str
    customs_status: str
    warehouse_slot_available: bool
    proposed_patch: dict


def validated_data(record):
    try:
        return ShipmentData.model_validate(record["data"])
    except (KeyError, ValidationError) as error:
        raise DomainError("invalid_shipment_context", "Shipment context failed its typed contract.", 502) from error


def shipment_tracking(record, parameters):
    data = validated_data(record)
    include_event = parameters.get("include_carrier_event", True)
    return ShipmentTrackingResult(summary="Retrieved shipment tracking from the synthetic carrier timeline.",
                                  shipment=data.shipment, container=data.container if parameters.get("include_container", True) else None,
                                  carrier_event=data.carrier_event if include_event else None,
                                  source=record["source"], observed_at=record["observed_at"])


def warehouse_slot_lookup(record, parameters):
    data = validated_data(record)
    include_container = parameters.get("include_container", True)
    return WarehouseSlotResult(summary="Retrieved a read-only synthetic warehouse slot status.",
                               shipment=data.shipment, slot_available=data.slot_available,
                               container=data.container if include_container else None,
                               source=record["source"], observed_at=record["observed_at"])


def customs_document_status(record, parameters):
    data = validated_data(record)
    declaration_type = parameters.get("declaration_type", "import")
    return CustomsStatusResult(summary="Retrieved synthetic customs declaration status; no filing or release action was attempted.",
                               shipment=data.shipment, declaration_type=declaration_type,
                               status=data.customs, cleared=data.customs == "cleared",
                               source=record["source"], observed_at=record["observed_at"])


def exception_case_draft(record, parameters):
    data = validated_data(record)
    reason = parameters.get("case_reason", "Coordinate a reviewed exception handoff").strip()
    if not reason:
        raise DomainError("validation", "An exception reason is required for a draft.", 422)
    ready = data.customs == "cleared" and data.slot_available
    return ExceptionCaseDraftResult(
        allowed=ready,
        summary="Prepared a local exception case draft for independent approval; no shipment is cancelled or dispatched.",
        shipment=data.shipment, reason=reason, customs_status=data.customs,
        warehouse_slot_available=data.slot_available,
        proposed_patch={"exception_case": "reviewed_draft"} if ready else {},
        source=record["source"], observed_at=record["observed_at"])


CAPABILITIES = {
    "shipment_tracking": (shipment_tracking, ShipmentTrackingResult),
    "warehouse_slot_lookup": (warehouse_slot_lookup, WarehouseSlotResult),
    "customs_document_status": (customs_document_status, CustomsStatusResult),
    "exception_case_draft": (exception_case_draft, ExceptionCaseDraftResult),
}


def evaluate_capability(record, capability, parameters):
    if capability not in CAPABILITIES:
        raise DomainError("unknown_capability", "Unknown shipment exception capability.", 404)
    handler, _ = CAPABILITIES[capability]
    output = handler(record, parameters)
    return {"allowed": output.allowed, "summary": output.summary,
            "facts": output.model_dump(mode="json"),
            "proposed_patch": getattr(output, "proposed_patch", {})}


def evaluate(record, parameters):
    return evaluate_capability(record, "exception_case_draft", parameters)
