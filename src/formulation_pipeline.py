"""End-to-end, profile-aware feed formulation pipeline."""
from __future__ import annotations

from copy import deepcopy
from datetime import date
from typing import Any, Mapping

from src.ingredient_catalog import build_selected_ingredient_matrix
from src.ingredient_catalog_lot import CatalogLotLinkError, validate_catalog_lot_links
from src.feed_compliance import evaluate_ingredient_compliance
from src.ingredient_matrix import prepare_optimizer_inputs
from src.manufacturing import simulate_manufacturing
from src.nutrient_requirements import (
    build_optimizer_constraints,
    convert_daily_intake_to_concentration,
)
from src.optimizer import optimize_feed
from src.quality_control import validate_formulation
from src.reference_requirements import (
    get_age_based_reference_requirements,
    get_reference_requirements,
)
from src.species_profiles import get_phase, get_profile, validate_phase_observation


class FormulationPipelineError(ValueError):
    """Raised when a profile-aware formulation pipeline cannot be completed."""


def run_formulation_pipeline(
    *,
    profile_id: str,
    phase_id: str,
    phase_observation: Mapping[str, Any],
    requirements: list[Mapping[str, Any]] | None = None,
    ingredient_catalog: Mapping[str, Any],
    sample_selection: Mapping[str, str],
    batch_weight_kg: float,
    feed_intake: Mapping[str, Any] | None = None,
    allow_provisional_reference_basis: bool = False,
    compliance_evaluation_date: str | None = None,
    lot_dossiers: list[Mapping[str, Any]] | None = None,
    require_lot_dossiers: bool = False,
) -> dict[str, Any]:
    """Select a profile phase and ingredient samples, optimize, QC, and simulate.

    Daily layer requirements are converted only when the caller supplies an
    explicit feed_intake object with value, unit, and analytical basis.
    """
    try:
        if not isinstance(require_lot_dossiers, bool):
            raise FormulationPipelineError("require_lot_dossiers must be a boolean.")
        profile = get_profile(profile_id)
        phase = get_phase(profile_id, phase_id)
        validate_phase_observation(phase, phase_observation)

        if requirements is None:
            requirements = get_reference_requirements(
                profile_id, phase_id, allow_provisional_basis=allow_provisional_reference_basis
            )
            if profile["species"] == "layer" and phase["phase_type"] == "layer_production":
                age_weeks = phase_observation.get("age_weeks")
                if age_weeks is None:
                    raise FormulationPipelineError(
                        "Source-backed layer production requirements also need age_weeks for calcium and phosphorus selection."
                    )
                requirements = requirements + get_age_based_reference_requirements(
                    profile_id, phase_id, age_weeks
                )
        if not isinstance(requirements, list) or not requirements:
            raise FormulationPipelineError("requirements must be a non-empty list.")

        normalized_requirements = []
        for raw in requirements:
            if not isinstance(raw, Mapping):
                raise FormulationPipelineError("Each requirement must be an object.")
            item = deepcopy(dict(raw))
            if item.get("measurement_basis") == "daily_intake_per_bird":
                if not isinstance(feed_intake, Mapping):
                    raise FormulationPipelineError(
                        "Daily-intake requirements need explicit feed_intake value, unit, and basis."
                    )
                item = convert_daily_intake_to_concentration(
                    item,
                    feed_intake_value=feed_intake.get("value"),
                    feed_intake_unit=feed_intake.get("unit"),
                    feed_intake_basis=feed_intake.get("basis"),
                )
            normalized_requirements.append(item)

        constraints_with_metadata = build_optimizer_constraints(
            normalized_requirements, profile_id=profile_id, phase_id=phase_id
        )
        matrix, selected_samples = build_selected_ingredient_matrix(
            ingredient_catalog, sample_selection, constraints_with_metadata
        )
        lot_traceability = {
            "enabled": bool(require_lot_dossiers),
            "status": "not_required",
            "linked_selected_sample_count": 0,
            "links": [],
            "notice": "Lot dossier checks are optional and do not assess safety or approve lot release.",
        }
        if require_lot_dossiers:
            if not isinstance(lot_dossiers, list) or not lot_dossiers:
                raise FormulationPipelineError(
                    "require_lot_dossiers is true; a non-empty lot_dossiers list is required."
                )
            try:
                link_report = validate_catalog_lot_links(ingredient_catalog, lot_dossiers)
            except CatalogLotLinkError as exc:
                raise FormulationPipelineError(f"Lot traceability gate failed: {exc}") from exc
            linked = {
                (item["ingredient_id"], item["sample_id"]): item
                for item in link_report["links"]
            }
            missing_selected = [
                f"{ingredient_id}/{sample_info['sample_id']}"
                for ingredient_id, sample_info in selected_samples.items()
                if (ingredient_id, sample_info["sample_id"]) not in linked
            ]
            if missing_selected:
                raise FormulationPipelineError(
                    "Lot traceability gate failed; selected samples lack matching dossiers: "
                    + ", ".join(sorted(missing_selected))
                )
            selected_links = [
                linked[(ingredient_id, sample_info["sample_id"])]
                for ingredient_id, sample_info in selected_samples.items()
            ]
            lot_traceability = {
                "enabled": True,
                "status": "all_selected_samples_linked",
                "linked_selected_sample_count": len(selected_links),
                "links": selected_links,
                "unlinked_catalog_samples": link_report["unlinked_catalog_samples"],
                "notice": (
                    "Selected sample identity and provenance matched a structurally valid dossier. "
                    "This is not a safety, legal compliance, acceptance, or lot-release decision."
                ),
            }
        optimizer_ingredients, optimizer_constraints = prepare_optimizer_inputs(
            matrix, constraints_with_metadata
        )
        formulation = {
            "batch_weight_kg": batch_weight_kg,
            "nutrients": optimizer_constraints,
        }
        optimized = optimize_feed(optimizer_ingredients, formulation)
        qc = validate_formulation(
            optimizer_ingredients, formulation, optimized.quantities
        )
        manufacturing = simulate_manufacturing(optimized.quantities, qc)
        compliance_date = compliance_evaluation_date or date.today().isoformat()
        animal_category = "broiler" if profile["species"] == "broiler" else "layer"
        compliance_reports = {}
        for ingredient_id, sample_info in selected_samples.items():
            compliance_reports[ingredient_id] = evaluate_ingredient_compliance(
                indicators=sample_info["quality_indicators"],
                ingredient_class=sample_info.get("ingredient_class") or "unspecified",
                animal_category=animal_category,
                feed_type="ingredient",
                evaluation_date=compliance_date,
            )

        return {
            "status": "success",
            "profile": {
                "profile_id": profile["profile_id"],
                "species": profile["species"],
                "production_purpose": profile["production_purpose"],
                "genetic_line": profile["genetic_line"],
                "bird_type": profile["bird_type"],
                "production_system": profile["production_system"],
                "reference": deepcopy(profile["reference"]),
            },
            "phase": {
                "phase_id": phase["phase_id"],
                "label": phase["label"],
                "phase_type": phase["phase_type"],
                "selection_basis": phase["selection_basis"],
                "observation": deepcopy(dict(phase_observation)),
            },
            "batch_weight_kg": optimized.batch_weight_kg,
            "ingredient_cost": optimized.total_cost,
            "price_currency": next(iter({v["price_currency"] for v in selected_samples.values()})),
            "quantities_kg": deepcopy(optimized.quantities),
            "nutrients": deepcopy(optimized.nutrient_values),
            "selected_ingredient_samples": deepcopy(selected_samples),
            "lot_traceability": deepcopy(lot_traceability),
            "regulatory_compliance": {
                "jurisdiction": "IR",
                "evaluation_date": compliance_date,
                "ingredient_results": compliance_reports,
                "notice": "No verified active Iranian legal rules are currently loaded; not_assessed is not a pass or safety certification.",
            },
            "requirements": deepcopy(normalized_requirements),
            "quality_control": deepcopy(qc),
            "manufacturing": deepcopy(manufacturing),
            "solver_message": optimized.solver_message,
            "limitations": [
                "Nutrient and ingredient analyses must be supplied from traceable, applicable sources.",
                "No automatic dry-matter/as-fed, total/digestible, or energy-system conversion is performed.",
                "Layer daily-intake conversion uses only the explicitly supplied feed-intake assumption.",
                "Manufacturing stages are software simulations, not physical equipment control.",
                "Ingredient cost excludes manufacturing, transport, storage, and other operating costs.",
                "Ingredient quality indicators are traceability/review evidence only; they are not optimizer inputs or feed-safety certification.",
                "Iranian regulatory compliance is source-gated; no unverified legal thresholds are activated, and not_assessed is not a pass.",
                "Optional lot traceability verifies sample/lot/report identity only; it does not assess safety or authorize lot release.",
            ],
        }
    except FormulationPipelineError:
        raise
    except Exception as exc:
        raise FormulationPipelineError(
            f"Formulation pipeline failed for {profile_id}/{phase_id}: {exc}"
        ) from exc
