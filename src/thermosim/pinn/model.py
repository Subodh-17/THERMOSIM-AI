"""Dimensionless Physics-Informed Neural Network architecture for 1D/2D heat conduction."""

from __future__ import annotations

import torch
import torch.nn as nn


class HeatPINN(nn.Module):
    """Fully-connected MLP mapping dimensionless (tilde_x, [tilde_y], tilde_t) -> dimensionless theta."""

    def __init__(
        self,
        dimension: int,
        hidden_layers: tuple[int, ...] = (64, 64, 64, 64),
        activation: str = "tanh",
    ) -> None:
        super().__init__()
        if dimension not in (1, 2):
            raise ValueError(f"HeatPINN supports dimension 1 or 2, got {dimension}.")
        self.dimension = dimension
        self.d_in = dimension + 1
        self.hidden_layers = hidden_layers
        self.activation_name = activation

        act_cls: type[nn.Module]
        if activation == "tanh":
            act_cls = nn.Tanh
            gain = nn.init.calculate_gain("tanh")
        elif activation == "silu":
            act_cls = nn.SiLU
            gain = 1.0
        else:
            raise ValueError(f"Unsupported activation '{activation}'. Must be 'tanh' or 'silu'.")

        layers: list[nn.Module] = []
        in_dim = self.d_in
        for width in hidden_layers:
            lin = nn.Linear(in_dim, width)
            nn.init.xavier_normal_(lin.weight, gain=gain)
            nn.init.zeros_(lin.bias)
            layers.append(lin)
            layers.append(act_cls())
            in_dim = width
        out_lin = nn.Linear(in_dim, 1)
        nn.init.xavier_normal_(out_lin.weight, gain=1.0)
        nn.init.zeros_(out_lin.bias)
        layers.append(out_lin)
        self.net = nn.Sequential(*layers)

    def forward(self, z_tilde: torch.Tensor) -> torch.Tensor:
        """Forward pass on dimensionless coordinates (N, d_in) -> dimensionless theta (N, 1)."""
        return self.net(z_tilde)
