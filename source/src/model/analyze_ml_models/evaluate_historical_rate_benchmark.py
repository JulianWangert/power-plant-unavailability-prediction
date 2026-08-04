"""Evaluate a causal smoothed historical-rate onset benchmark.

The benchmark is deliberately outside the learned model matrix. It evaluates
one information-set-invariant score on the full and complete-SMARD cohorts,
both official split strategies, and all nine outage-onset target windows. The
score for resource ``u`` at origin ``t`` and horizon ``k`` is

``(N[u,t,k] + kappa * pi[group(u),k]) / (M[u,t,k] + kappa)``.

Only earlier risk-set origins whose complete target window ends strictly before
``t`` update ``N`` and ``M``. Technology priors are estimated from the official
base-fit partition, the shrinkage strength is fixed before evaluation, and the
binary decision threshold is selected on the official threshold partition.
Every final-test population is hash-matched to retained cohort-matched
LightGBM predictions before results are written.
"""

from __future__ import annotations

import argparse
from collections import deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, matthews_corrcoef

from model.analyze_ml_models.evaluate_model_matrix import (
    DEFAULT_CONFIDENCE_LEVEL,
    DEFAULT_MULTIPLIER_DRAWS,
    DEFAULT_RANDOM_SEED,
    ModelRunSpec,
    _comparison_seed,
    _load_prediction_for_pairing,
    _stable_model_data_file_identity,
    _validate_inference_configuration,
    binary_mcc_influence,
    paired_cluster_influence_interval,
    ranking_metric_influence,
)
from model.data_io.contracts import (
    ANALYTICS_TARGET_WINDOWS_HOURS,
    MODEL_SAFE_PURGE_HOURS,
    START_TARGET_COLUMNS,
)
from model.data_io.feature_sets import (
    INFORMATION_SET_KNOWN_AT_T,
    MODEL_TYPE_BASELINE,
    MODEL_TYPE_CALENDAR_HISTORY,
    MODEL_TYPE_PAIRED_BASELINE,
    MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
)
from model.data_io.parquet_io import (
    iter_parquet_frame_batches,
    parquet_schema_columns,
    resolve_project_path,
)
from model.data_io.streaming.contracts import (
    SPLIT_STRATEGY_CHOICES,
    SPLIT_STRATEGY_RESOURCE_EIC,
    SPLIT_STRATEGY_TIME,
    StreamingSplitPlan,
    serialize_streaming_split_plan,
)
from model.data_io.streaming.runtime import infer_model_streaming_split_plan
from model.evaluation.binary_decision import (
    DEFAULT_OPTUNA_MIN_PRECISION,
    DEFAULT_OPTUNA_MIN_PREDICTED_POSITIVES,
    DEFAULT_OPTUNA_MIN_TRUE_POSITIVES,
    DEFAULT_THRESHOLD_SELECTION_OBJECTIVE_METRIC,
    _best_binary_decision_threshold,
)
from model.model_matrix_contract import MODEL_FAMILY_LIGHTGBM
from model.output_paths import DEFAULT_RUN_VARIANT
from model.run_generation_contract import (
    input_batch_context,
    sha256_file,
)


PROJECT_ROOT = Path(__file__).resolve().parents[3]
MODEL_OUTPUT_ROOT = PROJECT_ROOT / "outputs" / "model"
DEFAULT_DATA_DIR = MODEL_OUTPUT_ROOT / "data_io"
DEFAULT_FULL_PARQUET = DEFAULT_DATA_DIR / "known_at_t.parquet"
DEFAULT_PAIRED_PARQUET = DEFAULT_DATA_DIR / "known_at_t_smard.parquet"
DEFAULT_OUTPUT_CSV = (
    PROJECT_ROOT / "outputs" / "thesis_figures" / "historical_rate_benchmark.csv"
)
DEFAULT_METADATA_JSON = DEFAULT_OUTPUT_CSV.with_suffix(".json")
DEFAULT_REFERENCE_CSV = (
    PROJECT_ROOT
    / "outputs"
    / "thesis_figures"
    / "calendar_history_lightgbm_start_benchmark.csv"
)
DEFAULT_REFERENCE_METADATA_JSON = DEFAULT_REFERENCE_CSV.with_suffix(".json")

HISTORICAL_RATE_BENCHMARK_CONTRACT_VERSION = 2
HISTORY_GROUP_COLUMN = "psr_type"
MISSING_HISTORY_GROUP = "__missing__"
DEFAULT_HISTORY_KAPPA = 8_760.0
HOUR_NS = 3_600_000_000_000
EXPECTED_CELL_COUNT = (
    2 * len(SPLIT_STRATEGY_CHOICES) * len(START_TARGET_COLUMNS)
)
REFERENCE_CONTRACT_VERSION = 3
EXPECTED_REFERENCE_CELL_COUNT = 72


class HistoricalRateBenchmarkError(RuntimeError):
    """Raised when the historical-rate evidence contract cannot be supported."""


@dataclass(frozen=True)
class CohortSpec:
    """Input and retained-reference identities for one evaluation cohort."""

    cohort: str
    display_name: str
    model_profile: str
    compact_profile: str
    parquet_path: Path


@dataclass(frozen=True)
class ReferenceBenchmarkSource:
    """Strictly audited broad/compact LightGBM reference evidence."""

    metrics: pd.DataFrame
    metadata: Mapping[str, object]
    metrics_csv: Path
    metadata_json: Path
    metrics_sha256: str
    metadata_sha256: str


@dataclass
class ScoreBuffer:
    """Chunked scores and targets for one development or test partition."""

    canonical_by_resource: bool = False
    score_parts: list[np.ndarray] = field(default_factory=list)
    target_parts: list[np.ndarray] = field(default_factory=list)
    score_parts_by_resource: dict[str, list[np.ndarray]] = field(default_factory=dict)
    target_parts_by_resource: dict[str, list[np.ndarray]] = field(default_factory=dict)

    def append(
        self,
        scores: np.ndarray,
        target: np.ndarray,
        *,
        resources: np.ndarray | None = None,
    ) -> None:
        """Append one non-empty score/target block."""

        selected_scores = np.asarray(scores, dtype=np.float64)
        selected_target = np.asarray(target, dtype=np.int8)
        if selected_scores.shape != selected_target.shape:
            raise ValueError("Historical-rate scores and targets must align.")
        if selected_scores.size == 0:
            return
        if not np.isfinite(selected_scores).all():
            raise HistoricalRateBenchmarkError(
                "Historical-rate partition contains a non-finite score."
            )
        if np.any((selected_scores < 0.0) | (selected_scores > 1.0)):
            raise HistoricalRateBenchmarkError(
                "Historical-rate partition contains a score outside [0, 1]."
            )
        if not self.canonical_by_resource:
            self.score_parts.append(selected_scores.copy())
            self.target_parts.append(selected_target.copy())
            return
        if resources is None:
            raise ValueError("Canonical historical-rate scores require resources.")
        resource_values = np.asarray(resources, dtype=object).astype(str)
        if resource_values.shape != selected_scores.shape:
            raise ValueError("Historical-rate resources and scores must align.")
        for resource in np.unique(resource_values):
            selected = resource_values == resource
            key = str(resource)
            self.score_parts_by_resource.setdefault(key, []).append(
                selected_scores[selected].copy()
            )
            self.target_parts_by_resource.setdefault(key, []).append(
                selected_target[selected].copy()
            )

    def arrays(self) -> tuple[np.ndarray, np.ndarray]:
        """Return the concatenated score and target arrays."""

        if self.canonical_by_resource:
            if set(self.score_parts_by_resource) != set(self.target_parts_by_resource):
                raise HistoricalRateBenchmarkError(
                    "Canonical historical-rate score and target resources disagree."
                )
            if not self.score_parts_by_resource:
                return np.empty(0, dtype=np.float64), np.empty(0, dtype=np.int8)
            return (
                np.concatenate(
                    [
                        part
                        for resource in sorted(self.score_parts_by_resource)
                        for part in self.score_parts_by_resource[resource]
                    ]
                ),
                np.concatenate(
                    [
                        part
                        for resource in sorted(self.target_parts_by_resource)
                        for part in self.target_parts_by_resource[resource]
                    ]
                ),
            )
        if not self.score_parts:
            return np.empty(0, dtype=np.float64), np.empty(0, dtype=np.int8)
        return (
            np.concatenate(self.score_parts),
            np.concatenate(self.target_parts),
        )


@dataclass
class CanonicalPopulationBuffer:
    """Row hashes buffered by EIC for canonical resource/timestamp ordering."""

    parts_by_resource: dict[str, list[np.ndarray]] = field(default_factory=dict)

    def append(
        self,
        *,
        resources: np.ndarray,
        timestamps: pd.Series,
        resource_groups: np.ndarray,
        target: np.ndarray,
    ) -> None:
        """Append one source-ordered block without retaining identity columns."""

        resource_values = np.asarray(resources, dtype=object).astype(str)
        population = pd.DataFrame(
            {
                "resource_eic": resource_values,
                "timestamp": timestamps.reset_index(drop=True),
                "resource_group_id": np.asarray(resource_groups, dtype=object),
                "target": np.asarray(target, dtype=np.int8),
            }
        )
        row_hashes = pd.util.hash_pandas_object(
            population,
            index=False,
            categorize=True,
        ).to_numpy(dtype=np.uint64)
        for resource in np.unique(resource_values):
            selected = resource_values == resource
            self.parts_by_resource.setdefault(str(resource), []).append(
                row_hashes[selected].copy()
            )

    def hexdigest(self) -> str:
        """Return the official resource-EIC/timestamp canonical population hash."""

        digest = hashlib.sha256()
        for resource in sorted(self.parts_by_resource):
            for part in self.parts_by_resource[resource]:
                digest.update(part.tobytes())
        return digest.hexdigest()


@dataclass
class CausalHistoryState:
    """Expanding resource counts with delayed target-label availability."""

    resource_count: int
    positive_count: np.ndarray = field(init=False)
    exposure_count: np.ndarray = field(init=False)
    pending: deque[tuple[int, np.ndarray, np.ndarray]] = field(
        default_factory=deque
    )

    def __post_init__(self) -> None:
        if self.resource_count <= 0:
            raise ValueError("resource_count must be positive.")
        self.positive_count = np.zeros(self.resource_count, dtype=np.int64)
        self.exposure_count = np.zeros(self.resource_count, dtype=np.int64)

    def release_before(self, timestamp_ns: int) -> None:
        """Release labels whose target-window end is strictly before ``timestamp``."""

        while self.pending and self.pending[0][0] < timestamp_ns:
            _, resources, target = self.pending.popleft()
            np.add.at(self.exposure_count, resources, 1)
            np.add.at(self.positive_count, resources, target)

    def counts(self, resources: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Return positive and exposure counts for resource indexes."""

        indexes = np.asarray(resources, dtype=np.int64)
        return self.positive_count[indexes], self.exposure_count[indexes]

    def schedule(
        self,
        *,
        window_end_ns: int,
        resources: np.ndarray,
        target: np.ndarray,
    ) -> None:
        """Schedule one origin block for release after its target window ends."""

        resource_indexes = np.asarray(resources, dtype=np.int64)
        target_values = np.asarray(target, dtype=np.int8)
        if resource_indexes.shape != target_values.shape:
            raise ValueError("Scheduled resources and targets must align.")
        if resource_indexes.size == 0:
            return
        if self.pending and window_end_ns < self.pending[-1][0]:
            raise HistoricalRateBenchmarkError(
                "Historical-rate source timestamps are not monotonically ordered."
            )
        self.pending.append(
            (int(window_end_ns), resource_indexes.copy(), target_values.copy())
        )


@dataclass(frozen=True)
class PriorRates:
    """Fit-only technology and pooled rates for one split/horizon cell."""

    technology_rates: Mapping[str, float]
    pooled_rate: float
    positive_count: int
    exposure_count: int


@dataclass(frozen=True)
class CohortEvaluation:
    """In-memory evidence produced for one cohort."""

    metrics: pd.DataFrame
    split_plans: Mapping[str, tuple[StreamingSplitPlan, ...]]
    input_batch_id: str
    input_manifest_sha256: str


def smoothed_historical_rate(
    positive_count: np.ndarray | float | int,
    exposure_count: np.ndarray | float | int,
    group_prior: np.ndarray | float,
    *,
    kappa: float = DEFAULT_HISTORY_KAPPA,
) -> np.ndarray:
    """Return the shrinkage estimate ``(N + kappa*pi) / (M + kappa)``.

    Args:
        positive_count: Earlier positive eligible origins.
        exposure_count: Earlier eligible origins.
        group_prior: Fit-only technology rate with pooled back-off already applied.
        kappa: Positive prior-equivalent exposure count.

    Returns:
        A NumPy array of probabilities in the closed unit interval.
    """

    if not np.isfinite(kappa) or kappa <= 0.0:
        raise ValueError("kappa must be a finite positive number.")
    positives = np.asarray(positive_count, dtype=np.float64)
    exposures = np.asarray(exposure_count, dtype=np.float64)
    priors = np.asarray(group_prior, dtype=np.float64)
    if np.any(~np.isfinite(positives)) or np.any(positives < 0.0):
        raise ValueError("positive_count must be finite and non-negative.")
    if np.any(~np.isfinite(exposures)) or np.any(exposures < 0.0):
        raise ValueError("exposure_count must be finite and non-negative.")
    if np.any(positives > exposures):
        raise ValueError("positive_count cannot exceed exposure_count.")
    if np.any(~np.isfinite(priors)) or np.any((priors < 0.0) | (priors > 1.0)):
        raise ValueError("group_prior must be finite and within [0, 1].")
    result = (positives + float(kappa) * priors) / (exposures + float(kappa))
    return np.asarray(result, dtype=np.float64)


def _cohort_specs(
    *, full_parquet: Path, paired_parquet: Path
) -> tuple[CohortSpec, ...]:
    return (
        CohortSpec(
            cohort="full",
            display_name="Full cohort",
            model_profile=MODEL_TYPE_BASELINE,
            compact_profile=MODEL_TYPE_CALENDAR_HISTORY,
            parquet_path=Path(full_parquet),
        ),
        CohortSpec(
            cohort="paired",
            display_name="Complete-SMARD cohort",
            model_profile=MODEL_TYPE_PAIRED_BASELINE,
            compact_profile=MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
            parquet_path=Path(paired_parquet),
        ),
    )


def _required_columns(*, paired: bool) -> tuple[str, ...]:
    columns = (
        "resource_eic",
        "timestamp",
        HISTORY_GROUP_COLUMN,
        "unplanned_outage",
        *START_TARGET_COLUMNS,
    )
    if paired:
        return (*columns, "resource_group_id")
    return columns


def _validate_source_schema(path: Path, *, paired: bool) -> tuple[str, ...]:
    header = tuple(parquet_schema_columns(path))
    required = _required_columns(paired=paired)
    missing = sorted(set(required).difference(header))
    if missing:
        raise HistoricalRateBenchmarkError(
            f"Historical-rate source {path} is missing columns: {missing}."
        )
    return tuple(column for column in header if column in set(required))


def _normalize_timestamp(frame: pd.DataFrame) -> np.ndarray:
    parsed = pd.to_datetime(frame["timestamp"], utc=True, errors="coerce")
    if bool(parsed.isna().any()):
        raise HistoricalRateBenchmarkError(
            "Historical-rate source contains an invalid timestamp."
        )
    normalized = parsed.dt.as_unit("ns")
    frame["timestamp"] = normalized
    return normalized.array.asi8


def _binary_values(values: pd.Series, *, label: str) -> np.ndarray:
    if bool(values.isna().any()):
        raise HistoricalRateBenchmarkError(f"{label} contains null values.")
    numeric = pd.to_numeric(values, errors="coerce")
    invalid = numeric.isna() | ~numeric.isin((0, 1))
    if bool(invalid.any()):
        raise HistoricalRateBenchmarkError(
            f"{label} contains values outside the binary 0/1 contract."
        )
    return numeric.to_numpy(dtype=np.int8)


def _target_values(values: pd.Series) -> tuple[np.ndarray, np.ndarray]:
    eligible = values.notna().to_numpy(dtype=bool)
    numeric = pd.to_numeric(values, errors="coerce").fillna(0)
    invalid = eligible & ~numeric.isin((0, 1)).to_numpy(dtype=bool)
    if bool(invalid.any()):
        raise HistoricalRateBenchmarkError(
            "Historical-rate target contains values outside the binary 0/1 contract."
        )
    return eligible, numeric.to_numpy(dtype=np.int8)


def _technology_values(values: pd.Series) -> np.ndarray:
    return (
        values.astype("string")
        .str.strip()
        .fillna(MISSING_HISTORY_GROUP)
        .replace("", MISSING_HISTORY_GROUP)
        .astype(str)
        .to_numpy(dtype=object)
    )


def _resource_mapping(
    split_plans: Mapping[str, tuple[StreamingSplitPlan, ...]],
) -> tuple[tuple[str, ...], Mapping[str, int]]:
    resource_sets: list[frozenset[str]] = []
    for plan in split_plans[SPLIT_STRATEGY_RESOURCE_EIC]:
        resources = frozenset(
            plan.train_resources
            | plan.calibration_resources
            | plan.threshold_resources
            | plan.test_split.test_resources
        )
        resource_sets.append(resources)
    if not resource_sets or any(resources != resource_sets[0] for resources in resource_sets):
        raise HistoricalRateBenchmarkError(
            "Resource-disjoint plans do not share one target-blind resource universe."
        )
    ordered = tuple(sorted(resource_sets[0]))
    return ordered, {resource: index for index, resource in enumerate(ordered)}


def _resource_indexes(
    values: pd.Series, *, resource_to_index: Mapping[str, int]
) -> tuple[np.ndarray, np.ndarray]:
    resources = values.astype("string")
    if bool(resources.isna().any()):
        raise HistoricalRateBenchmarkError("resource_eic contains null values.")
    indexes = resources.map(resource_to_index)
    if bool(indexes.isna().any()):
        unexpected = sorted(resources.loc[indexes.isna()].astype(str).unique())
        raise HistoricalRateBenchmarkError(
            f"Source contains resources outside the split contract: {unexpected}."
        )
    return resources.astype(str).to_numpy(dtype=object), indexes.to_numpy(dtype=np.int32)


def _infer_split_plans(path: Path) -> dict[str, tuple[StreamingSplitPlan, ...]]:
    plans = {
        split_strategy: tuple(
            infer_model_streaming_split_plan(
                input_parquet=path,
                target_column=target_column,
                split_strategy=split_strategy,
            )
            for target_column in START_TARGET_COLUMNS
        )
        for split_strategy in SPLIT_STRATEGY_CHOICES
    }
    for horizon_index, plan in enumerate(plans[SPLIT_STRATEGY_TIME]):
        if (
            plan.calibration_start_timestamp is None
            or plan.threshold_start_timestamp is None
            or plan.test_start_timestamp is None
            or plan.purge_hours != MODEL_SAFE_PURGE_HOURS
        ):
            raise HistoricalRateBenchmarkError(
                f"Chronological plan {horizon_index} lacks the official four-block contract."
            )
    return plans


def _fit_mask(
    *,
    split_strategy: str,
    plan: StreamingSplitPlan,
    timestamp_ns: np.ndarray,
    resource_indexes: np.ndarray,
    train_resource_mask: np.ndarray,
) -> np.ndarray:
    if split_strategy == SPLIT_STRATEGY_TIME:
        if plan.calibration_start_timestamp is None:
            raise HistoricalRateBenchmarkError(
                "Chronological plan is missing calibration_start_timestamp."
            )
        train_end = (
            pd.Timestamp(plan.calibration_start_timestamp)
            - pd.Timedelta(hours=plan.purge_hours)
        ).value
        return timestamp_ns < train_end
    if split_strategy == SPLIT_STRATEGY_RESOURCE_EIC:
        return train_resource_mask[resource_indexes]
    raise ValueError(f"Unsupported split strategy: {split_strategy!r}.")


def _partition_mask(
    *,
    partition: str,
    split_strategy: str,
    plan: StreamingSplitPlan,
    timestamp_ns: np.ndarray,
    resource_indexes: np.ndarray,
    threshold_resource_mask: np.ndarray,
    test_resource_mask: np.ndarray,
) -> np.ndarray:
    if partition not in {"threshold", "test"}:
        raise ValueError("partition must be threshold or test.")
    if split_strategy == SPLIT_STRATEGY_TIME:
        if plan.threshold_start_timestamp is None or plan.test_start_timestamp is None:
            raise HistoricalRateBenchmarkError(
                "Chronological plan is missing threshold or test boundary."
            )
        test_start = pd.Timestamp(plan.test_start_timestamp).value
        if partition == "test":
            return timestamp_ns >= test_start
        threshold_start = pd.Timestamp(plan.threshold_start_timestamp).value
        threshold_end = (
            pd.Timestamp(plan.test_start_timestamp)
            - pd.Timedelta(hours=plan.purge_hours)
        ).value
        return (timestamp_ns >= threshold_start) & (timestamp_ns < threshold_end)
    if split_strategy == SPLIT_STRATEGY_RESOURCE_EIC:
        selected = (
            threshold_resource_mask if partition == "threshold" else test_resource_mask
        )
        return selected[resource_indexes]
    raise ValueError(f"Unsupported split strategy: {split_strategy!r}.")


def _resource_partition_masks(
    plans: tuple[StreamingSplitPlan, ...],
    *,
    resources: tuple[str, ...],
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    train = np.zeros((len(plans), len(resources)), dtype=bool)
    threshold = np.zeros_like(train)
    test = np.zeros_like(train)
    for horizon_index, plan in enumerate(plans):
        train[horizon_index] = np.isin(resources, tuple(plan.train_resources))
        threshold[horizon_index] = np.isin(
            resources, tuple(plan.threshold_resources)
        )
        test[horizon_index] = np.isin(
            resources, tuple(plan.test_split.test_resources)
        )
    return train, threshold, test


def _update_prior_stats(
    stats: dict[str, list[int]],
    *,
    technology: np.ndarray,
    target: np.ndarray,
) -> None:
    for group in np.unique(technology):
        group_mask = technology == group
        positive_count = int(np.sum(target[group_mask], dtype=np.int64))
        exposure_count = int(np.count_nonzero(group_mask))
        entry = stats.setdefault(str(group), [0, 0])
        entry[0] += positive_count
        entry[1] += exposure_count


def _collect_fit_priors(
    *,
    path: Path,
    read_columns: tuple[str, ...],
    split_plans: Mapping[str, tuple[StreamingSplitPlan, ...]],
    resource_to_index: Mapping[str, int],
    train_resource_masks: np.ndarray,
    chunk_rows: int,
) -> dict[tuple[str, int], PriorRates]:
    stats: dict[tuple[str, int], dict[str, list[int]]] = {
        (split_strategy, horizon_index): {}
        for split_strategy in SPLIT_STRATEGY_CHOICES
        for horizon_index in range(len(START_TARGET_COLUMNS))
    }
    last_timestamp_ns: int | None = None
    for chunk in iter_parquet_frame_batches(
        path,
        columns=read_columns,
        batch_rows=chunk_rows,
    ):
        timestamp_ns = _normalize_timestamp(chunk)
        if timestamp_ns.size:
            if last_timestamp_ns is not None and int(timestamp_ns[0]) < last_timestamp_ns:
                raise HistoricalRateBenchmarkError(
                    "Historical-rate source is not sorted by timestamp."
                )
            last_timestamp_ns = int(timestamp_ns[-1])
        _, resource_indexes = _resource_indexes(
            chunk["resource_eic"], resource_to_index=resource_to_index
        )
        technology = _technology_values(chunk[HISTORY_GROUP_COLUMN])
        anchor = _binary_values(chunk["unplanned_outage"], label="unplanned_outage")
        at_risk = anchor == 0
        for horizon_index, target_column in enumerate(START_TARGET_COLUMNS):
            target_present, target = _target_values(chunk[target_column])
            eligible = at_risk & target_present
            if not bool(eligible.any()):
                continue
            for split_strategy in SPLIT_STRATEGY_CHOICES:
                plan = split_plans[split_strategy][horizon_index]
                fit = _fit_mask(
                    split_strategy=split_strategy,
                    plan=plan,
                    timestamp_ns=timestamp_ns,
                    resource_indexes=resource_indexes,
                    train_resource_mask=train_resource_masks[horizon_index],
                )
                selected = eligible & fit
                if bool(selected.any()):
                    _update_prior_stats(
                        stats[(split_strategy, horizon_index)],
                        technology=technology[selected],
                        target=target[selected],
                    )

    priors: dict[tuple[str, int], PriorRates] = {}
    for key, group_stats in stats.items():
        positive_count = sum(value[0] for value in group_stats.values())
        exposure_count = sum(value[1] for value in group_stats.values())
        if exposure_count <= 0 or not 0 <= positive_count <= exposure_count:
            raise HistoricalRateBenchmarkError(
                f"Fit-only historical-rate prior {key} has invalid support."
            )
        pooled_rate = positive_count / exposure_count
        technology_rates = {
            group: group_positive / group_exposure
            for group, (group_positive, group_exposure) in group_stats.items()
            if group != MISSING_HISTORY_GROUP and group_exposure > 0
        }
        priors[key] = PriorRates(
            technology_rates=technology_rates,
            pooled_rate=float(pooled_rate),
            positive_count=int(positive_count),
            exposure_count=int(exposure_count),
        )
    return priors


def _prior_values(technology: np.ndarray, prior: PriorRates) -> np.ndarray:
    return np.fromiter(
        (
            prior.technology_rates.get(str(group), prior.pooled_rate)
            for group in technology
        ),
        dtype=np.float64,
        count=len(technology),
    )


def _collect_partition_scores(
    *,
    path: Path,
    read_columns: tuple[str, ...],
    split_plans: Mapping[str, tuple[StreamingSplitPlan, ...]],
    resources: tuple[str, ...],
    resource_to_index: Mapping[str, int],
    priors: Mapping[tuple[str, int], PriorRates],
    threshold_resource_masks: np.ndarray,
    test_resource_masks: np.ndarray,
    kappa: float,
    paired: bool,
    chunk_rows: int,
) -> tuple[
    dict[tuple[str, int, str], ScoreBuffer],
    dict[tuple[str, int], str],
]:
    buffers = {
        (split_strategy, horizon_index, partition): ScoreBuffer(
            canonical_by_resource=partition == "test"
        )
        for split_strategy in SPLIT_STRATEGY_CHOICES
        for horizon_index in range(len(START_TARGET_COLUMNS))
        for partition in ("threshold", "test")
    }
    population_buffers = {
        (split_strategy, horizon_index): CanonicalPopulationBuffer()
        for split_strategy in SPLIT_STRATEGY_CHOICES
        for horizon_index in range(len(START_TARGET_COLUMNS))
    }
    history_states = tuple(
        CausalHistoryState(resource_count=len(resources))
        for _ in START_TARGET_COLUMNS
    )
    last_timestamp_ns: int | None = None

    for chunk in iter_parquet_frame_batches(
        path,
        columns=read_columns,
        batch_rows=chunk_rows,
    ):
        timestamp_ns = _normalize_timestamp(chunk)
        if timestamp_ns.size:
            if last_timestamp_ns is not None and int(timestamp_ns[0]) < last_timestamp_ns:
                raise HistoricalRateBenchmarkError(
                    "Historical-rate source is not sorted by timestamp."
                )
            last_timestamp_ns = int(timestamp_ns[-1])
        resource_values, resource_indexes = _resource_indexes(
            chunk["resource_eic"], resource_to_index=resource_to_index
        )
        technology = _technology_values(chunk[HISTORY_GROUP_COLUMN])
        anchor = _binary_values(chunk["unplanned_outage"], label="unplanned_outage")
        at_risk = anchor == 0
        resource_groups = (
            chunk["resource_group_id"].astype("string").astype(str).to_numpy(object)
            if paired
            else resource_values
        )
        if paired and bool(chunk["resource_group_id"].isna().any()):
            raise HistoricalRateBenchmarkError(
                "Complete-SMARD source contains a null resource_group_id."
            )

        target_present_by_horizon: list[np.ndarray] = []
        target_by_horizon: list[np.ndarray] = []
        score_by_split = {
            split_strategy: np.full(
                (len(START_TARGET_COLUMNS), len(chunk)),
                np.nan,
                dtype=np.float64,
            )
            for split_strategy in SPLIT_STRATEGY_CHOICES
        }
        prior_rows = {
            (split_strategy, horizon_index): _prior_values(
                technology, priors[(split_strategy, horizon_index)]
            )
            for split_strategy in SPLIT_STRATEGY_CHOICES
            for horizon_index in range(len(START_TARGET_COLUMNS))
        }
        for target_column in START_TARGET_COLUMNS:
            present, target = _target_values(chunk[target_column])
            target_present_by_horizon.append(present)
            target_by_horizon.append(target)

        if len(chunk):
            change_points = np.flatnonzero(np.diff(timestamp_ns)) + 1
            starts = np.concatenate((np.array([0]), change_points))
            ends = np.concatenate((change_points, np.array([len(chunk)])))
        else:
            starts = np.empty(0, dtype=int)
            ends = np.empty(0, dtype=int)
        for start, end in zip(starts, ends, strict=True):
            current_timestamp_ns = int(timestamp_ns[start])
            rows = slice(int(start), int(end))
            current_resources = resource_indexes[rows]
            for horizon_index, (_, upper_hour) in enumerate(
                ANALYTICS_TARGET_WINDOWS_HOURS
            ):
                state = history_states[horizon_index]
                state.release_before(current_timestamp_ns)
                eligible = (
                    at_risk[rows] & target_present_by_horizon[horizon_index][rows]
                )
                if not bool(eligible.any()):
                    continue
                selected_resources = current_resources[eligible]
                positive_count, exposure_count = state.counts(selected_resources)
                chunk_positions = np.arange(start, end, dtype=np.int64)[eligible]
                for split_strategy in SPLIT_STRATEGY_CHOICES:
                    scores = smoothed_historical_rate(
                        positive_count,
                        exposure_count,
                        prior_rows[(split_strategy, horizon_index)][chunk_positions],
                        kappa=kappa,
                    )
                    score_by_split[split_strategy][
                        horizon_index, chunk_positions
                    ] = scores
                completion_ns = current_timestamp_ns + int(upper_hour) * HOUR_NS
                state.schedule(
                    window_end_ns=completion_ns,
                    resources=selected_resources,
                    target=target_by_horizon[horizon_index][rows][eligible],
                )

        for horizon_index in range(len(START_TARGET_COLUMNS)):
            eligible = at_risk & target_present_by_horizon[horizon_index]
            target = target_by_horizon[horizon_index]
            for split_strategy in SPLIT_STRATEGY_CHOICES:
                plan = split_plans[split_strategy][horizon_index]
                for partition in ("threshold", "test"):
                    partition_mask = _partition_mask(
                        partition=partition,
                        split_strategy=split_strategy,
                        plan=plan,
                        timestamp_ns=timestamp_ns,
                        resource_indexes=resource_indexes,
                        threshold_resource_mask=threshold_resource_masks[horizon_index],
                        test_resource_mask=test_resource_masks[horizon_index],
                    )
                    selected = eligible & partition_mask
                    if not bool(selected.any()):
                        continue
                    scores = score_by_split[split_strategy][horizon_index, selected]
                    buffers[(split_strategy, horizon_index, partition)].append(
                        scores,
                        target[selected],
                        resources=(
                            resource_values[selected] if partition == "test" else None
                        ),
                    )
                    if partition == "test":
                        population_buffers[(split_strategy, horizon_index)].append(
                            resources=resource_values[selected],
                            timestamps=chunk.loc[selected, "timestamp"],
                            resource_groups=resource_groups[selected],
                            target=target[selected],
                        )

    return buffers, {
        key: buffer.hexdigest() for key, buffer in population_buffers.items()
    }


def _target_window(target_column: str) -> str:
    prefix = "new_unplanned_outage_start_next_"
    if not target_column.startswith(prefix):
        raise ValueError(f"Unsupported onset target: {target_column!r}.")
    return target_column.removeprefix(prefix).removesuffix("h")


REFERENCE_COLUMNS = {
    "information_set",
    "cohort",
    "model_family",
    "calendar_history_profile",
    "baseline_profile",
    "run_variant",
    "split_strategy",
    "target_column",
    "n_samples",
    "positive_samples",
    "negative_samples",
    "resource_count",
    "resource_group_count",
    "test_population_digest",
    "population_identity_validated",
    "model_data_batch_id",
    "model_data_manifest_sha256",
    "baseline_run_generation_id",
    "calendar_history_run_generation_id",
    "baseline_input_signature_digest",
    "calendar_history_input_signature_digest",
    "baseline_prediction_path",
    "baseline_prediction_sha256",
    "calendar_history_prediction_path",
    "calendar_history_prediction_sha256",
    "baseline_raw_average_precision",
    "calendar_history_raw_average_precision",
    "baseline_selected_threshold_mcc",
    "calendar_history_selected_threshold_mcc",
}


def _is_sha256(value: object) -> bool:
    text = str(value)
    return len(text) == 64 and all(character in "0123456789abcdef" for character in text)


def load_reference_benchmark_source(
    metrics_csv: Path,
    metadata_json: Path,
) -> ReferenceBenchmarkSource:
    """Load the strict manifest-audited broad/compact LightGBM benchmark."""

    metrics_csv = Path(metrics_csv)
    metadata_json = Path(metadata_json)
    for path, label in (
        (metrics_csv, "reference metrics CSV"),
        (metadata_json, "reference metadata JSON"),
    ):
        if not path.is_file() or path.is_symlink():
            raise FileNotFoundError(f"Missing or invalid {label}: {path}.")
    try:
        metadata = json.loads(metadata_json.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HistoricalRateBenchmarkError(
            f"Cannot parse reference metadata {metadata_json}: {exc}."
        ) from exc
    if not isinstance(metadata, Mapping):
        raise HistoricalRateBenchmarkError("Reference metadata must be one object.")
    metrics_sha256 = sha256_file(metrics_csv)
    if (
        metadata.get("status") != "final"
        or metadata.get("contract_version") != REFERENCE_CONTRACT_VERSION
        or metadata.get("row_count") != EXPECTED_REFERENCE_CELL_COUNT
        or metadata.get("metrics_csv_sha256") != metrics_sha256
    ):
        raise HistoricalRateBenchmarkError(
            "Reference benchmark metadata is not the final hash-bound 72-cell export."
        )
    metrics = pd.read_csv(metrics_csv)
    missing = sorted(REFERENCE_COLUMNS.difference(metrics.columns))
    if missing:
        raise HistoricalRateBenchmarkError(
            f"Reference benchmark is missing columns: {missing}."
        )
    expected_cells = {
        (information_set, cohort, split, target)
        for information_set in ("known_at_t", "known_futures")
        for cohort in ("full", "paired")
        for split in SPLIT_STRATEGY_CHOICES
        for target in START_TARGET_COLUMNS
    }
    actual_cells = set(
        zip(
            metrics["information_set"].astype(str),
            metrics["cohort"].astype(str),
            metrics["split_strategy"].astype(str),
            metrics["target_column"].astype(str),
            strict=True,
        )
    )
    if (
        len(metrics) != EXPECTED_REFERENCE_CELL_COUNT
        or len(actual_cells) != len(metrics)
        or actual_cells != expected_cells
    ):
        raise HistoricalRateBenchmarkError(
            "Reference benchmark does not form the exact audited 72-cell matrix."
        )
    if not metrics["population_identity_validated"].eq(True).all():
        raise HistoricalRateBenchmarkError(
            "Every reference benchmark cell must validate population identity."
        )
    pairing = metadata.get("pairing_contract")
    if not isinstance(pairing, Mapping) or pairing.get(
        "population_identity_validated"
    ) is not True:
        raise HistoricalRateBenchmarkError(
            "Reference metadata lacks the strict population-pairing contract."
        )
    return ReferenceBenchmarkSource(
        metrics=metrics,
        metadata=metadata,
        metrics_csv=metrics_csv.resolve(),
        metadata_json=metadata_json.resolve(),
        metrics_sha256=metrics_sha256,
        metadata_sha256=sha256_file(metadata_json),
    )


def _reference_cell(
    source: ReferenceBenchmarkSource,
    *,
    cohort: CohortSpec,
    split: str,
    target: str,
    input_batch_id: str,
    input_manifest_sha256: str,
    source_sha256: str,
) -> dict[str, object]:
    selected = source.metrics.loc[
        source.metrics["information_set"].eq(INFORMATION_SET_KNOWN_AT_T)
        & source.metrics["cohort"].eq(cohort.cohort)
        & source.metrics["split_strategy"].eq(split)
        & source.metrics["target_column"].eq(target)
    ]
    if len(selected) != 1:
        raise HistoricalRateBenchmarkError(
            f"Reference benchmark has no unique cell for {cohort.cohort}/{split}/{target}."
        )
    row = selected.iloc[0]
    expected_profiles = (cohort.model_profile, cohort.compact_profile)
    if (
        str(row["model_family"]) != "lightgbm"
        or str(row["run_variant"]) != "default"
        or (
            str(row["baseline_profile"]),
            str(row["calendar_history_profile"]),
        )
        != expected_profiles
        or str(row["model_data_batch_id"]) != input_batch_id
        or str(row["model_data_manifest_sha256"]) != input_manifest_sha256
        or str(row["baseline_input_signature_digest"]) != source_sha256
        or str(row["calendar_history_input_signature_digest"]) != source_sha256
    ):
        raise HistoricalRateBenchmarkError(
            f"Reference cell is not bound to the current cohort source: "
            f"{cohort.cohort}/{split}/{target}."
        )
    for column in (
        "test_population_digest",
        "baseline_prediction_sha256",
        "calendar_history_prediction_sha256",
    ):
        if not _is_sha256(row[column]):
            raise HistoricalRateBenchmarkError(
                f"Reference cell has invalid {column}: {cohort.cohort}/{split}/{target}."
            )
    return {
        "population_digest": str(row["test_population_digest"]),
        "n_samples": int(row["n_samples"]),
        "positive_samples": int(row["positive_samples"]),
        "resource_count": int(row["resource_count"]),
        "resource_group_count": int(row["resource_group_count"]),
        "input_signature": source_sha256,
        "broad_raw_average_precision": float(
            row["baseline_raw_average_precision"]
        ),
        "broad_matthews_corrcoef": float(
            row["baseline_selected_threshold_mcc"]
        ),
        "broad_prediction_path": str(row["baseline_prediction_path"]),
        "broad_prediction_sha256": str(row["baseline_prediction_sha256"]),
        "broad_run_id": str(row["baseline_run_generation_id"]),
        "compact_raw_average_precision": float(
            row["calendar_history_raw_average_precision"]
        ),
        "compact_matthews_corrcoef": float(
            row["calendar_history_selected_threshold_mcc"]
        ),
        "compact_prediction_path": str(row["calendar_history_prediction_path"]),
        "compact_prediction_sha256": str(
            row["calendar_history_prediction_sha256"]
        ),
        "compact_run_id": str(row["calendar_history_run_generation_id"]),
    }


def _reference_run_spec(
    *,
    model_profile: str,
    split_strategy: str,
    target_column: str,
) -> ModelRunSpec:
    run_names = {
        MODEL_TYPE_BASELINE: MODEL_FAMILY_LIGHTGBM,
        MODEL_TYPE_CALENDAR_HISTORY: (
            f"{MODEL_FAMILY_LIGHTGBM}_{MODEL_TYPE_CALENDAR_HISTORY}"
        ),
        MODEL_TYPE_PAIRED_BASELINE: (
            f"{MODEL_FAMILY_LIGHTGBM}_{MODEL_TYPE_PAIRED_BASELINE}"
        ),
        MODEL_TYPE_PAIRED_CALENDAR_HISTORY: (
            f"{MODEL_FAMILY_LIGHTGBM}_{MODEL_TYPE_PAIRED_CALENDAR_HISTORY}"
        ),
    }
    try:
        run_name = run_names[model_profile]
    except KeyError as exc:
        raise ValueError(f"Unsupported historical-rate reference: {model_profile}.") from exc
    return ModelRunSpec(
        model_family=MODEL_FAMILY_LIGHTGBM,
        model_profile=model_profile,
        split_strategy=split_strategy,
        target_column=target_column,
        run_name=run_name,
        prediction_model_type=model_profile,
        run_variant=DEFAULT_RUN_VARIANT,
    )


def _load_reference_predictions(
    *,
    cohort: CohortSpec,
    split_strategy: str,
    target_column: str,
    reference: Mapping[str, object],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load and revalidate broad and compact predictions on canonical keys."""

    profiles = {
        "broad": cohort.model_profile,
        "compact": cohort.compact_profile,
    }
    loaded: dict[str, pd.DataFrame] = {}
    for role, model_profile in profiles.items():
        path = resolve_project_path(Path(str(reference[f"{role}_prediction_path"])))
        expected_sha256 = str(reference[f"{role}_prediction_sha256"])
        if sha256_file(path) != expected_sha256:
            raise HistoricalRateBenchmarkError(
                f"{role.capitalize()} reference predictions changed: {path}."
            )
        spec = _reference_run_spec(
            model_profile=model_profile,
            split_strategy=split_strategy,
            target_column=target_column,
        )
        loaded[role] = _load_prediction_for_pairing(
            path,
            spec=spec,
            information_set=INFORMATION_SET_KNOWN_AT_T,
            allow_historical_runtime_versions=True,
        )
        if sha256_file(path) != expected_sha256:
            raise HistoricalRateBenchmarkError(
                f"{role.capitalize()} reference predictions changed while loaded: "
                f"{path}."
            )
    broad = loaded["broad"]
    compact = loaded["compact"]
    for column in ("resource_eic", "timestamp", "resource_group_id", "target"):
        if not broad[column].reset_index(drop=True).equals(
            compact[column].reset_index(drop=True)
        ):
            raise HistoricalRateBenchmarkError(
                f"Broad and compact reference predictions disagree on {column} for "
                f"{cohort.cohort}/{split_strategy}/{target_column}."
            )
    return broad, compact


def _rate_interval_evidence(
    *,
    cohort: CohortSpec,
    split_strategy: str,
    target_column: str,
    test_scores: np.ndarray,
    test_target: np.ndarray,
    selected_prediction: np.ndarray,
    reference: Mapping[str, object],
    confidence_level: float,
    multiplier_draws: int,
    random_seed: int,
) -> dict[str, object]:
    """Compare the fixed historical-rate scores with both learned references."""

    broad, compact = _load_reference_predictions(
        cohort=cohort,
        split_strategy=split_strategy,
        target_column=target_column,
        reference=reference,
    )
    reference_target = broad["target"].to_numpy(dtype=np.int8)
    if not np.array_equal(test_target, reference_target):
        raise HistoricalRateBenchmarkError(
            f"Canonical historical-rate targets do not align with retained predictions "
            f"for {cohort.cohort}/{split_strategy}/{target_column}."
        )
    cluster_ids = broad["resource_group_id"].to_numpy(dtype=str)
    rate_ranking = ranking_metric_influence(test_target, test_scores)
    rate_mcc = binary_mcc_influence(test_target, selected_prediction)
    references = {"broad": broad, "compact": compact}
    evidence: dict[str, object] = {}
    first_interval: Mapping[str, object] | None = None
    for role, predictions in references.items():
        reference_ranking = ranking_metric_influence(
            test_target,
            predictions["raw_probability"].to_numpy(dtype=float),
        )
        reference_mcc = binary_mcc_influence(
            test_target,
            predictions["selected_prediction"].to_numpy(dtype=np.int8),
        )
        comparison_id = (
            f"historical_rate_vs_{role}_lightgbm:{cohort.cohort}:"
            f"{split_strategy}:{target_column}"
        )
        metric_inputs = {
            "raw_average_precision": (
                rate_ranking.raw_average_precision,
                reference_ranking.raw_average_precision,
                rate_ranking.raw_average_precision_influence,
                reference_ranking.raw_average_precision_influence,
            ),
            "matthews_corrcoef": (
                rate_mcc.matthews_corrcoef,
                reference_mcc.matthews_corrcoef,
                rate_mcc.matthews_corrcoef_influence,
                reference_mcc.matthews_corrcoef_influence,
            ),
        }
        evidence[f"rate_vs_{role}_paired_comparison_id"] = comparison_id
        evidence[f"{role}_lightgbm_decision_threshold"] = float(
            predictions.attrs["decision_threshold"]
        )
        for metric, (
            candidate_value,
            reference_value,
            candidate_influence,
            reference_influence,
        ) in metric_inputs.items():
            metric_seed = _comparison_seed(random_seed, comparison_id, metric)
            interval = paired_cluster_influence_interval(
                candidate_metric=float(candidate_value),
                reference_metric=float(reference_value),
                candidate_influence=candidate_influence,
                reference_influence=reference_influence,
                cluster_ids=cluster_ids,
                confidence_level=confidence_level,
                multiplier_draws=multiplier_draws,
                random_seed=metric_seed,
            )
            if first_interval is None:
                first_interval = interval
            evidence[f"rate_minus_{role}_{metric}_interval_difference"] = float(
                interval["difference"]
            )
            evidence[f"rate_minus_{role}_{metric}_ci_lower"] = float(
                interval["ci_lower"]
            )
            evidence[f"rate_minus_{role}_{metric}_ci_upper"] = float(
                interval["ci_upper"]
            )
            evidence[f"rate_minus_{role}_{metric}_standard_error"] = float(
                interval["standard_error"]
            )
            evidence[f"rate_minus_{role}_{metric}_random_seed"] = int(
                interval["random_seed"]
            )
    if first_interval is None:
        raise AssertionError("Historical-rate sensitivity produced no intervals.")
    evidence.update(
        {
            "sensitivity_confidence_level": float(
                first_interval["confidence_level"]
            ),
            "sensitivity_cluster_count": int(first_interval["cluster_count"]),
            "sensitivity_few_clusters": bool(first_interval["few_clusters"]),
            "sensitivity_cluster_unit": str(first_interval["cluster_unit"]),
            "sensitivity_inference_method": str(first_interval["inference_method"]),
            "sensitivity_inference_scope": str(first_interval["inference_scope"]),
            "sensitivity_dependence_scope": str(first_interval["dependence_scope"]),
            "sensitivity_multiplier_distribution": str(
                first_interval["multiplier_distribution"]
            ),
            "sensitivity_multiplier_draws": int(first_interval["multiplier_draws"]),
        }
    )
    return evidence


def _evaluate_buffers(
    *,
    cohort: CohortSpec,
    buffers: Mapping[tuple[str, int, str], ScoreBuffer],
    population_digests: Mapping[tuple[str, int], str],
    priors: Mapping[tuple[str, int], PriorRates],
    split_plans: Mapping[str, tuple[StreamingSplitPlan, ...]],
    reference_source: ReferenceBenchmarkSource,
    kappa: float,
    input_batch_id: str,
    input_manifest_sha256: str,
    source_sha256: str,
    source_edge_blake2b: str,
    confidence_level: float,
    multiplier_draws: int,
    random_seed: int,
) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for split_strategy in SPLIT_STRATEGY_CHOICES:
        for horizon_index, target_column in enumerate(START_TARGET_COLUMNS):
            threshold_scores, threshold_target = buffers[
                (split_strategy, horizon_index, "threshold")
            ].arrays()
            test_scores, test_target = buffers[
                (split_strategy, horizon_index, "test")
            ].arrays()
            if (
                threshold_scores.size == 0
                or test_scores.size == 0
                or np.unique(threshold_target).size != 2
                or np.unique(test_target).size != 2
            ):
                raise HistoricalRateBenchmarkError(
                    f"Rate cell {cohort.cohort}/{split_strategy}/{target_column} "
                    "does not contain both classes in threshold and test partitions."
                )
            decision_threshold, threshold_metrics = _best_binary_decision_threshold(
                threshold_target,
                threshold_scores,
                objective_metric=DEFAULT_THRESHOLD_SELECTION_OBJECTIVE_METRIC,
                min_precision=DEFAULT_OPTUNA_MIN_PRECISION,
                min_true_positives=DEFAULT_OPTUNA_MIN_TRUE_POSITIVES,
                min_predicted_positives=DEFAULT_OPTUNA_MIN_PREDICTED_POSITIVES,
            )
            selected_prediction = (test_scores >= decision_threshold).astype(np.int8)
            true_positive = int(
                np.count_nonzero((test_target == 1) & (selected_prediction == 1))
            )
            false_positive = int(
                np.count_nonzero((test_target == 0) & (selected_prediction == 1))
            )
            false_negative = int(
                np.count_nonzero((test_target == 1) & (selected_prediction == 0))
            )
            positive_precision = (
                true_positive / (true_positive + false_positive)
                if true_positive + false_positive
                else 0.0
            )
            positive_recall = (
                true_positive / (true_positive + false_negative)
                if true_positive + false_negative
                else 0.0
            )
            rate_population_digest = population_digests[
                (split_strategy, horizon_index)
            ]
            reference = _reference_cell(
                reference_source,
                cohort=cohort,
                split=split_strategy,
                target=target_column,
                input_batch_id=input_batch_id,
                input_manifest_sha256=input_manifest_sha256,
                source_sha256=source_sha256,
            )
            if reference["population_digest"] != rate_population_digest:
                raise HistoricalRateBenchmarkError(
                    f"Historical-rate and audited reference populations differ for "
                    f"{cohort.cohort}/{split_strategy}/{target_column}."
                )
            if (
                int(reference["n_samples"]) != int(test_target.size)
                or int(reference["positive_samples"])
                != int(np.count_nonzero(test_target == 1))
            ):
                raise HistoricalRateBenchmarkError(
                    f"Historical-rate and audited reference counts differ for "
                    f"{cohort.cohort}/{split_strategy}/{target_column}."
                )
            prior = priors[(split_strategy, horizon_index)]
            rate_ap = float(average_precision_score(test_target, test_scores))
            rate_mcc = float(matthews_corrcoef(test_target, selected_prediction))
            interval_evidence = _rate_interval_evidence(
                cohort=cohort,
                split_strategy=split_strategy,
                target_column=target_column,
                test_scores=test_scores,
                test_target=test_target,
                selected_prediction=selected_prediction,
                reference=reference,
                confidence_level=confidence_level,
                multiplier_draws=multiplier_draws,
                random_seed=random_seed,
            )
            row: dict[str, object] = {
                    "contract_version": HISTORICAL_RATE_BENCHMARK_CONTRACT_VERSION,
                    "cohort": cohort.cohort,
                    "cohort_label": cohort.display_name,
                    "information_set": INFORMATION_SET_KNOWN_AT_T,
                    "split_strategy": split_strategy,
                    "target_column": target_column,
                    "target_window": _target_window(target_column),
                    "horizon_index": horizon_index,
                    "history_group_column": HISTORY_GROUP_COLUMN,
                    "history_kappa": float(kappa),
                    "history_availability_rule": "origin_timestamp_plus_upper_hour_strictly_before_prediction_timestamp",
                    "history_resource_updates_across_partitions": True,
                    "fit_prior_positive_count": prior.positive_count,
                    "fit_prior_exposure_count": prior.exposure_count,
                    "fit_pooled_rate": prior.pooled_rate,
                    "fit_technology_rate_count": len(prior.technology_rates),
                    "threshold_samples": int(threshold_target.size),
                    "threshold_positive_samples": int(
                        np.count_nonzero(threshold_target == 1)
                    ),
                    "decision_threshold": float(decision_threshold),
                    "threshold_matthews_corrcoef": float(
                        threshold_metrics["threshold_matthews_corrcoef"]
                    ),
                    "threshold_strict_constraints_satisfied": bool(
                        threshold_metrics["threshold_strict_constraints_satisfied"]
                    ),
                    "n_samples": int(test_target.size),
                    "positive_samples": int(np.count_nonzero(test_target == 1)),
                    "negative_samples": int(np.count_nonzero(test_target == 0)),
                    "positive_share": float(np.mean(test_target)),
                    "resource_count": int(reference["resource_count"]),
                    "resource_group_count": int(reference["resource_group_count"]),
                    "raw_average_precision": rate_ap,
                    "matthews_corrcoef": rate_mcc,
                    "positive_precision": float(positive_precision),
                    "positive_recall": float(positive_recall),
                    "true_positive": true_positive,
                    "false_positive": false_positive,
                    "false_negative": false_negative,
                    "true_negative": int(
                        np.count_nonzero(
                            (test_target == 0) & (selected_prediction == 0)
                        )
                    ),
                    "broad_lightgbm_raw_average_precision": float(
                        reference["broad_raw_average_precision"]
                    ),
                    "broad_lightgbm_matthews_corrcoef": float(
                        reference["broad_matthews_corrcoef"]
                    ),
                    "compact_lightgbm_raw_average_precision": float(
                        reference["compact_raw_average_precision"]
                    ),
                    "compact_lightgbm_matthews_corrcoef": float(
                        reference["compact_matthews_corrcoef"]
                    ),
                    "rate_minus_broad_raw_average_precision": rate_ap
                    - float(reference["broad_raw_average_precision"]),
                    "rate_minus_broad_matthews_corrcoef": rate_mcc
                    - float(reference["broad_matthews_corrcoef"]),
                    "rate_minus_compact_raw_average_precision": rate_ap
                    - float(reference["compact_raw_average_precision"]),
                    "rate_minus_compact_matthews_corrcoef": rate_mcc
                    - float(reference["compact_matthews_corrcoef"]),
                    "test_population_digest": rate_population_digest,
                    "population_identity_validated": True,
                    "model_data_batch_id": input_batch_id,
                    "model_data_manifest_sha256": input_manifest_sha256,
                    "source_parquet_sha256": source_sha256,
                    "source_parquet_edge_blake2b": source_edge_blake2b,
                    "input_signature": str(reference["input_signature"]),
                    "broad_prediction_path": str(
                        reference["broad_prediction_path"]
                    ),
                    "broad_prediction_sha256": str(
                        reference["broad_prediction_sha256"]
                    ),
                    "broad_run_id": str(reference["broad_run_id"]),
                    "compact_prediction_path": str(
                        reference["compact_prediction_path"]
                    ),
                    "compact_prediction_sha256": str(
                        reference["compact_prediction_sha256"]
                    ),
                    "compact_run_id": str(reference["compact_run_id"]),
                    "reference_benchmark_csv": str(reference_source.metrics_csv),
                    "reference_benchmark_csv_sha256": (
                        reference_source.metrics_sha256
                    ),
                    "reference_benchmark_metadata_json": str(
                        reference_source.metadata_json
                    ),
                    "reference_benchmark_metadata_sha256": (
                        reference_source.metadata_sha256
                    ),
                    "split_plan": json.dumps(
                        serialize_streaming_split_plan(
                            split_plans[split_strategy][horizon_index]
                        ),
                        sort_keys=True,
                        separators=(",", ":"),
                    ),
            }
            for role in ("broad", "compact"):
                for metric in ("raw_average_precision", "matthews_corrcoef"):
                    delta = float(row[f"rate_minus_{role}_{metric}"])
                    interval_difference = float(
                        interval_evidence[
                            f"rate_minus_{role}_{metric}_interval_difference"
                        ]
                    )
                    if not np.isclose(
                        delta,
                        interval_difference,
                        rtol=1e-10,
                        atol=1e-12,
                    ):
                        raise HistoricalRateBenchmarkError(
                            f"Historical-rate interval estimate disagrees with the "
                            f"benchmark metric for {cohort.cohort}/{split_strategy}/"
                            f"{target_column}/{role}/{metric}."
                        )
            row.update(interval_evidence)
            rows.append(row)
    return pd.DataFrame(rows)


def evaluate_cohort(
    cohort: CohortSpec,
    *,
    reference_source: ReferenceBenchmarkSource,
    kappa: float,
    chunk_rows: int,
    confidence_level: float,
    multiplier_draws: int,
    random_seed: int,
) -> CohortEvaluation:
    """Evaluate all 18 split/horizon cells for one cohort."""

    path = resolve_project_path(cohort.parquet_path)
    if not path.is_file():
        raise FileNotFoundError(f"Historical-rate source does not exist: {path}.")
    read_columns = _validate_source_schema(
        path,
        paired=cohort.model_profile == MODEL_TYPE_PAIRED_BASELINE,
    )
    batch = input_batch_context(
        path,
        information_set=INFORMATION_SET_KNOWN_AT_T,
        model_type=cohort.model_profile,
    )
    if batch is None:
        raise HistoricalRateBenchmarkError(
            f"Historical-rate source is not bound to an official data manifest: {path}."
        )
    source_sha256, _source_size, source_edge_blake2b = (
        _stable_model_data_file_identity(path)
    )
    source_stat = path.stat()
    source_snapshot = (
        int(source_stat.st_dev),
        int(source_stat.st_ino),
        int(source_stat.st_size),
        int(source_stat.st_mtime_ns),
    )
    split_plans = _infer_split_plans(path)
    resources, resource_to_index = _resource_mapping(split_plans)
    train_masks, threshold_masks, test_masks = _resource_partition_masks(
        split_plans[SPLIT_STRATEGY_RESOURCE_EIC],
        resources=resources,
    )
    priors = _collect_fit_priors(
        path=path,
        read_columns=read_columns,
        split_plans=split_plans,
        resource_to_index=resource_to_index,
        train_resource_masks=train_masks,
        chunk_rows=chunk_rows,
    )
    buffers, population_digests = _collect_partition_scores(
        path=path,
        read_columns=read_columns,
        split_plans=split_plans,
        resources=resources,
        resource_to_index=resource_to_index,
        priors=priors,
        threshold_resource_masks=threshold_masks,
        test_resource_masks=test_masks,
        kappa=kappa,
        paired=cohort.model_profile == MODEL_TYPE_PAIRED_BASELINE,
        chunk_rows=chunk_rows,
    )
    metrics = _evaluate_buffers(
        cohort=cohort,
        buffers=buffers,
        population_digests=population_digests,
        priors=priors,
        split_plans=split_plans,
        reference_source=reference_source,
        kappa=kappa,
        input_batch_id=batch.batch_id,
        input_manifest_sha256=batch.manifest_sha256,
        source_sha256=source_sha256,
        source_edge_blake2b=source_edge_blake2b,
        confidence_level=confidence_level,
        multiplier_draws=multiplier_draws,
        random_seed=random_seed,
    )
    final_stat = path.stat()
    final_snapshot = (
        int(final_stat.st_dev),
        int(final_stat.st_ino),
        int(final_stat.st_size),
        int(final_stat.st_mtime_ns),
    )
    if final_snapshot != source_snapshot:
        raise HistoricalRateBenchmarkError(
            f"Historical-rate source changed during evaluation: {path}."
        )
    return CohortEvaluation(
        metrics=metrics,
        split_plans=split_plans,
        input_batch_id=batch.batch_id,
        input_manifest_sha256=batch.manifest_sha256,
    )


def _validate_metrics(metrics: pd.DataFrame) -> None:
    if len(metrics) != EXPECTED_CELL_COUNT:
        raise HistoricalRateBenchmarkError(
            f"Historical-rate output has {len(metrics)} instead of {EXPECTED_CELL_COUNT} rows."
        )
    expected = {
        (cohort, split, target)
        for cohort in ("full", "paired")
        for split in SPLIT_STRATEGY_CHOICES
        for target in START_TARGET_COLUMNS
    }
    actual = set(
        zip(
            metrics["cohort"].astype(str),
            metrics["split_strategy"].astype(str),
            metrics["target_column"].astype(str),
            strict=True,
        )
    )
    if actual != expected or len(actual) != len(metrics):
        raise HistoricalRateBenchmarkError(
            "Historical-rate output does not form the exact 36-cell matrix."
        )
    if not metrics["population_identity_validated"].eq(True).all():
        raise HistoricalRateBenchmarkError(
            "Every historical-rate cell must validate its retained test population."
        )
    kappas = pd.to_numeric(metrics["history_kappa"], errors="coerce").to_numpy(float)
    if not np.all(kappas == DEFAULT_HISTORY_KAPPA):
        raise HistoricalRateBenchmarkError(
            f"Every historical-rate cell must use fixed kappa={DEFAULT_HISTORY_KAPPA:g}."
        )
    for column in (
        "raw_average_precision",
        "matthews_corrcoef",
        "positive_share",
        "decision_threshold",
        "broad_lightgbm_raw_average_precision",
        "compact_lightgbm_raw_average_precision",
    ):
        values = pd.to_numeric(metrics[column], errors="coerce").to_numpy(float)
        if not np.isfinite(values).all():
            raise HistoricalRateBenchmarkError(
                f"Historical-rate output contains invalid {column} values."
            )
    for reference in ("broad", "compact"):
        for metric in ("raw_average_precision", "matthews_corrcoef"):
            prefix = f"rate_minus_{reference}_{metric}"
            delta = pd.to_numeric(metrics[prefix], errors="coerce")
            interval_difference = pd.to_numeric(
                metrics[f"{prefix}_interval_difference"], errors="coerce"
            )
            lower = pd.to_numeric(metrics[f"{prefix}_ci_lower"], errors="coerce")
            upper = pd.to_numeric(metrics[f"{prefix}_ci_upper"], errors="coerce")
            standard_error = pd.to_numeric(
                metrics[f"{prefix}_standard_error"], errors="coerce"
            )
            values = np.column_stack(
                (delta, interval_difference, lower, upper, standard_error)
            )
            if not np.isfinite(values).all():
                raise HistoricalRateBenchmarkError(
                    f"Historical-rate output contains invalid {prefix} sensitivity."
                )
            if not np.allclose(
                delta,
                interval_difference,
                rtol=1e-10,
                atol=1e-12,
            ):
                raise HistoricalRateBenchmarkError(
                    f"Historical-rate {prefix} deltas disagree with their intervals."
                )
            if bool((lower > delta).any()) or bool((upper < delta).any()):
                raise HistoricalRateBenchmarkError(
                    f"Historical-rate {prefix} bands do not contain their estimates."
                )
            if bool((standard_error < 0.0).any()):
                raise HistoricalRateBenchmarkError(
                    f"Historical-rate {prefix} has a negative standard error."
                )
    confidence = pd.to_numeric(
        metrics["sensitivity_confidence_level"], errors="coerce"
    )
    multiplier_draws = pd.to_numeric(
        metrics["sensitivity_multiplier_draws"], errors="coerce"
    )
    cluster_count = pd.to_numeric(
        metrics["sensitivity_cluster_count"], errors="coerce"
    )
    if (
        confidence.isna().any()
        or not confidence.between(0.0, 1.0, inclusive="neither").all()
        or multiplier_draws.isna().any()
        or bool((multiplier_draws < 999).any())
        or cluster_count.isna().any()
        or bool((cluster_count < 8).any())
    ):
        raise HistoricalRateBenchmarkError(
            "Historical-rate output contains invalid sensitivity configuration."
        )


def _canonical_metrics(metrics: pd.DataFrame) -> pd.DataFrame:
    cohort_order = {"full": 0, "paired": 1}
    split_order = {
        split: index for index, split in enumerate(SPLIT_STRATEGY_CHOICES)
    }
    target_order = {
        target: index for index, target in enumerate(START_TARGET_COLUMNS)
    }
    return (
        metrics.assign(
            __cohort=metrics["cohort"].map(cohort_order),
            __split=metrics["split_strategy"].map(split_order),
            __target=metrics["target_column"].map(target_order),
        )
        .sort_values(["__cohort", "__split", "__target"], kind="mergesort")
        .drop(columns=["__cohort", "__split", "__target"])
        .reset_index(drop=True)
    )


def _direction_counts(metrics: pd.DataFrame) -> dict[str, object]:
    result: dict[str, object] = {}
    for metric in ("raw_average_precision", "matthews_corrcoef"):
        by_reference: dict[str, object] = {}
        for reference in ("broad", "compact"):
            delta = pd.to_numeric(
                metrics[f"rate_minus_{reference}_{metric}"], errors="raise"
            )
            by_reference[reference] = {
                "rate_higher": int(np.count_nonzero(delta > 1e-12)),
                "rate_lower": int(np.count_nonzero(delta < -1e-12)),
                "tied": int(np.count_nonzero(np.abs(delta) <= 1e-12)),
            }
        result[metric] = by_reference
    return result


def write_outputs(
    metrics: pd.DataFrame,
    *,
    output_csv: Path,
    metadata_json: Path,
) -> tuple[Path, Path]:
    """Atomically write the 36-cell table and hash-bound metadata."""

    metrics = _canonical_metrics(metrics)
    _validate_metrics(metrics)
    output_csv = Path(output_csv)
    metadata_json = Path(metadata_json)
    if output_csv.resolve() == metadata_json.resolve():
        raise ValueError("CSV and metadata JSON paths must differ.")
    for path in (output_csv, metadata_json):
        resolved = path.resolve()
        if resolved == MODEL_OUTPUT_ROOT.resolve() or resolved.is_relative_to(
            MODEL_OUTPUT_ROOT.resolve()
        ):
            raise HistoricalRateBenchmarkError(
                "Historical-rate summary outputs must stay outside the immutable model root."
            )
        path.parent.mkdir(parents=True, exist_ok=True)
    temporary_csv = output_csv.with_name(f"{output_csv.name}.tmp")
    temporary_json = metadata_json.with_name(f"{metadata_json.name}.tmp")
    temporary_csv.unlink(missing_ok=True)
    temporary_json.unlink(missing_ok=True)
    try:
        metrics.to_csv(
            temporary_csv,
            index=False,
            lineterminator="\n",
            float_format="%.17g",
        )
        metadata = {
            "contract_version": HISTORICAL_RATE_BENCHMARK_CONTRACT_VERSION,
            "status": "final",
            "scope": {
                "information_set": INFORMATION_SET_KNOWN_AT_T,
                "information_set_invariant_score": True,
                "cohorts": ["full", "paired"],
                "split_strategies": list(SPLIT_STRATEGY_CHOICES),
                "target_columns": list(START_TARGET_COLUMNS),
                "cell_count": EXPECTED_CELL_COUNT,
            },
            "estimator": {
                "formula": "(N_u_t_k + kappa * pi_g_k) / (M_u_t_k + kappa)",
                "resource": "resource_eic",
                "group": HISTORY_GROUP_COLUMN,
                "group_backoff": "pooled base-fit onset rate",
                "kappa": float(metrics["history_kappa"].iloc[0]),
                "kappa_interpretation": "one prior-equivalent risk-year in hourly origins",
                "risk_set": "target non-null and unplanned_outage equals zero",
                "availability_rule": "origin timestamp plus target upper hour is strictly earlier than prediction timestamp",
                "resource_history": "expanding and updated across development/test time once labels become available",
                "probability_calibration": "none",
            },
            "decision_contract": {
                "selection_partition": "official threshold block",
                "objective": DEFAULT_THRESHOLD_SELECTION_OBJECTIVE_METRIC,
                "minimum_precision": DEFAULT_OPTUNA_MIN_PRECISION,
                "minimum_true_positives": DEFAULT_OPTUNA_MIN_TRUE_POSITIVES,
                "minimum_predicted_positives": DEFAULT_OPTUNA_MIN_PREDICTED_POSITIVES,
                "fallback": "unconstrained finite-MCC optimum when strict constraints are infeasible",
            },
            "population_contract": {
                "matched_reference_profiles": [
                    MODEL_TYPE_BASELINE,
                    MODEL_TYPE_CALENDAR_HISTORY,
                    MODEL_TYPE_PAIRED_BASELINE,
                    MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
                ],
                "identity_fields": [
                    "resource_eic",
                    "timestamp",
                    "resource_group_id",
                    "target",
                ],
                "canonical_order": ["resource_eic", "timestamp"],
                "all_cells_validated": True,
            },
            "reference_benchmark": {
                "contract_version": REFERENCE_CONTRACT_VERSION,
                "metrics_csv": str(metrics["reference_benchmark_csv"].iloc[0]),
                "metrics_csv_sha256": str(
                    metrics["reference_benchmark_csv_sha256"].iloc[0]
                ),
                "metadata_json": str(
                    metrics["reference_benchmark_metadata_json"].iloc[0]
                ),
                "metadata_json_sha256": str(
                    metrics["reference_benchmark_metadata_sha256"].iloc[0]
                ),
                "audit_scope": "strict manifest-bound broad/compact LightGBM benchmark",
            },
            "conditional_resource_cluster_sensitivity": {
                "comparisons": [
                    "historical_rate_minus_broad_lightgbm",
                    "historical_rate_minus_compact_lightgbm",
                ],
                "included_metrics": [
                    "raw_average_precision",
                    "matthews_corrcoef",
                ],
                "confidence_level": float(
                    metrics["sensitivity_confidence_level"].iloc[0]
                ),
                "cluster_unit": str(metrics["sensitivity_cluster_unit"].iloc[0]),
                "inference_method": str(
                    metrics["sensitivity_inference_method"].iloc[0]
                ),
                "inference_scope": str(
                    metrics["sensitivity_inference_scope"].iloc[0]
                ),
                "dependence_scope": str(
                    metrics["sensitivity_dependence_scope"].iloc[0]
                ),
                "multiplier_distribution": str(
                    metrics["sensitivity_multiplier_distribution"].iloc[0]
                ),
                "multiplier_draws": int(
                    metrics["sensitivity_multiplier_draws"].iloc[0]
                ),
                "test_cell_count": int(len(metrics)),
                "comparison_cell_count": int(2 * len(metrics)),
                "metric_interval_count": int(4 * len(metrics)),
                "few_cluster_test_cells": int(
                    metrics["sensitivity_few_clusters"].eq(True).sum()
                ),
            },
            "direction_counts": _direction_counts(metrics),
            "limitations": [
                "The conditional bands reweight observed resource clusters while holding the historical-rate scores, learned references, selected thresholds, and test rows fixed; they do not quantify repeated-fit or repeated-split uncertainty.",
                "The target-rate score is horizon-specific and is not a discrete-time hazard model; overlapping origins can refer to the same event.",
                "In the resource-disjoint split, each held-out EIC's earlier observed outcomes update its own expanding history, while technology priors use train resources only.",
                "Chronological and resource-disjoint cells use different populations and are not paired across splits.",
            ],
            "model_data_batch_ids": sorted(metrics["model_data_batch_id"].unique()),
            "model_data_manifest_sha256": sorted(
                metrics["model_data_manifest_sha256"].unique()
            ),
            "row_count": int(len(metrics)),
            "metrics_csv_sha256": sha256_file(temporary_csv),
        }
        temporary_json.write_text(
            json.dumps(metadata, indent=2, sort_keys=True, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        temporary_csv.replace(output_csv)
        temporary_json.replace(metadata_json)
    except Exception:
        temporary_csv.unlink(missing_ok=True)
        temporary_json.unlink(missing_ok=True)
        raise
    return output_csv, metadata_json


def generate_historical_rate_benchmark(
    *,
    full_parquet: Path,
    paired_parquet: Path,
    reference_csv: Path,
    reference_metadata_json: Path,
    output_csv: Path,
    metadata_json: Path,
    kappa: float = DEFAULT_HISTORY_KAPPA,
    chunk_rows: int = 25_000,
    confidence_level: float = DEFAULT_CONFIDENCE_LEVEL,
    multiplier_draws: int = DEFAULT_MULTIPLIER_DRAWS,
    random_seed: int = DEFAULT_RANDOM_SEED,
) -> tuple[Path, Path]:
    """Evaluate both cohorts and write the complete benchmark."""

    if chunk_rows <= 0:
        raise ValueError("chunk_rows must be positive.")
    _validate_inference_configuration(
        confidence_level=confidence_level,
        multiplier_draws=multiplier_draws,
    )
    if not np.isfinite(kappa) or float(kappa) != DEFAULT_HISTORY_KAPPA:
        raise ValueError(
            f"The final historical-rate benchmark fixes kappa at "
            f"{DEFAULT_HISTORY_KAPPA:g}; tuning or overriding it is not supported."
        )
    reference_source = load_reference_benchmark_source(
        reference_csv,
        reference_metadata_json,
    )
    evaluations = tuple(
        evaluate_cohort(
            cohort,
            reference_source=reference_source,
            kappa=float(kappa),
            chunk_rows=chunk_rows,
            confidence_level=confidence_level,
            multiplier_draws=multiplier_draws,
            random_seed=random_seed,
        )
        for cohort in _cohort_specs(
            full_parquet=Path(full_parquet),
            paired_parquet=Path(paired_parquet),
        )
    )
    batch_ids = {evaluation.input_batch_id for evaluation in evaluations}
    manifest_hashes = {
        evaluation.input_manifest_sha256 for evaluation in evaluations
    }
    if len(batch_ids) != 1 or len(manifest_hashes) != 1:
        raise HistoricalRateBenchmarkError(
            "Full and complete-SMARD sources do not share one immutable export batch."
        )
    metrics = pd.concat(
        [evaluation.metrics for evaluation in evaluations],
        ignore_index=True,
    )
    return write_outputs(
        metrics,
        output_csv=output_csv,
        metadata_json=metadata_json,
    )


def build_argument_parser() -> argparse.ArgumentParser:
    """Return the command-line parser for the historical-rate benchmark."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full-parquet", type=Path, default=DEFAULT_FULL_PARQUET)
    parser.add_argument("--paired-parquet", type=Path, default=DEFAULT_PAIRED_PARQUET)
    parser.add_argument("--reference-csv", type=Path, default=DEFAULT_REFERENCE_CSV)
    parser.add_argument(
        "--reference-metadata-json",
        type=Path,
        default=DEFAULT_REFERENCE_METADATA_JSON,
    )
    parser.add_argument("--output-csv", type=Path, default=DEFAULT_OUTPUT_CSV)
    parser.add_argument("--metadata-json", type=Path, default=DEFAULT_METADATA_JSON)
    parser.add_argument("--chunk-rows", type=int, default=25_000)
    parser.add_argument(
        "--confidence-level",
        type=float,
        default=DEFAULT_CONFIDENCE_LEVEL,
    )
    parser.add_argument(
        "--multiplier-draws",
        type=int,
        default=DEFAULT_MULTIPLIER_DRAWS,
    )
    parser.add_argument("--random-seed", type=int, default=DEFAULT_RANDOM_SEED)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the historical-rate benchmark CLI."""

    args = build_argument_parser().parse_args(argv)
    output_csv, metadata_json = generate_historical_rate_benchmark(
        full_parquet=args.full_parquet,
        paired_parquet=args.paired_parquet,
        reference_csv=args.reference_csv,
        reference_metadata_json=args.reference_metadata_json,
        output_csv=args.output_csv,
        metadata_json=args.metadata_json,
        chunk_rows=args.chunk_rows,
        confidence_level=args.confidence_level,
        multiplier_draws=args.multiplier_draws,
        random_seed=args.random_seed,
    )
    print(f"Historical-rate metrics: {output_csv}")
    print(f"Historical-rate metadata: {metadata_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
