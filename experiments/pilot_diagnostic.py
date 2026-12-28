"""Post-training capacity check using only the inner training/validation split."""

import torch

from .pilot_train import SEED, SIZE, dataset, fit

if __name__ == "__main__":
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    x, y, _ = dataset(0, 280)
    cut = 240 * SIZE
    fit(x[:cut], y[:cut], SEED, 32, (x[cut:], y[cut:]))
