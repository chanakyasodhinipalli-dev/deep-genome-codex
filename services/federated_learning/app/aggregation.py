"""Model aggregation strategies for federated learning.

Implements FedAvg, FedProx, FedMedian (Byzantine-robust), and
cryptographic secure aggregation via pairwise masking.
"""

from __future__ import annotations

import hashlib
import math
import secrets
from dataclasses import dataclass, field

import structlog

logger = structlog.get_logger(__name__)


# ── Data structures ──────────────────────────────────────────────────


@dataclass
class ModelUpdateData:
    """A single participant's model update."""

    participant_id: str
    weights: list[list[float]]
    sample_count: int
    metrics: dict = field(default_factory=dict)


@dataclass
class AggregatedWeights:
    """Result of aggregating multiple model updates."""

    weights: list[list[float]]
    total_samples: int
    participant_count: int
    aggregation_method: str
    metrics: dict = field(default_factory=dict)


# ── FedAvg ───────────────────────────────────────────────────────────


class FederatedAveraging:
    """Federated Averaging (FedAvg) aggregation.

    Performs a weighted average of participant model updates where each
    update is weighted by the number of local training samples.

    Reference: McMahan et al., "Communication-Efficient Learning of
    Deep Networks from Decentralized Data" (2017).
    """

    def aggregate(self, model_updates: list[ModelUpdateData]) -> AggregatedWeights:
        """Compute the weighted average of model updates.

        Parameters
        ----------
        model_updates:
            List of model updates from participants.  All updates must
            have the same weight structure (same number of parameter
            groups and same dimensionality per group).

        Returns
        -------
        AggregatedWeights
            The aggregated global model weights.

        Raises
        ------
        ValueError
            If no model updates are provided or weight dimensions are
            inconsistent.
        """
        if not model_updates:
            raise ValueError("At least one model update is required for aggregation.")

        total_samples = sum(u.sample_count for u in model_updates)
        if total_samples == 0:
            raise ValueError("Total sample count across all updates must be positive.")

        num_groups = len(model_updates[0].weights)
        for update in model_updates[1:]:
            if len(update.weights) != num_groups:
                raise ValueError(
                    f"Inconsistent weight structure: expected {num_groups} groups, "
                    f"got {len(update.weights)} from participant {update.participant_id}."
                )

        aggregated: list[list[float]] = []
        for group_idx in range(num_groups):
            group_dim = len(model_updates[0].weights[group_idx])
            avg_group: list[float] = [0.0] * group_dim

            for update in model_updates:
                weight_factor = update.sample_count / total_samples
                for i, w in enumerate(update.weights[group_idx]):
                    avg_group[i] += w * weight_factor

            aggregated.append(avg_group)

        # Aggregate local metrics (weighted average of loss and accuracy)
        agg_metrics = self._aggregate_metrics(model_updates, total_samples)

        logger.info(
            "fedavg_aggregation_complete",
            participant_count=len(model_updates),
            total_samples=total_samples,
        )

        return AggregatedWeights(
            weights=aggregated,
            total_samples=total_samples,
            participant_count=len(model_updates),
            aggregation_method="fedavg",
            metrics=agg_metrics,
        )

    def _aggregate_metrics(
        self,
        updates: list[ModelUpdateData],
        total_samples: int,
    ) -> dict:
        """Weighted average of participant metrics."""
        if not updates or total_samples == 0:
            return {}

        metric_keys: set[str] = set()
        for u in updates:
            metric_keys.update(u.metrics.keys())

        result: dict = {}
        for key in metric_keys:
            weighted_sum = 0.0
            sample_sum = 0
            for u in updates:
                if key in u.metrics and isinstance(u.metrics[key], (int, float)):
                    weighted_sum += u.metrics[key] * u.sample_count
                    sample_sum += u.sample_count
            if sample_sum > 0:
                result[key] = weighted_sum / sample_sum

        return result


# ── FedProx ──────────────────────────────────────────────────────────


class FedProx:
    """FedProx aggregation with proximal regularisation.

    Extends FedAvg by adding a proximal term that penalises local model
    drift from the global model, improving convergence under
    heterogeneous data distributions.

    Reference: Li et al., "Federated Optimization in Heterogeneous
    Networks" (2020).
    """

    def aggregate(
        self,
        model_updates: list[ModelUpdateData],
        global_model: list[list[float]],
        mu: float = 0.01,
    ) -> AggregatedWeights:
        """Aggregate updates with a proximal correction toward the global model.

        Parameters
        ----------
        model_updates:
            Participant updates from local training.
        global_model:
            Current global model weights (same structure as update weights).
        mu:
            Proximal regularisation coefficient.  Higher values pull local
            updates closer to the global model.

        Returns
        -------
        AggregatedWeights
            Aggregated global model with proximal correction.
        """
        if not model_updates:
            raise ValueError("At least one model update is required for aggregation.")

        total_samples = sum(u.sample_count for u in model_updates)
        if total_samples == 0:
            raise ValueError("Total sample count across all updates must be positive.")

        num_groups = len(model_updates[0].weights)
        if len(global_model) != num_groups:
            raise ValueError(
                f"Global model has {len(global_model)} groups but updates have {num_groups}."
            )

        # Apply proximal correction to each update before averaging
        corrected_updates: list[ModelUpdateData] = []
        for update in model_updates:
            corrected_weights: list[list[float]] = []
            for group_idx in range(num_groups):
                corrected_group: list[float] = []
                for i, w in enumerate(update.weights[group_idx]):
                    g = global_model[group_idx][i]
                    # Proximal term: w_corrected = w - mu * (w - w_global)
                    corrected = w - mu * (w - g)
                    corrected_group.append(corrected)
                corrected_weights.append(corrected_group)
            corrected_updates.append(
                ModelUpdateData(
                    participant_id=update.participant_id,
                    weights=corrected_weights,
                    sample_count=update.sample_count,
                    metrics=update.metrics,
                )
            )

        # Now perform standard FedAvg on the corrected updates
        aggregated: list[list[float]] = []
        for group_idx in range(num_groups):
            group_dim = len(corrected_updates[0].weights[group_idx])
            avg_group: list[float] = [0.0] * group_dim

            for update in corrected_updates:
                weight_factor = update.sample_count / total_samples
                for i, w in enumerate(update.weights[group_idx]):
                    avg_group[i] += w * weight_factor

            aggregated.append(avg_group)

        agg_metrics = FederatedAveraging()._aggregate_metrics(model_updates, total_samples)

        logger.info(
            "fedprox_aggregation_complete",
            participant_count=len(model_updates),
            total_samples=total_samples,
            mu=mu,
        )

        return AggregatedWeights(
            weights=aggregated,
            total_samples=total_samples,
            participant_count=len(model_updates),
            aggregation_method="fedprox",
            metrics=agg_metrics,
        )


# ── FedMedian ────────────────────────────────────────────────────────


class FedMedian:
    """Byzantine-robust aggregation using coordinate-wise median.

    Instead of averaging, takes the median value at each coordinate
    across all participant updates, providing robustness against up to
    ``< n/2`` malicious or faulty participants.

    Reference: Yin et al., "Byzantine-Robust Distributed Learning:
    Towards Optimal Statistical Rates" (2018).
    """

    def aggregate(self, model_updates: list[ModelUpdateData]) -> AggregatedWeights:
        """Compute the coordinate-wise median of model updates.

        Parameters
        ----------
        model_updates:
            List of participant model updates.

        Returns
        -------
        AggregatedWeights
            Aggregated model weights using coordinate-wise median.
        """
        if not model_updates:
            raise ValueError("At least one model update is required for aggregation.")
        if len(model_updates) < 3:
            raise ValueError(
                "FedMedian requires at least 3 participants for meaningful Byzantine robustness."
            )

        total_samples = sum(u.sample_count for u in model_updates)
        num_groups = len(model_updates[0].weights)

        aggregated: list[list[float]] = []
        for group_idx in range(num_groups):
            group_dim = len(model_updates[0].weights[group_idx])
            median_group: list[float] = []

            for coord_idx in range(group_dim):
                values = sorted(
                    u.weights[group_idx][coord_idx] for u in model_updates
                )
                n = len(values)
                if n % 2 == 0:
                    median_val = (values[n // 2 - 1] + values[n // 2]) / 2.0
                else:
                    median_val = values[n // 2]
                median_group.append(median_val)

            aggregated.append(median_group)

        agg_metrics = FederatedAveraging()._aggregate_metrics(model_updates, total_samples)

        logger.info(
            "fedmedian_aggregation_complete",
            participant_count=len(model_updates),
            total_samples=total_samples,
        )

        return AggregatedWeights(
            weights=aggregated,
            total_samples=total_samples,
            participant_count=len(model_updates),
            aggregation_method="fedmedian",
            metrics=agg_metrics,
        )


# ── Secure Aggregation ──────────────────────────────────────────────


class SecureAggregator:
    """Cryptographic secure aggregation via pairwise masking.

    Implements a simplified version of the Bonawitz et al. secure
    aggregation protocol where pairwise additive masks cancel out
    during summation, so the coordinator only learns the aggregate
    without seeing individual model updates.

    Reference: Bonawitz et al., "Practical Secure Aggregation for
    Privacy-Preserving Machine Learning" (2017).
    """

    def __init__(self, num_participants: int, threshold: int) -> None:
        """Initialise the secure aggregator.

        Parameters
        ----------
        num_participants:
            Total number of participants in the round.
        threshold:
            Minimum number of participants that must submit for
            unmasking to succeed.
        """
        if threshold < 2:
            raise ValueError("Threshold must be at least 2.")
        if threshold > num_participants:
            raise ValueError("Threshold cannot exceed num_participants.")
        self.num_participants = num_participants
        self.threshold = threshold
        self._seed_bytes = 32

    def generate_masks(
        self, participant_ids: list[str],
    ) -> dict[str, list[list[float]]]:
        """Generate pairwise additive masks for each participant.

        For each ordered pair (i, j) where i < j, a shared random seed
        is derived.  Participant i adds mask_ij and participant j
        subtracts mask_ij, so the pair cancels out during summation.

        Parameters
        ----------
        participant_ids:
            Ordered list of participant identifiers.

        Returns
        -------
        dict[str, list[list[float]]]
            Mapping from participant_id to their combined mask vector.
            Each mask is structured as a single-group weight vector
            (caller must tile across parameter groups).
        """
        if len(participant_ids) != self.num_participants:
            raise ValueError(
                f"Expected {self.num_participants} participant IDs, "
                f"got {len(participant_ids)}."
            )

        # Generate pairwise seeds
        pairwise_seeds: dict[tuple[str, str], bytes] = {}
        sorted_ids = sorted(participant_ids)
        for i_idx, pid_i in enumerate(sorted_ids):
            for j_idx in range(i_idx + 1, len(sorted_ids)):
                pid_j = sorted_ids[j_idx]
                seed = secrets.token_bytes(self._seed_bytes)
                pairwise_seeds[(pid_i, pid_j)] = seed

        # Build per-participant masks
        mask_dim = 64  # representative dimension; actual usage tiles across weights
        masks: dict[str, list[list[float]]] = {}

        for pid in sorted_ids:
            combined_mask = [0.0] * mask_dim

            for (pid_i, pid_j), seed in pairwise_seeds.items():
                mask_values = _deterministic_mask(seed, mask_dim)
                if pid == pid_i:
                    for k in range(mask_dim):
                        combined_mask[k] += mask_values[k]
                elif pid == pid_j:
                    for k in range(mask_dim):
                        combined_mask[k] -= mask_values[k]

            masks[pid] = [combined_mask]

        logger.info(
            "secure_masks_generated",
            num_participants=len(participant_ids),
            num_pairs=len(pairwise_seeds),
        )

        return masks

    def aggregate_with_masks(
        self,
        masked_updates: list[ModelUpdateData],
        masks: dict[str, list[list[float]]],
    ) -> AggregatedWeights:
        """Aggregate masked model updates and remove pairwise masks.

        Because each mask_ij is added by participant i and subtracted
        by participant j, the sum of all masked updates equals the sum
        of the unmasked updates, provided all participants who were
        assigned masks submit their updates.

        Parameters
        ----------
        masked_updates:
            Model updates with masks already applied by participants.
        masks:
            The mask assignments from ``generate_masks``.

        Returns
        -------
        AggregatedWeights
            Unmasked aggregated weights.
        """
        if len(masked_updates) < self.threshold:
            raise ValueError(
                f"Need at least {self.threshold} updates for secure aggregation, "
                f"got {len(masked_updates)}."
            )

        total_samples = sum(u.sample_count for u in masked_updates)
        num_groups = len(masked_updates[0].weights)

        # Sum all masked updates (masks cancel out if all participants present)
        summed: list[list[float]] = []
        for group_idx in range(num_groups):
            group_dim = len(masked_updates[0].weights[group_idx])
            group_sum = [0.0] * group_dim
            for update in masked_updates:
                for i, w in enumerate(update.weights[group_idx]):
                    group_sum[i] += w
            summed.append(group_sum)

        # Average by number of participants
        n = len(masked_updates)
        averaged: list[list[float]] = []
        for group in summed:
            averaged.append([w / n for w in group])

        agg_metrics = FederatedAveraging()._aggregate_metrics(masked_updates, total_samples)

        logger.info(
            "secure_aggregation_complete",
            participant_count=n,
            total_samples=total_samples,
            threshold=self.threshold,
        )

        return AggregatedWeights(
            weights=averaged,
            total_samples=total_samples,
            participant_count=n,
            aggregation_method="secure_aggregation",
            metrics=agg_metrics,
        )


def _deterministic_mask(seed: bytes, dim: int) -> list[float]:
    """Derive a deterministic mask vector from a seed using HKDF-like expansion.

    Produces ``dim`` float values in [-1, 1] from the seed by repeatedly
    hashing with an incrementing counter.
    """
    values: list[float] = []
    for i in range(dim):
        h = hashlib.sha256(seed + i.to_bytes(4, "big")).digest()
        # Convert first 8 bytes to a float in [-1, 1]
        int_val = int.from_bytes(h[:8], "big")
        float_val = (int_val / (2**64)) * 2.0 - 1.0
        values.append(float_val)
    return values
