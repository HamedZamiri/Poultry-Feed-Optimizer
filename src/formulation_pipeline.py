"""End-to-end, profile-aware feed formulation pipeline."""
from __future__ import annotations

from copy import deepcopy
from datetime import date
from typing import Any, Mapping

from src.ingredient_catalog import build_selected_ingredient_matrix
from src.operational_readiness import build_operational_readiness_report, OperationalReadinessError
from src.ingredient_catalog_lot import CatalogLotLinkError, validate_catalog_lot_links
from src.ingredient_intake import IngredientIntakeError, build_lot_intake_review
from src.ingredient_disposition import IngredientDispositionError, build_lot_disposition
from src.ingredient_inventory import IngredientInventoryError, evaluate_inventory_ledger
from src.feed_compliance import evaluate_ingredient_compliance
from src.ingredient_matrix import prepare_optimizer_inputs
from src.formulation_analysis import analyze_formulation
from src.nutrient_coverage import build_nutrient_coverage_report, NutrientCoverageError
from src.formulation_scenarios import compare_formulation_scenarios
from src.manufacturing import simulate_manufacturing
from src.nutrient_requirements import (
    build_optimizer_constraints,
    convert_daily_intake_to_concentration,
)
from src.optimizer import optimize_feed
from src.quality_control import validate_formulation
from src.sample_freshness import evaluate_sample_freshness, SampleFreshnessError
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
    operational_mode: bool = False,
    compliance_evaluation_date: str | None = None,
    price_evaluation_date: str | None = None,
    price_max_age_days: int | None = None,
    sample_evaluation_date: str | None = None,
    sample_max_age_days: int | None = None,
    lot_dossiers: list[Mapping[str, Any]] | None = None,
    require_lot_dossiers: bool = False,
    lot_intake_reviews: list[Mapping[str, Any]] | None = None,
    require_lot_intake_reviews: bool = False,
    require_lot_dispositions: bool = False,
    inventory_ledger: Mapping[str, Any] | None = None,
    inventory_as_of_date: str | None = None,
    require_inventory_availability: bool = False,
    what_if_scenarios: list[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Select a profile phase and ingredient samples, optimize, QC, and simulate.

    Daily layer requirements are converted only when the caller supplies an
    explicit feed_intake object with value, unit, and analytical basis.
    """
    try:
        if not isinstance(operational_mode, bool):
            raise FormulationPipelineError("operational_mode must be a boolean.")
        if operational_mode:
            if allow_provisional_reference_basis:
                raise FormulationPipelineError(
                    "operational_mode does not permit provisional nutrient-reference basis; use only requirements with a confirmed analytical basis."
                )
            if not (require_lot_intake_reviews and require_lot_dispositions and require_inventory_availability):
                raise FormulationPipelineError(
                    "operational_mode requires require_lot_intake_reviews=true, require_lot_dispositions=true, and require_inventory_availability=true."
                )
            if not isinstance(price_evaluation_date, str):
                raise FormulationPipelineError(
                    "operational_mode requires an explicit price_evaluation_date (YYYY-MM-DD)."
                )
            try:
                price_date = date.fromisoformat(price_evaluation_date)
            except ValueError as exc:
                raise FormulationPipelineError(
                    "price_evaluation_date must be a valid ISO date (YYYY-MM-DD)."
                ) from exc
            if not isinstance(price_max_age_days, int) or isinstance(price_max_age_days, bool) or price_max_age_days < 0:
                raise FormulationPipelineError(
                    "operational_mode requires price_max_age_days as a non-negative integer."
                )
            if not isinstance(sample_evaluation_date, str):
                raise FormulationPipelineError(
                    "operational_mode requires an explicit sample_evaluation_date (YYYY-MM-DD)."
                )
            try:
                sample_date = date.fromisoformat(sample_evaluation_date)
            except ValueError as exc:
                raise FormulationPipelineError(
                    "sample_evaluation_date must be a valid ISO date (YYYY-MM-DD)."
                ) from exc
            if not isinstance(sample_max_age_days, int) or isinstance(sample_max_age_days, bool) or sample_max_age_days < 0:
                raise FormulationPipelineError(
                    "operational_mode requires sample_max_age_days as a non-negative integer."
                )
        if not isinstance(require_lot_dossiers, bool):
            raise FormulationPipelineError("require_lot_dossiers must be a boolean.")
        if not isinstance(require_lot_intake_reviews, bool):
            raise FormulationPipelineError("require_lot_intake_reviews must be a boolean.")
        if not isinstance(require_lot_dispositions, bool):
            raise FormulationPipelineError("require_lot_dispositions must be a boolean.")
        if not isinstance(require_inventory_availability, bool):
            raise FormulationPipelineError("require_inventory_availability must be a boolean.")
        if require_inventory_availability:
            if not isinstance(inventory_ledger, Mapping):
                raise FormulationPipelineError("require_inventory_availability is true; inventory_ledger object is required.")
            if not isinstance(inventory_as_of_date, str) or not inventory_as_of_date.strip():
                raise FormulationPipelineError("require_inventory_availability is true; inventory_as_of_date is required.")
        elif inventory_ledger is not None or inventory_as_of_date is not None:
            raise FormulationPipelineError("inventory_ledger and inventory_as_of_date require require_inventory_availability=true.")
        if require_lot_dispositions and not require_lot_intake_reviews:
            raise FormulationPipelineError(
                "require_lot_dispositions requires require_lot_intake_reviews; decision records are linked to intake reviews."
            )
        if require_lot_intake_reviews and require_lot_dossiers:
            raise FormulationPipelineError(
                "Use require_lot_intake_reviews without require_lot_dossiers; intake review records contain their dossiers."
            )
        if require_lot_intake_reviews and lot_dossiers is not None:
            raise FormulationPipelineError(
                "Do not pass lot_dossiers with require_lot_intake_reviews; provide each dossier inside lot_intake_reviews."
            )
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
        try:
            nutrient_coverage = build_nutrient_coverage_report(
                profile_id=profile_id,
                phase_id=phase_id,
                phase_observation=phase_observation,
                ingredient_catalog=ingredient_catalog,
                sample_selection=sample_selection,
                feed_intake=feed_intake,
                requirements=normalized_requirements,
            )
        except NutrientCoverageError as exc:
            raise FormulationPipelineError(f"Nutrient evidence coverage report failed: {exc}") from exc
        selected_price_currencies = {
            sample.get("price_currency")
            for sample in selected_samples.values()
        }
        if len(selected_price_currencies) != 1:
            raise FormulationPipelineError(
                "All selected ingredient prices must use the same currency before optimization; "
                f"found {sorted(str(currency) for currency in selected_price_currencies)}. "
                "Convert prices using an explicit, dated, traceable exchange-rate assumption before rerunning."
            )
        price_freshness = None
        sample_freshness = None
        if operational_mode:
            price_freshness = {
                "evaluation_date": price_evaluation_date,
                "maximum_age_days": price_max_age_days,
                "selected_ingredients": {},
            }
            for ingredient_id, sample in selected_samples.items():
                try:
                    quoted_date = date.fromisoformat(sample["price_as_of"])
                except (KeyError, TypeError, ValueError) as exc:
                    raise FormulationPipelineError(
                        f"Operational price date is missing or invalid for {ingredient_id}."
                    ) from exc
                age_days = (price_date - quoted_date).days
                if age_days < 0:
                    raise FormulationPipelineError(
                        f"Price date for {ingredient_id} is in the future relative to price_evaluation_date."
                    )
                if age_days > price_max_age_days:
                    raise FormulationPipelineError(
                        f"Price for {ingredient_id} is stale ({age_days} days old; maximum allowed is {price_max_age_days} days). Refresh the supplier quotation or explicitly widen the approved age window."
                    )
                price_freshness["selected_ingredients"][ingredient_id] = {
                    "selected_price_id": sample.get("selected_price_id"),
                    "price_as_of": quoted_date.isoformat(),
                    "age_days": age_days,
                    "price_source": sample.get("price_source"),
                    "historical_quote_count": len(sample.get("price_history", [])),
                    "status": "within_configured_validity_window",
                }
            try:
                sample_freshness = evaluate_sample_freshness(
                    selected_samples,
                    evaluation_date=sample_evaluation_date,
                    maximum_age_days=sample_max_age_days,
                )
            except SampleFreshnessError as exc:
                raise FormulationPipelineError(str(exc)) from exc
        if operational_mode:
            catalog_by_id = {
                item.get("ingredient_id"): item
                for item in ingredient_catalog.get("ingredients", [])
                if isinstance(item, Mapping)
            }
            for ingredient_id, sample_id in sample_selection.items():
                ingredient = catalog_by_id.get(ingredient_id)
                if ingredient is None:
                    raise FormulationPipelineError(
                        f"operational_mode could not resolve catalogue ingredient {ingredient_id}."
                    )
                if not isinstance(ingredient.get("ingredient_class"), str) or not ingredient["ingredient_class"].strip():
                    raise FormulationPipelineError(
                        f"operational_mode requires a verified ingredient_class for {ingredient_id}."
                    )
                sample = next(
                    (item for item in ingredient.get("samples", []) if isinstance(item, Mapping) and item.get("sample_id") == sample_id),
                    None,
                )
                if sample is None:
                    raise FormulationPipelineError(
                        f"operational_mode could not resolve selected sample {ingredient_id}/{sample_id}."
                    )
                for field in ("supplier", "lot_id"):
                    if not isinstance(sample.get(field), str) or not sample[field].strip():
                        raise FormulationPipelineError(
                            f"operational_mode requires {field} for selected sample {ingredient_id}/{sample_id}."
                        )
                indicators = sample.get("quality_indicators")
                if not isinstance(indicators, list) or not indicators:
                    raise FormulationPipelineError(
                        f"operational_mode requires a non-empty, report-linked quality-indicator panel for {ingredient_id}/{sample_id}; panel completeness still needs QA review."
                    )
                analyses = sample.get("nutrient_analyses", {})
                analysis_types = [
                    record.get("result_type")
                    for record in analyses.values()
                    if isinstance(record, Mapping)
                ] if isinstance(analyses, Mapping) else []
                if "measured" not in analysis_types:
                    raise FormulationPipelineError(
                        f"operational_mode requires at least one measured nutrient result for selected sample {ingredient_id}/{sample_id}; reference-only samples are not accepted."
                    )
                if not isinstance(analyses, Mapping):
                    raise FormulationPipelineError(
                        f"operational_mode requires nutrient analyses for selected sample {ingredient_id}/{sample_id}."
                    )
                for nutrient_id in constraints_with_metadata:
                    analysis = analyses.get(nutrient_id)
                    if not isinstance(analysis, Mapping) or analysis.get("result_type") != "measured":
                        raise FormulationPipelineError(
                            f"operational_mode requires a measured laboratory result for optimizer nutrient {ingredient_id}/{sample_id}/{nutrient_id}; predicted/calculated values may be retained as supplementary reference data but cannot drive an operational constraint."
                        )
                if any(item.get("result_type") != "measured" for item in indicators if isinstance(item, Mapping)):
                    raise FormulationPipelineError(
                        f"operational_mode requires measured, report-linked quality indicators for {ingredient_id}/{sample_id}."
                    )

        inventory_control = {
            "enabled": require_inventory_availability,
            "status": "not_required",
            "as_of_date": None,
            "lots": [],
            "ingredient_stock_caps_kg": {},
            "notice": "Inventory is derived book stock only; physical quantity and warehouse conditions are not verified.",
        }
        if require_inventory_availability:
            try:
                inventory_report = evaluate_inventory_ledger(
                    inventory_ledger, as_of_date=inventory_as_of_date
                )
            except IngredientInventoryError as exc:
                raise FormulationPipelineError(f"Inventory availability gate failed: {exc}") from exc
            inventory_by_sample = {
                (item["ingredient_id"], item["lot_id"], item["sample_id"]): item
                for item in inventory_report["lots"]
                if item["sample_id"] is not None
            }
            catalog_names = {
                item["ingredient_id"]: item["name"]
                for item in ingredient_catalog.get("ingredients", [])
                if isinstance(item, Mapping)
            }
            caps = {}
            inventory_links = []
            for row_index, (ingredient_id, sample_info) in enumerate(selected_samples.items()):
                lot_id = sample_info.get("lot_id")
                if not isinstance(lot_id, str) or not lot_id.strip():
                    raise FormulationPipelineError(
                        f"Inventory gate requires a lot_id on selected sample {ingredient_id}/{sample_info['sample_id']}."
                    )
                key = (ingredient_id, lot_id, sample_info["sample_id"])
                stock = inventory_by_sample.get(key)
                if stock is None:
                    raise FormulationPipelineError(
                        f"Inventory gate has no exact lot/sample balance for {ingredient_id}/{lot_id}/{sample_info['sample_id']}."
                    )
                if stock["inventory_status"] != "available" or stock["available_to_issue_kg"] <= 0:
                    raise FormulationPipelineError(
                        f"Inventory gate blocked {ingredient_id}/{lot_id}: status={stock['inventory_status']}, "
                        f"available={stock['available_to_issue_kg']} kg."
                    )
                available = float(stock["available_to_issue_kg"])
                if row_index >= len(matrix) or matrix[row_index]["name"] != catalog_names.get(ingredient_id):
                    raise FormulationPipelineError("Selected ingredient matrix order does not match catalogue identity.")
                lower = float(matrix[row_index]["min_kg"])
                if available < lower:
                    raise FormulationPipelineError(
                        f"Inventory for {ingredient_id}/{lot_id} is {available} kg, below minimum inclusion {lower} kg."
                    )
                configured_max = matrix[row_index]["max_kg"]
                matrix[row_index]["max_kg"] = available if configured_max is None else min(float(configured_max), available)
                caps[ingredient_id] = matrix[row_index]["max_kg"]
                inventory_links.append({
                    "ingredient_id": ingredient_id,
                    "lot_id": lot_id,
                    "sample_id": sample_info["sample_id"],
                    "inventory_status": stock["inventory_status"],
                    "available_to_issue_kg": available,
                    "optimizer_max_kg": matrix[row_index]["max_kg"],
                    "location": stock["location"],
                    "expiry_date": stock["expiry_date"],
                })
            inventory_control = {
                "enabled": True,
                "status": "selected_samples_have_available_human_accepted_stock",
                "as_of_date": inventory_report["as_of_date"],
                "lots": inventory_links,
                "ingredient_stock_caps_kg": caps,
                "notice": "Selected sample lots have book stock linked to a structurally validated human accepted_for_use decision. Stock caps constrain optimizer maximum inclusion; physical stock, safety, legal conformity, authority and release are not independently verified.",
            }
        lot_gate_enabled = require_lot_dossiers or require_lot_intake_reviews
        lot_traceability = {
            "enabled": lot_gate_enabled,
            "status": "not_required",
            "linked_selected_sample_count": 0,
            "links": [],
            "human_disposition_required": bool(lot_gate_enabled),
            "release_status": "not_authorized_by_software",
            "notice": "Lot traceability and intake evidence checks do not assess safety or approve lot release.",
        }
        if lot_gate_enabled:
            intake_reports_by_sample: dict[tuple[str, str], dict[str, Any]] = {}
            dispositions_by_sample: dict[tuple[str, str], dict[str, Any]] = {}
            dossiers_by_sample: dict[tuple[str, str], Mapping[str, Any]] = {}
            if require_lot_intake_reviews:
                if not isinstance(lot_intake_reviews, list) or not lot_intake_reviews:
                    raise FormulationPipelineError(
                        "require_lot_intake_reviews is true; a non-empty lot_intake_reviews list is required."
                    )
                dossier_records = []
                for index, record in enumerate(lot_intake_reviews):
                    if not isinstance(record, Mapping):
                        raise FormulationPipelineError(f"lot_intake_reviews[{index}] must be an object.")
                    dossier = record.get("dossier")
                    intake_review = record.get("intake_review")
                    if not isinstance(dossier, Mapping) or not isinstance(intake_review, Mapping):
                        raise FormulationPipelineError(
                            f"lot_intake_reviews[{index}] must contain dossier and intake_review objects."
                        )
                    try:
                        intake_report = build_lot_intake_review(dossier, intake_review)
                    except IngredientIntakeError as exc:
                        raise FormulationPipelineError(
                            f"Lot intake review validation failed at lot_intake_reviews[{index}]: {exc}"
                        ) from exc
                    key = (intake_report["ingredient_id"], dossier.get("sample", {}).get("sample_id"))
                    if key in intake_reports_by_sample:
                        raise FormulationPipelineError(
                            f"Duplicate lot intake review for sample {key[0]}/{key[1]}."
                        )
                    intake_reports_by_sample[key] = intake_report
                    dossiers_by_sample[key] = dossier
                    if require_lot_dispositions:
                        raw_disposition = record.get("disposition")
                        if not isinstance(raw_disposition, Mapping):
                            raise FormulationPipelineError(
                                f"lot_intake_reviews[{index}].disposition is required when require_lot_dispositions is true."
                            )
                        try:
                            disposition_report = build_lot_disposition(
                                dossier, intake_report, raw_disposition
                            )
                        except IngredientDispositionError as exc:
                            raise FormulationPipelineError(
                                f"Human lot disposition validation failed at lot_intake_reviews[{index}]: {exc}"
                            ) from exc
                        if disposition_report["decision"] != "accepted_for_use":
                            raise FormulationPipelineError(
                                "Human lot disposition gate blocked formulation for sample "
                                + f"{key[0]}/{key[1]} (decision={disposition_report['decision']})."
                            )
                        dispositions_by_sample[key] = disposition_report
                    dossier_records.append(dossier)
                dossiers_for_linking = dossier_records
            else:
                if not isinstance(lot_dossiers, list) or not lot_dossiers:
                    raise FormulationPipelineError(
                        "require_lot_dossiers is true; a non-empty lot_dossiers list is required."
                    )
                dossiers_for_linking = lot_dossiers

            try:
                link_report = validate_catalog_lot_links(ingredient_catalog, dossiers_for_linking)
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
                record_label = "intake reviews" if require_lot_intake_reviews else "dossiers"
                gate_name = "lot intake review" if require_lot_intake_reviews else "lot dossier"
                raise FormulationPipelineError(
                    f"Lot {gate_name} gate failed; selected samples lack matching {record_label}: "
                    + ", ".join(sorted(missing_selected))
                )
            selected_links = []
            for ingredient_id, sample_info in selected_samples.items():
                key = (ingredient_id, sample_info["sample_id"])
                link = dict(linked[key])
                if require_lot_intake_reviews:
                    intake_report = intake_reports_by_sample.get(key)
                    if intake_report is None:
                        raise FormulationPipelineError(
                            "Lot intake review gate failed; selected samples lack intake reviews: "
                            + f"{ingredient_id}/{sample_info['sample_id']}"
                        )
                    if intake_report["review_status"] != "complete_for_authorized_human_decision":
                        raise FormulationPipelineError(
                            "Lot intake review gate failed; selected sample is on hold for human review: "
                            + f"{ingredient_id}/{sample_info['sample_id']} "
                            + f"(status={intake_report['review_status']})."
                        )
                    link["intake_review"] = {
                        "receipt_id": intake_report["receipt_id"],
                        "review_status": intake_report["review_status"],
                        "checklist_configuration_status": intake_report["checklist_configuration_status"],
                        "reviewer": intake_report["reviewer"],
                        "safety_status": intake_report["safety_status"],
                        "regulatory_compliance_status": intake_report["regulatory_compliance_status"],
                        "release_status": intake_report["release_status"],
                    }
                    if require_lot_dispositions:
                        link["human_disposition"] = dispositions_by_sample[key]
                selected_links.append(link)

            # When inventory and human disposition gates are both enabled, bind
            # the inventory's accepted disposition to the same catalogue-linked
            # dossier and intake review used by the formulation gate. Matching
            # only ingredient/lot/sample IDs is insufficient: a different lab
            # report or a different human decision must not authorize the stock.
            if require_inventory_availability and require_lot_intake_reviews and require_lot_dispositions:
                inventory_events = inventory_ledger.get("events", [])
                for ingredient_id, sample_info in selected_samples.items():
                    key = (ingredient_id, sample_info["sample_id"])
                    lot_id = sample_info.get("lot_id")
                    disposition_events = [
                        event for event in inventory_events
                        if isinstance(event, Mapping)
                        and event.get("event_type") == "disposition"
                        and event.get("ingredient_id") == ingredient_id
                        and event.get("lot_id") == lot_id
                    ]
                    if len(disposition_events) != 1:
                        raise FormulationPipelineError(
                            "Inventory/disposition evidence binding requires exactly one disposition event for "
                            + f"{ingredient_id}/{lot_id}."
                        )
                    inventory_event = disposition_events[0]
                    inventory_dossier = inventory_event.get("dossier")
                    inventory_intake = inventory_event.get("intake_review")
                    inventory_disposition = inventory_event.get("disposition")
                    if not all(isinstance(item, Mapping) for item in (
                        inventory_dossier, inventory_intake, inventory_disposition
                    )):
                        raise FormulationPipelineError(
                            f"Inventory disposition evidence is incomplete for {ingredient_id}/{lot_id}."
                        )
                    try:
                        inventory_link_report = validate_catalog_lot_links(
                            ingredient_catalog, [inventory_dossier]
                        )
                        inventory_link = inventory_link_report["links"][0]
                        inventory_intake_report = build_lot_intake_review(
                            inventory_dossier, inventory_intake
                        )
                        inventory_disposition_report = build_lot_disposition(
                            inventory_dossier, inventory_intake_report, inventory_disposition
                        )
                    except (CatalogLotLinkError, IngredientIntakeError, IngredientDispositionError, IndexError) as exc:
                        raise FormulationPipelineError(
                            "Inventory disposition evidence could not be rebound to the selected catalogue sample "
                            + f"{ingredient_id}/{sample_info['sample_id']}: {exc}"
                        ) from exc
                    expected_link = linked[key]
                    if inventory_link != expected_link:
                        raise FormulationPipelineError(
                            "Inventory disposition dossier does not match the catalogue-linked laboratory evidence for "
                            + f"{ingredient_id}/{sample_info['sample_id']}."
                        )
                    if inventory_intake_report != intake_reports_by_sample.get(key):
                        raise FormulationPipelineError(
                            "Inventory disposition intake review differs from the selected sample's validated intake review for "
                            + f"{ingredient_id}/{sample_info['sample_id']}."
                        )
                    if inventory_disposition_report != dispositions_by_sample.get(key):
                        raise FormulationPipelineError(
                            "Inventory human disposition differs from the selected sample's accepted disposition for "
                            + f"{ingredient_id}/{sample_info['sample_id']}."
                        )

            lot_traceability = {
                "enabled": True,
                "status": ("all_selected_samples_linked_intake_complete_and_human_accepted" if require_lot_dispositions else "all_selected_samples_linked_and_intake_complete") if require_lot_intake_reviews else "all_selected_samples_linked",
                "linked_selected_sample_count": len(selected_links),
                "links": selected_links,
                "unlinked_catalog_samples": link_report["unlinked_catalog_samples"],
                "human_disposition_required": True,
                "release_status": "not_authorized_by_software",
                "notice": "All selected samples have matching lot dossiers and, where required, complete intake evidence. Human acceptance is separately recorded only when the disposition gate is enabled. Software does not authenticate authority, certify safety, establish legal conformity, or authorize release.",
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
        formulation_analysis = analyze_formulation(
            matrix, optimizer_constraints, optimized.quantities,
            batch_weight_kg=optimized.batch_weight_kg,
        )
        scenario_analysis = None
        if what_if_scenarios is not None:
            if not isinstance(what_if_scenarios, list):
                raise FormulationPipelineError("what_if_scenarios must be a list when provided.")
            scenario_analysis = compare_formulation_scenarios(
                optimizer_ingredients, formulation, what_if_scenarios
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

        operational_readiness = None
        if operational_mode:
            regulatory_statuses = {
                ingredient_id: report["overall_status"]
                for ingredient_id, report in compliance_reports.items()
            }
            if any(status == "nonconforming" for status in regulatory_statuses.values()):
                regulatory_gate = "blocked_nonconforming"
            elif any(status != "conforming_to_evaluated_rules" for status in regulatory_statuses.values()):
                regulatory_gate = "blocked_pending_verified_iranian_rules_or_required_tests"
            else:
                regulatory_gate = "conforming_to_evaluated_rules_human_review_still_required"
            nutrient_result_type_counts = {}
            for ingredient_id, sample_id in sample_selection.items():
                ingredient = next(
                    item for item in ingredient_catalog.get("ingredients", [])
                    if isinstance(item, Mapping) and item.get("ingredient_id") == ingredient_id
                )
                sample = next(
                    item for item in ingredient.get("samples", [])
                    if isinstance(item, Mapping) and item.get("sample_id") == sample_id
                )
                counts = {"measured": 0, "predicted": 0, "calculated": 0}
                for record in sample.get("nutrient_analyses", {}).values():
                    if isinstance(record, Mapping) and record.get("result_type") in counts:
                        counts[record["result_type"]] += 1
                nutrient_result_type_counts[ingredient_id] = counts
            try:
                operational_readiness = build_operational_readiness_report(
                    nutrient_result_type_counts=nutrient_result_type_counts,
                    price_freshness=price_freshness,
                    sample_freshness=sample_freshness,
                    lot_traceability=lot_traceability,
                    inventory_control=inventory_control,
                    regulatory_statuses=regulatory_statuses,
                    nutrient_coverage=nutrient_coverage,
                )
            except OperationalReadinessError as exc:
                raise FormulationPipelineError(f"Operational readiness report could not be built: {exc}") from exc
            operational_readiness["regulatory_gate"] = regulatory_gate

        return {
            "status": "success",
            "operational_mode": operational_mode,
            "operational_readiness": operational_readiness,
            "nutrient_coverage": deepcopy(nutrient_coverage),
            "price_freshness": deepcopy(price_freshness),
            "sample_freshness": deepcopy(sample_freshness),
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
            "formulation_analysis": deepcopy(formulation_analysis),
            "scenario_analysis": deepcopy(scenario_analysis),
            "selected_ingredient_samples": deepcopy(selected_samples),
            "lot_traceability": deepcopy(lot_traceability),
            "inventory_control": deepcopy(inventory_control),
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
                "Operational mode, when enabled, requires measured nutrient analyses, supplier/lot identity, a non-empty quality-indicator panel, completed lot intake review, human lot acceptance, and exact available inventory; it still does not authorize feed release.",
                "Optional lot traceability verifies sample/lot/report identity only; it does not assess safety or authorize lot release.",
                "Optional lot intake review requires the configured checklist to be complete before optimization; final acceptance and release remain human decisions.",
                "Optional inventory control caps ingredient inclusion at book stock for the exact selected lot/sample and blocks quarantine, rejected, held, expired, or insufficient stock; it does not verify physical inventory.",
            ],
        }
    except FormulationPipelineError:
        raise
    except Exception as exc:
        raise FormulationPipelineError(
            f"Formulation pipeline failed for {profile_id}/{phase_id}: {exc}"
        ) from exc
