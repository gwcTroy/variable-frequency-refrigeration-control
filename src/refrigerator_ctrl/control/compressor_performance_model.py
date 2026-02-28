"""
Compressor Performance Model

This module implements the heat load estimation model and
compressor frequency mapping used in the refrigeration control system.

The model maps:
    - Door opening ratio (proxy of heat load)
    - Ambient temperature
    - Compressor performance curve

to determine:
    - Required cooling capacity (Q)
    - Corresponding compressor operating frequency (Hz)
"""

import numpy as np


def accumulated_heat_load(door_ratio: float, ambient_temp: float) -> float:
    """
    Estimate heat load based on door opening ratio and ambient temperature.

    Parameters
    ----------
    door_ratio : float
        Normalized door opening ratio (0 ~ 1).
    ambient_temp : float
        Ambient temperature in Celsius.

    Returns
    -------
    float
        Estimated heat load (W).
    """

    door_ratio = 0.0001 if door_ratio == 0 else door_ratio

    if ambient_temp <= 23:
        return heat_curve_23C(door_ratio)
    elif 23 < ambient_temp <= 26:
        return linear_interpolation(
            heat_curve_23C(door_ratio),
            heat_curve_26C(door_ratio),
            23, 26, ambient_temp
        )
    elif 26 < ambient_temp < 29:
        return linear_interpolation(
            heat_curve_26C(door_ratio),
            heat_curve_29C(door_ratio),
            26, 29, ambient_temp
        )
    else:
        return heat_curve_29C(door_ratio)


def linear_interpolation(h1: float, h2: float,
                         t1: float, t2: float,
                         t: float) -> float:
    """
    Linear interpolation between two heat load curves.
    """
    return h1 + (t - t1) * (h2 - h1) / (t2 - t1)


# ----------------------------------------------------------------------
# Compressor performance curve (Frequency ↔ Cooling Capacity)
# ----------------------------------------------------------------------

def frequency_to_capacity(freq: float) -> float:
    """
    Convert compressor frequency (Hz) to cooling capacity (Q in Watts).

    Polynomial fitted from compressor performance data.
    """
    return -0.0865 * freq * freq + 17.983 * freq + 2.9202


def capacity_to_frequency(q: float) -> int:
    """
    Convert required cooling capacity (Q in Watts)
    to compressor frequency (Hz).

    Uses brute-force search over valid frequency range.
    """

    minimum_error = float("inf")
    selected_freq = 30

    for freq in np.arange(30, 76, 1):
        estimated_q = -0.0865 * freq * freq + 17.983 * freq + 2.9602

        error = abs(q - estimated_q)
        if error <= minimum_error:
            minimum_error = error
            selected_freq = freq

    # Multiply by 2 (system-specific scaling factor)
    return selected_freq * 2


# ----------------------------------------------------------------------
# Heat Load Curves at Different Ambient Temperatures
# ----------------------------------------------------------------------

def heat_curve_23C(x: float) -> float:
    """
    Heat load curve at 23°C ambient temperature.
    """
    q = 89.692 * np.log(x) + 494.61 + 270
    return max(q, 270)


def heat_curve_26C(x: float) -> float:
    """
    Heat load curve at 26°C ambient temperature.
    """
    q = 103.33 * np.log(x) + 621.78 + 716
    return min(max(q, 716), 961)


def heat_curve_29C(x: float) -> float:
    """
    Heat load curve at 29°C ambient temperature.
    """
    q = 83.034 * np.log(x) + 548.22 + 424
    return max(q, 424)


if __name__ == "__main__":
    print("Test: Frequency 150 Hz → Capacity =", frequency_to_capacity(150))
