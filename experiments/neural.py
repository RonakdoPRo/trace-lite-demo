"""Small CPU autoencoder. Only the fit block updates gradients and scaling."""

import numpy as np
import pytorch_lightning as pl
import torch
from sklearn.preprocessing import StandardScaler
from torch import nn
from torch.utils.data import DataLoader, TensorDataset


class Autoencoder(pl.LightningModule):
    def __init__(self, dim, z):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(dim, 16),
            nn.ReLU(),
            nn.Linear(16, z),
            nn.ReLU(),
            nn.Linear(z, 16),
            nn.ReLU(),
            nn.Linear(16, dim),
        )

    def forward(self, x):
        return self.net(x)

    def training_step(self, batch, batch_idx):
        x = batch[0]
        return nn.functional.mse_loss(self(x), x)

    def configure_optimizers(self):
        return torch.optim.Adam(self.parameters(), lr=0.003)


class Reconstruction:
    def __init__(self, z, seed):
        self.z, self.seed = z, seed

    def fit(self, x):
        pl.seed_everything(self.seed, workers=True, verbose=False)
        self.scaler = StandardScaler()
        fit = self.scaler.fit_transform(x)
        self.model = Autoencoder(x.shape[1], self.z)
        dataset = TensorDataset(torch.tensor(fit, dtype=torch.float32))
        loader = DataLoader(
            dataset,
            batch_size=64,
            shuffle=True,
            num_workers=0,
            generator=torch.Generator().manual_seed(self.seed),
        )
        trainer = pl.Trainer(
            accelerator="cpu",
            devices=1,
            max_epochs=25,
            logger=False,
            deterministic=True,
            enable_checkpointing=False,
            enable_progress_bar=False,
            enable_model_summary=False,
        )
        trainer.fit(self.model, loader)
        self.model.eval()
        return self

    def raw(self, x):
        x = torch.tensor(self.scaler.transform(x), dtype=torch.float32)
        with torch.no_grad():
            return (self.model(x) - x).square().mean(1).numpy()

    def save(self, path, reference):
        weights = {k: v.cpu().numpy() for k, v in self.model.state_dict().items()}
        np.savez_compressed(
            path,
            **weights,
            mean=self.scaler.mean_,
            scale=self.scaler.scale_,
            train_error=reference,
            bottleneck=self.z,
        )


def reload_error(path, x):
    with np.load(path, allow_pickle=False) as data:
        model = Autoencoder(x.shape[1], int(data["bottleneck"]))
        model.load_state_dict({k: torch.from_numpy(data[k]) for k in model.state_dict()})
        scaled = torch.tensor((x - data["mean"]) / data["scale"], dtype=torch.float32)
        with torch.no_grad():
            return (model.eval()(scaled) - scaled).square().mean(1).numpy()
