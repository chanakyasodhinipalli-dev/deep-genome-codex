"""Differential privacy utilities for federated learning.

Implements calibrated Gaussian noise injection, gradient clipping,
and Renyi Differential Privacy (RDP) accountant for privacy budget
tracking across training rounds.
"""

from __future__ import annotations

import math
import secrets
from dataclasses import dataclass, field

import structlog

logger = structlog.get_logger(__name__)


@dataclass
class PrivacySpent:
    """Record of privacy budget consumed."""

    epsilon: float
    delta: float


class DifferentialPrivacyEngine:
    """Manages differential privacy for federated learning rounds.

    Uses the Gaussian mechanism with automatic noise calibration from
    (epsilon, delta) parameters and an RDP-based privacy accountant for
    composition across multiple rounds.
    """

    def __init__(
        self,
        epsilon: float,
        delta: float,
        max_grad_norm: float = 1.0,
        noise_multiplier: float | None = None,
    ) -> None:
        if epsilon <= 0:
            raise ValueError("Epsilon must be positive.")
        if delta <= 0 or delta >= 1:
            raise ValueError("Delta must be in (0, 1).")
        if max_grad_norm <= 0:
            raise ValueError("max_grad_norm must be positive.")

        self.epsilon = epsilon
        self.delta = delta
        self.max_grad_norm = max_grad_norm

        if noise_multiplier is not None:
            self.noise_multiplier = noise_multiplier
        else:
            self.noise_multiplier = self.compute_noise_multiplier()

        logger.info(
            "dp_engine_initialized",
            epsilon=epsilon,
            delta=delta,
            max_grad_norm=max_grad_norm,
            noise_multiplier=self.noise_multiplier,
        )

    def compute_noise_multiplier(self) -> float:
        """Calculate the noise multiplier for the Gaussian mechanism.

        Uses the analytic Gaussian mechanism formula:
            sigma >= sqrt(2 * ln(1.25 / delta)) * sensitivity / epsilon

        where sensitivity = max_grad_norm (the L2 clip bound).
        """
        sensitivity = self.max_grad_norm
        numerator = math.sqrt(2.0 * math.log(1.25 / self.delta)) * sensitivity
        sigma = numerator / self.epsilon
        return sigma

    def add_noise_to_gradients(
        self, gradients: list[list[float]],
    ) -> list[list[float]]:
        """Apply calibrated Gaussian noise to each gradient vector.

        Each gradient vector is first clipped to ``max_grad_norm``, then
        independent Gaussian noise with standard deviation equal to
        ``noise_multiplier * max_grad_norm`` is added to every coordinate.

        Parameters
        ----------
        gradients:
            A list of gradient vectors (one per parameter group).

        Returns
        -------
        list[list[float]]
            Noised gradient vectors with the same shape as input.
        """
        clipped = self.clip_gradients(gradients, self.max_grad_norm)
        sigma = self.noise_multiplier * self.max_grad_norm
        noised: list[list[float]] = []

        for grad_vec in clipped:
            noised_vec: list[float] = []
            for g in grad_vec:
                # Gaussian noise via Box-Muller transform using secrets for
                # cryptographic randomness.
                noise = _gaussian_noise(sigma)
                noised_vec.append(g + noise)
            noised.append(noised_vec)

        logger.debug(
            "noise_applied",
            num_vectors=len(gradients),
            sigma=sigma,
        )
        return noised

    def clip_gradients(
        self,
        gradients: list[list[float]],
        max_norm: float,
    ) -> list[list[float]]:
        """Clip each gradient vector to have L2 norm at most ``max_norm``.

        Parameters
        ----------
        gradients:
            List of gradient vectors.
        max_norm:
            Maximum L2 norm for each vector.

        Returns
        -------
        list[list[float]]
            Clipped gradient vectors.
        """
        clipped: list[list[float]] = []
        for grad_vec in gradients:
            l2_norm = math.sqrt(sum(g * g for g in grad_vec))
            if l2_norm > max_norm and l2_norm > 0:
                scale = max_norm / l2_norm
                clipped.append([g * scale for g in grad_vec])
            else:
                clipped.append(list(grad_vec))
        return clipped

    def compute_privacy_spent(
        self,
        num_rounds: int,
        sample_rate: float,
    ) -> tuple[float, float]:
        """Compute total (epsilon, delta) spent after ``num_rounds`` using RDP.

        Uses Renyi Differential Privacy (RDP) composition with the
        analytical moments accountant.  The RDP guarantee for a single
        round of the Gaussian mechanism at order alpha is:

            rho(alpha) = alpha / (2 * sigma^2)

        We compose over ``num_rounds`` rounds via summation of RDP
        guarantees (each sub-sampled at rate ``sample_rate``), then
        convert back to (epsilon, delta)-DP.

        Parameters
        ----------
        num_rounds:
            Number of training rounds executed.
        sample_rate:
            Fraction of data sampled per round (in [0, 1]).

        Returns
        -------
        tuple[float, float]
            Consumed (epsilon, delta).
        """
        if num_rounds == 0:
            return 0.0, 0.0
        if sample_rate <= 0 or sample_rate > 1:
            raise ValueError("sample_rate must be in (0, 1].")

        sigma = self.noise_multiplier
        if sigma <= 0:
            return float("inf"), self.delta

        # RDP orders to evaluate (following Mironov 2017)
        alphas = [1 + x / 10.0 for x in range(1, 1000)] + list(
            range(12, 65)
        )

        best_epsilon = float("inf")

        for alpha in alphas:
            # RDP for sub-sampled Gaussian mechanism (simplified bound)
            # Single round RDP at order alpha:
            #   rho = alpha / (2 * sigma^2)
            # With sub-sampling amplification (Poisson):
            #   rho_subsampled <= (1 / (alpha - 1)) * ln(
            #       1 + sample_rate^2 * C(alpha, 2) * min(4, exp((alpha-1)/sigma^2 - 1)))
            #   Simplified: we use the tight bound for sub-sampled Gaussian
            # For production use, we use the simpler analytic bound:
            single_round_rdp = alpha / (2.0 * sigma * sigma)

            # Sub-sampling amplification (first-order bound)
            if sample_rate < 1.0:
                single_round_rdp = (
                    (1.0 / (alpha - 1.0))
                    * math.log(
                        1.0
                        + sample_rate * sample_rate
                        * math.comb(int(alpha), 2)
                        * min(4.0, math.exp(single_round_rdp * 2.0) - 1.0)
                    )
                    if alpha > 1
                    else single_round_rdp
                )

            # Composition over rounds (RDP composes additively)
            total_rdp = num_rounds * single_round_rdp

            # Convert RDP to (epsilon, delta)-DP
            eps = total_rdp - math.log(self.delta) / (alpha - 1.0) if alpha > 1 else float("inf")

            if eps < best_epsilon:
                best_epsilon = eps

        consumed_epsilon = max(0.0, best_epsilon)
        consumed_delta = self.delta  # Delta stays fixed across composition

        logger.info(
            "privacy_budget_computed",
            num_rounds=num_rounds,
            sample_rate=sample_rate,
            consumed_epsilon=consumed_epsilon,
            consumed_delta=consumed_delta,
        )

        return consumed_epsilon, consumed_delta

    def validate_privacy_budget(
        self,
        requested_rounds: int,
        sample_rate: float,
    ) -> bool:
        """Check whether the requested rounds stay within the privacy budget.

        Returns ``True`` if the projected epsilon after ``requested_rounds``
        does not exceed the configured ``self.epsilon``.
        """
        projected_epsilon, _ = self.compute_privacy_spent(
            requested_rounds, sample_rate,
        )
        within_budget = projected_epsilon <= self.epsilon
        logger.info(
            "privacy_budget_validated",
            requested_rounds=requested_rounds,
            projected_epsilon=projected_epsilon,
            budget_epsilon=self.epsilon,
            within_budget=within_budget,
        )
        return within_budget


def _gaussian_noise(sigma: float) -> float:
    """Generate a single Gaussian random variate using Box-Muller transform.

    Uses ``secrets`` for cryptographic-quality randomness rather than
    the stdlib ``random`` module which is not suitable for security.
    """
    # Generate two uniform random values in (0, 1)
    u1 = (secrets.randbelow(2**53) + 1) / (2**53)
    u2 = (secrets.randbelow(2**53) + 1) / (2**53)
    z = math.sqrt(-2.0 * math.log(u1)) * math.cos(2.0 * math.pi * u2)
    return z * sigma
