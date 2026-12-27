"""Finds the direction of a voice with two microphones, from the tiny difference in arrival time."""
import numpy as np

RATE, GAP, SOUND = 48000, .036, 343.0          # samples per second, distance between the microphones (m), speed of sound (m/s)


def bearing(pair):
    """pair: (2, n) samples, left and right. Returns the angle to the left (rad, -pi/2 to pi/2).
    Two microphones cannot tell front from back: the voice may also be at pi minus this angle."""
    n = pair.shape[1]
    L, R = np.fft.rfft(pair, 2 * n)
    f = np.fft.rfftfreq(2 * n, 1 / RATE)
    X = np.where((f > 200) & (f < 7000), R * np.conj(L), 0)          # only where voices are
    X = X / np.sqrt(np.abs(X) + 1e-12)
    late = np.linspace(-1, 1, 181) * GAP / SOUND                    # how much later the right side may hear it
    score = np.real(np.exp(2j * np.pi * np.outer(late, f)) @ X)
    return float(np.arcsin(np.clip(late[score.argmax()] * SOUND / GAP, -1, 1)))
