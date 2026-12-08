"""Small causal temporal convolutional network for GASI."""

from __future__ import annotations

import torch
from torch import nn
from torch.nn import functional as F


class CausalConv1d(nn.Conv1d):
    def forward(self, inputs: torch.Tensor) -> torch.Tensor:
        left = (self.kernel_size[0] - 1) * self.dilation[0]
        return super().forward(F.pad(inputs, (left, 0)))


class TemporalBlock(nn.Module):
    def __init__(self, channels: int, kernel_size: int, dilation: int, dropout: float):
        super().__init__()
        self.conv1 = CausalConv1d(
            channels, channels, kernel_size, dilation=dilation
        )
        self.conv2 = CausalConv1d(
            channels, channels, kernel_size, dilation=dilation
        )
        self.norm1 = nn.GroupNorm(1, channels)
        self.norm2 = nn.GroupNorm(1, channels)
        self.dropout = nn.Dropout(dropout)

    def forward(self, inputs: torch.Tensor) -> torch.Tensor:
        residual = inputs
        output = self.dropout(F.gelu(self.norm1(self.conv1(inputs))))
        output = self.dropout(F.gelu(self.norm2(self.conv2(output))))
        return F.gelu(output + residual)


class GasiTemporalNet(nn.Module):
    """Causal TCN returning one stress logit for the final valid token."""

    def __init__(
        self,
        n_features: int,
        channels: int = 32,
        kernel_size: int = 3,
        dilations: tuple[int, ...] = (1, 2, 4, 8, 16),
        dropout: float = 0.15,
    ):
        super().__init__()
        self.n_features = int(n_features)
        self.channels = int(channels)
        self.kernel_size = int(kernel_size)
        self.dilations = tuple(int(value) for value in dilations)
        self.dropout_rate = float(dropout)
        self.input_projection = nn.Conv1d(self.n_features, self.channels, 1)
        self.blocks = nn.ModuleList(
            TemporalBlock(self.channels, self.kernel_size, dilation, self.dropout_rate)
            for dilation in self.dilations
        )
        self.head = nn.Sequential(
            nn.Linear(self.channels, self.channels),
            nn.GELU(),
            nn.Dropout(self.dropout_rate),
            nn.Linear(self.channels, 1),
        )

    def forward(self, inputs: torch.Tensor, mask: torch.Tensor | None = None) -> torch.Tensor:
        if inputs.ndim != 3 or inputs.shape[-1] != self.n_features:
            raise ValueError(
                f"Expected [batch, time, {self.n_features}], got {tuple(inputs.shape)}"
            )
        output = inputs.transpose(1, 2)
        output = self.input_projection(output)
        if mask is not None:
            output = output * mask.unsqueeze(1)
        for block in self.blocks:
            output = block(output)
            if mask is not None:
                output = output * mask.unsqueeze(1)
        # Sequences are left padded, therefore the final position is always the
        # newest valid causal token.
        return self.head(output[:, :, -1]).squeeze(-1)

    def config_dict(self) -> dict:
        return {
            "n_features": self.n_features,
            "channels": self.channels,
            "kernel_size": self.kernel_size,
            "dilations": self.dilations,
            "dropout": self.dropout_rate,
        }
