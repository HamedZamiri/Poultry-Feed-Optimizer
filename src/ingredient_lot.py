"""Lot-level ingredient traceability dossier validation.

This module validates identity, custody and laboratory provenance. It does not
certify safety, activate legal limits, or provide data to the formulation LP.
"""
from __future__ import annotations

from datetime import date, datetime
import hashlib
import math
import numbers
from pathlib import Path
from typing import Any, Mapping

from src.ingredient_quality import IngredientQualityError, validate_quality_indicators


class IngredientLotError(ValueError):
    """Raised when an ingredient-lot dossier is malformed or inconsistent."""


def _required_text(obj: Mapping[str, Any], key: str, label: str) -> str:
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise IngredientLotError(f"{label}.{key} is required.")
    return value.strip()


def _iso_date(value: Any, label: str) -> date:
    if not isinstance(value, str):
        raise IngredientLotError(f"{label} must be an ISO date.")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise IngredientLotError(f"{label} must be an ISO date.") from exc


def _timestamp(value: Any, label: str) -> datetime:
    if not isinstance(value, str):
        raise IngredientLotError(f"{label} must be an ISO-8601 timestamp.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise IngredientLotError(f"{label} must be an ISO-8601 timestamp.") from exc
    if parsed.tzinfo is None:
        raise IngredientLotError(f"{label} must include a timezone.")
    return parsed


def _finite_nonnegative(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise IngredientLotError(f"{label} must be a finite non-negative number.")
    result = float(value)
    if not math.isfinite(result) or result < 0:
        raise IngredientLotError(f"{label} must be a finite non-negative number.")
    return result


def validate_ingredient_lot_dossier(dossier: Any) -> dict[str, Any]:
    """Validate one received lot, its sample, lab report and custody events.

    A structurally valid dossier is only ready for human review. Missing tests
    are not interpreted as zero, safety, compliance, or release approval.
    """
    if not isinstance(dossier, Mapping) or dossier.get("schema_version") != 1:
        raise IngredientLotError("dossier must be an object with schema_version 1.")
    if dossier.get("jurisdiction") != "IR":
        raise IngredientLotError("dossier.jurisdiction must be IR for this project.")
    ingredient_id = _required_text(dossier, "ingredient_id", "dossier")
    ingredient_class = _required_text(dossier, "ingredient_class", "dossier")
    lot_id = _required_text(dossier, "lot_id", "dossier")

    supplier = dossier.get("supplier")
    if not isinstance(supplier, Mapping):
        raise IngredientLotError("dossier.supplier must be an object.")
    supplier_clean = {
        "supplier_id": _required_text(supplier, "supplier_id", "supplier"),
        "name": _required_text(supplier, "name", "supplier"),
        "country": supplier.get("country"),
    }
    receipt_date = _iso_date(dossier.get("receipt_date"), "receipt_date")

    sample = dossier.get("sample")
    if not isinstance(sample, Mapping):
        raise IngredientLotError("dossier.sample must be an object.")
    sample_id = _required_text(sample, "sample_id", "sample")
    sampled_at = _iso_date(sample.get("sampled_at"), "sample.sampled_at")
    sample_clean = {
        "sample_id": sample_id,
        "sampled_at": sampled_at.isoformat(),
        "sampling_method": _required_text(sample, "sampling_method", "sample"),
        "sampler": _required_text(sample, "sampler", "sample"),
        "sampling_plan_reference": _required_text(sample, "sampling_plan_reference", "sample"),
    }

    report = dossier.get("laboratory_report")
    if not isinstance(report, Mapping):
        raise IngredientLotError("dossier.laboratory_report must be an object.")
    report_id = _required_text(report, "report_id", "laboratory_report")
    lab_name = _required_text(report, "lab_name", "laboratory_report")
    report_date = _iso_date(report.get("report_date"), "laboratory_report.report_date")
    if report_date < sampled_at:
        raise IngredientLotError("laboratory_report.report_date cannot precede sample.sampled_at.")
    accreditation = report.get("accreditation", {})
    if not isinstance(accreditation, Mapping):
        raise IngredientLotError("laboratory_report.accreditation must be an object.")
    accreditation_status = accreditation.get("status", "not_provided")
    if accreditation_status not in {"not_provided", "claimed", "independently_verified"}:
        raise IngredientLotError("accreditation.status must be not_provided, claimed, or independently_verified.")
    accreditation_clean = {"status": accreditation_status}
    for key in ("body", "certificate_id", "scope_reference"):
        value = accreditation.get(key)
        if value is not None and (not isinstance(value, str) or not value.strip()):
            raise IngredientLotError(f"accreditation.{key} must be a non-empty string when supplied.")
        if value is not None:
            accreditation_clean[key] = value.strip()
    if accreditation_status == "independently_verified":
        for key in ("verified_by", "verification_reference"):
            accreditation_clean[key] = _required_text(accreditation, key, "accreditation")
        _iso_date(accreditation.get("verified_on"), "accreditation.verified_on")
        accreditation_clean["verified_on"] = accreditation["verified_on"]
    integrity = report.get("document_integrity")
    integrity_clean = None
    if integrity is not None:
        if not isinstance(integrity, Mapping):
            raise IngredientLotError("laboratory_report.document_integrity must be an object.")
        digest = _required_text(integrity, "sha256", "document_integrity").lower()
        if len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
            raise IngredientLotError("document_integrity.sha256 must be a 64-character hexadecimal SHA-256 digest.")
        byte_size = integrity.get("byte_size")
        if isinstance(byte_size, bool) or not isinstance(byte_size, int) or byte_size <= 0:
            raise IngredientLotError("document_integrity.byte_size must be a positive integer.")
        captured_at = _timestamp(integrity.get("captured_at"), "document_integrity.captured_at")
        integrity_clean = {
            "sha256": digest,
            "byte_size": byte_size,
            "original_filename": _required_text(integrity, "original_filename", "document_integrity"),
            "captured_at": captured_at.isoformat(),
            "captured_by": _required_text(integrity, "captured_by", "document_integrity"),
        }
    report_clean = {
        "report_id": report_id,
        "lab_name": lab_name,
        "report_date": report_date.isoformat(),
        "report_reference": _required_text(report, "report_reference", "laboratory_report"),
        "report_uri": report.get("report_uri"),
        "accreditation": accreditation_clean,
    }
    if integrity_clean is not None:
        report_clean["document_integrity"] = integrity_clean
    report_uri = report_clean["report_uri"]
    if report_uri is not None and (
        not isinstance(report_uri, str) or not report_uri.startswith("https://")
    ):
        raise IngredientLotError("laboratory_report.report_uri must be HTTPS when supplied.")

    raw_results = dossier.get("results", [])
    if not isinstance(raw_results, list):
        raise IngredientLotError("dossier.results must be a list.")
    normalized = []
    for index, result in enumerate(raw_results):
        label = f"results[{index}]"
        if not isinstance(result, Mapping):
            raise IngredientLotError(f"{label} must be an object.")
        if result.get("sample_id") != sample_id:
            raise IngredientLotError(f"{label}.sample_id must match dossier.sample.sample_id.")
        if result.get("report_id") != report_id:
            raise IngredientLotError(f"{label}.report_id must match laboratory_report.report_id.")
        tested_at = _iso_date(result.get("tested_at"), f"{label}.tested_at")
        if tested_at < sampled_at or tested_at > report_date:
            raise IngredientLotError(f"{label}.tested_at must fall between sampling and report dates.")
        basis = result.get("basis")
        if basis not in {"as_received", "dry_matter", "not_applicable"}:
            raise IngredientLotError(f"{label}.basis must be as_received, dry_matter, or not_applicable.")
        normalized.append({
            "metric_id": result.get("metric_id"),
            "value": result.get("value"),
            "unit": result.get("unit"),
            "analysis_method": result.get("analysis_method"),
            "result_type": result.get("result_type"),
            "tested_at": tested_at.isoformat(),
            "report_id": report_id,
        })
    try:
        quality = validate_quality_indicators(
            normalized, ingredient_class=ingredient_class, report_id=report_id
        )
    except IngredientQualityError as exc:
        raise IngredientLotError(f"Invalid laboratory result: {exc}") from exc

    seen_metrics = {item["metric_id"]: item for item in quality["indicators"]}
    for index, result in enumerate(raw_results):
        basis = result["basis"]
        seen_metrics[result["metric_id"]]["basis"] = basis
        seen_metrics[result["metric_id"]]["sample_id"] = sample_id

    custody = dossier.get("chain_of_custody", [])
    if not isinstance(custody, list):
        raise IngredientLotError("chain_of_custody must be a list.")
    custody_clean = []
    previous = None
    for index, event in enumerate(custody):
        label = f"chain_of_custody[{index}]"
        if not isinstance(event, Mapping):
            raise IngredientLotError(f"{label} must be an object.")
        occurred = _timestamp(event.get("occurred_at"), f"{label}.occurred_at")
        if previous is not None and occurred < previous:
            raise IngredientLotError("chain_of_custody events must be chronological.")
        previous = occurred
        custody_clean.append({
            "event_type": _required_text(event, "event_type", label),
            "occurred_at": occurred.isoformat(),
            "actor": _required_text(event, "actor", label),
            "location": _required_text(event, "location", label),
            "reference": event.get("reference"),
            "seal_id": event.get("seal_id"),
        })

    warnings = list(quality["warnings"])
    if not custody_clean:
        warnings.append("No chain-of-custody events are recorded; physical sample continuity requires human review.")
    if accreditation_status == "not_provided":
        warnings.append("Laboratory accreditation was not provided; no accreditation claim is made.")
    elif accreditation_status == "claimed":
        warnings.append("Laboratory accreditation is recorded as a supplier/lab claim and has not been independently verified.")
    if not raw_results:
        warnings.append("No laboratory quality results are recorded; the lot is not assessed for safety.")

    return {
        "schema_version": 1,
        "jurisdiction": "IR",
        "ingredient_id": ingredient_id,
        "ingredient_class": ingredient_class,
        "lot_id": lot_id,
        "supplier": supplier_clean,
        "receipt_date": receipt_date.isoformat(),
        "sample": sample_clean,
        "laboratory_report": report_clean,
        "document_integrity_status": "digest_recorded_not_verified" if integrity_clean else "not_recorded",
        "results": list(seen_metrics.values()),
        "chain_of_custody": custody_clean,
        "review_status": "ready_for_human_review",
        "safety_status": "not_assessed",
        "warnings": warnings,
        "notice": "Structural traceability validation only. This dossier is not a legal compliance decision, safety certification, or lot-release approval; it is never an optimizer nutrient input.",
    }



def verify_laboratory_report_file(dossier: Any, report_file: str | Path) -> dict[str, Any]:
    """Verify local report bytes against a previously recorded SHA-256 and size.

    This proves byte-level consistency with the recorded digest only. It does
    not authenticate the issuing laboratory, signature, accreditation, or
    truthfulness of the report.
    """
    validated = validate_ingredient_lot_dossier(dossier)
    integrity = validated["laboratory_report"].get("document_integrity")
    if integrity is None:
        raise IngredientLotError(
            "Cannot verify report file: laboratory_report.document_integrity is not recorded."
        )
    path = Path(report_file)
    if not path.is_file():
        raise IngredientLotError(f"Laboratory report file does not exist: {path}")
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            size += len(chunk)
            digest.update(chunk)
    actual_digest = digest.hexdigest()
    if size != integrity["byte_size"]:
        raise IngredientLotError(
            f"Laboratory report byte size mismatch: recorded {integrity['byte_size']}, actual {size}."
        )
    if actual_digest != integrity["sha256"]:
        raise IngredientLotError("Laboratory report SHA-256 mismatch; file differs from recorded evidence.")
    validated["document_integrity_status"] = "sha256_and_size_match"
    validated["document_integrity_verification"] = {
        "verified_file_name": path.name,
        "byte_size": size,
        "sha256": actual_digest,
        "verification_scope": "byte_integrity_only_not_issuer_authentication",
    }
    validated["warnings"].append(
        "The report file matches its recorded SHA-256 and byte size. This does not authenticate the issuing laboratory, signature, accreditation, or report contents."
    )
    return validated
