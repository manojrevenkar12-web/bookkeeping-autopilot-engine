import numpy as np

from bae.core.accounts import AccountModel, Item, Memory, load, memory_from_rows, memory_rows, save
from bae.core.gate import Gate, certify, lower_bound

GATE = {"target_precision": 0.99, "delta": 0.05, "grid": [0.5, 0.8, 0.9, 0.95, 0.99], "min_labels_dossier": 600, "min_labels_firm": 400}


def test_account_model_learns_descriptions_and_round_trips(tmp_path) -> None:  # type: ignore[no-untyped-def]
    items = [Item("Cloud Pro", "Licence SaaS", 30, "services", [20.0]), Item("Brasserie Sud", "Déjeuner client", 40, "services", [10.0]),
             Item("Assur Nord", "Prime multirisque", 900, "services", [0.0])] * 120
    labels = ["651", "6257", "616"] * 120
    m = AccountModel(["616", "6257", "651"], seed=1).fit(items, labels, epochs=6)
    p = m.proba([Item("Soft Atlantique", "Abonnement logiciel mensuel licence SaaS", 25, "retail", [20.0])])[0]
    assert m.accounts[int(p.argmax())] == "651"
    save(m, str(tmp_path / "m.pt"))
    assert np.allclose(load(str(tmp_path / "m.pt")).proba(items[:3]), m.proba(items[:3]))


def test_memory_overrides_the_model_for_this_dossier_only() -> None:
    accs = ["6063", "6064"]
    prior = np.array([0.8, 0.2])
    mem = Memory(2.0)
    for _ in range(4):
        mem.learn("f1", "d1", "Marketplace Sud SAS", "6063", "6064")
    post, src = mem.posterior("f1", "d1", "MARKETPLACE SUD", prior, accs)
    assert accs[int(post.argmax())] == "6064" and src == "dossier_memory" and post.max() > 0.8
    other, _ = mem.posterior("f1", "d2", "Another Shop", prior, accs)       # same firm, other dossier, new supplier: firm habit only
    assert other[1] > prior[1]
    fresh, src = mem.posterior("f9", "d9", "Marketplace Sud", prior, accs)
    assert np.allclose(fresh, prior) and src == "model"
    again = memory_from_rows(memory_rows(mem), 2.0)
    assert np.allclose(again.posterior("f1", "d1", "Marketplace Sud", prior, accs)[0], post)


def test_lower_bound_and_fixed_sequence_certification() -> None:
    assert lower_bound(0, 10, 0.05) == 0.0
    assert lower_bound(1000, 1000, 0.05) < 1.0
    rng = np.random.default_rng(0)
    s = rng.random(20000)
    correct = rng.random(20000) < np.where(s > 0.8, 0.999, 0.9)
    t = certify(s, correct, GATE)
    assert t is not None and t >= 0.8
    assert certify(s[:50], correct[:50], GATE) is None                # too few labels for 99%
    assert certify(s, rng.random(20000) < 0.95, GATE) is None         # never good enough


def test_certified_precision_holds_over_reruns() -> None:
    rng = np.random.default_rng(1)
    misses = 0
    for _ in range(200):
        s = rng.random(4000)
        p_right = 0.9 + 0.099 * s
        correct = rng.random(4000) < p_right
        t = certify(s, correct, GATE)
        if t is not None:
            true_prec = float(np.mean(0.9 + 0.099 * np.linspace(t, 1, 1000)))
            misses += true_prec < GATE["target_precision"]
    assert misses / 200 <= 0.05


def test_gate_scopes() -> None:
    rows = [("f1", f"d{i % 3}", 0.99, True) for i in range(900)]
    g = Gate.fit(rows, GATE)
    assert g.firm["f1"] is not None
    d = g.decide("f1", "d0", 0.995)
    assert d.automate and d.scope == "firm"
    assert g.decide("f2", "dx", 0.999).scope == "none"
