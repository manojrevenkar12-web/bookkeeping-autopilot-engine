"""Which account an invoice goes to, the way this firm and this client company do it.

A small PyTorch classifier learns the chart of accounts from many firms' past postings (supplier name and line
description as hashed character n-grams, amount band, client sector, VAT rate). Firms disagree on ambiguous
purchases (software as 651 or 6135, online orders as 6063 or 6064), so every confirmation or correction an accountant
makes is kept as memory for the dossier and the firm, and overrides the global model once it has been seen often
enough. Corrections take effect on the next invoice, without retraining."""

from __future__ import annotations

import math
import zlib
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np
import torch
from torch import nn

from bae.core.text import fold, supplier_key

BUCKETS = 2**18
SECTORS = ["services", "retail", "construction", "hospitality"]
RATES = [0.0, 2.1, 5.5, 10.0, 20.0]


def ngrams(text: str) -> list[int]:
    t = f" {fold(text)} "
    grams = [t[i:i + n] for n in (3, 4, 5) for i in range(len(t) - n + 1)] + fold(text).split()
    return [zlib.crc32(g.encode()) % BUCKETS for g in grams] or [0]


@dataclass
class Item:
    supplier: str
    description: str
    net: float
    sector: str
    rates: list[float]


def dense(items: Sequence[Item]) -> torch.Tensor:
    rows = []
    for it in items:
        band = min(9, max(0, int(math.log10(max(it.net, 1)) * 3)))
        rows.append([float(it.sector == s) for s in SECTORS] + [float(b == band) for b in range(10)] + [float(r in it.rates) for r in RATES]
                    + [float(it.net > 500)])
    return torch.tensor(rows, dtype=torch.float32)


class AccountNet(nn.Module):
    def __init__(self, n_classes: int, dim: int = 48) -> None:
        super().__init__()
        self.emb = nn.EmbeddingBag(BUCKETS, dim, mode="mean")
        self.head = nn.Sequential(nn.Linear(dim + 20, 96), nn.ReLU(), nn.Dropout(0.1), nn.Linear(96, n_classes))

    def forward(self, ids: torch.Tensor, offsets: torch.Tensor, x: torch.Tensor) -> torch.Tensor:
        out: torch.Tensor = self.head(torch.cat([self.emb(ids, offsets), x], dim=1))
        return out


def batch(items: Sequence[Item]) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    ids, offsets = [], [0]
    for it in items:
        g = ngrams(f"{it.supplier} | {it.description}")
        ids.extend(g)
        offsets.append(offsets[-1] + len(g))
    return torch.tensor(ids, dtype=torch.long), torch.tensor(offsets[:-1], dtype=torch.long), dense(items)


class AccountModel:
    def __init__(self, accounts: list[str], seed: int = 0) -> None:
        self.accounts = accounts
        self.index = {a: i for i, a in enumerate(accounts)}
        torch.manual_seed(seed)
        self.net = AccountNet(len(accounts))
        self.temperature = 1.0

    def fit(self, items: Sequence[Item], labels: Sequence[str], epochs: int = 4, lr: float = 0.02, bs: int = 256) -> AccountModel:
        y = torch.tensor([self.index[a] for a in labels])
        opt = torch.optim.Adam(self.net.parameters(), lr=lr)
        order = np.arange(len(items))
        rng = np.random.default_rng(0)
        self.net.train()
        for _ in range(epochs):
            rng.shuffle(order)
            for s in range(0, len(order), bs):
                idx = order[s:s + bs]
                ids, off, x = batch([items[i] for i in idx])
                loss = nn.functional.cross_entropy(self.net(ids, off, x), y[idx])
                opt.zero_grad()
                loss.backward()  # type: ignore[no-untyped-call]
                opt.step()
        self.net.eval()
        return self

    def calibrate(self, items: Sequence[Item], labels: Sequence[str]) -> AccountModel:
        """Temperature scaling on held-out postings."""
        with torch.no_grad():
            logits = self._logits(items)
        y = torch.tensor([self.index[a] for a in labels])
        best = min((float(nn.functional.cross_entropy(logits / t, y)), t) for t in np.linspace(0.5, 3.0, 26))
        self.temperature = float(best[1])
        return self

    def _logits(self, items: Sequence[Item]) -> torch.Tensor:
        out = []
        for s in range(0, len(items), 1024):
            ids, off, x = batch(items[s:s + 1024])
            out.append(self.net(ids, off, x))
        return torch.cat(out) if out else torch.zeros((0, len(self.accounts)))

    def proba(self, items: Sequence[Item]) -> np.ndarray:
        with torch.no_grad():
            return np.asarray(torch.softmax(self._logits(items) / self.temperature, dim=1).numpy(), dtype=float)


@dataclass
class Memory:
    """What accountants have confirmed, by dossier and by firm. A cell is (supplier, what the global model thinks was
    bought), so one marketplace supplier can be office supplies on one invoice and equipment on the next.

    The posterior is a chain of Dirichlet updates from the broadest evidence to the most specific: global model, the
    firm's habit for this kind of purchase, the firm's history with this supplier, then the dossier's."""

    strength: float
    cells: dict[tuple[str, ...], dict[str, float]] = field(default_factory=lambda: defaultdict(lambda: defaultdict(float)))

    @staticmethod
    def keys(firm: str, dossier: str, supplier: str, model_top: str) -> list[tuple[str, tuple[str, ...]]]:
        k = supplier_key(supplier)
        return [("firm_habit", ("fh", firm, model_top)), ("dossier_habit", ("dh", dossier, model_top)),
                ("firm_memory", ("fs", firm, k, model_top)), ("dossier_memory", ("ds", dossier, k, model_top))]

    def learn(self, firm: str, dossier: str, supplier: str, model_top: str, account: str) -> None:
        for _, key in self.keys(firm, dossier, supplier, model_top):
            self.cells[key][account] += 1

    def posterior(self, firm: str, dossier: str, supplier: str, prior: np.ndarray, accounts: list[str]) -> tuple[np.ndarray, str]:
        idx = {a: i for i, a in enumerate(accounts)}
        top = accounts[int(prior.argmax())]
        post, source = prior.copy(), "model"
        for name, key in self.keys(firm, dossier, supplier, top):
            counts = self.cells.get(key)
            if not counts:
                continue
            c = np.zeros(len(accounts))
            for a, n in counts.items():
                c[idx[a]] += n
            post = (self.strength * post + c) / (self.strength + c.sum())
            source = name
        return post, source


def save(model: AccountModel, path: str) -> None:
    torch.save({"state": model.net.state_dict(), "accounts": model.accounts, "temperature": model.temperature}, path)


def load(path: str) -> AccountModel:
    blob = torch.load(path, map_location="cpu", weights_only=False)
    m = AccountModel(list(blob["accounts"]))
    m.net.load_state_dict(blob["state"])
    m.net.eval()
    m.temperature = float(blob["temperature"])
    return m


def memory_rows(memory: Memory) -> list[dict[str, object]]:
    """Flat rows (cell key, account, count) for the warehouse; `memory_from_rows` reverses it."""
    return [{"cell": "|".join(k), "account": a, "n": n} for k, counts in memory.cells.items() for a, n in counts.items()]


def memory_from_rows(rows: Sequence[dict[str, object]], strength: float) -> Memory:
    m = Memory(strength)
    for r in rows:
        m.cells[tuple(str(r["cell"]).split("|"))][str(r["account"])] += float(r["n"])  # type: ignore[arg-type]
    return m
