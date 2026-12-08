"""端点价格参数化（future_return.price）的行为用例。

覆盖：默认分支等价（open/close）、open/open 显式选择生效、price 进入 public_params。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from data_prep.label_builder import _compute_label_params_hash, _get_public_params
from data_prep.labels.base import LabelContext, build_label_sym_arrays
from data_prep.labels.future_return import FutureReturnDefinition

from .test_labels_contract import _make_bars, _make_ctx, _make_samples


def _compute(h: int = 5, price: dict | None = None) -> pd.DataFrame:
    bars = _make_bars(n_days=100)
    ctx: LabelContext = _make_ctx(bars)
    samples = _make_samples(signal_days=list(range(20200120, 20200130)))
    defn = FutureReturnDefinition()
    params: dict = {"horizons": [h], "drop_blocked_entries": True}
    if price is not None:
        params["price"] = price
    return defn.compute(samples, ctx, params)[f"target_future_{h}d"]


class TestPriceDefaults:
    def test_default_params_are_open_close(self):
        assert FutureReturnDefinition().default_params["price"] == {"entry": "open", "exit": "close"}

    def test_default_branch_equals_explicit_open_close(self):
        implicit = _compute(h=5)
        explicit = _compute(h=5, price={"entry": "open", "exit": "close"})
        pd.testing.assert_series_equal(implicit["target"], explicit["target"])

    def test_empty_price_dict_falls_back_to_default(self):
        implicit = _compute(h=10)
        empty = _compute(h=10, price={})
        pd.testing.assert_series_equal(implicit["target"], empty["target"])


class TestPriceSelection:
    def test_open_open_differs_from_open_close(self):
        oc = _compute(h=5, price={"entry": "open", "exit": "close"})
        oo = _compute(h=5, price={"entry": "open", "exit": "open"})
        finite = np.isfinite(oc["target"]) & np.isfinite(oo["target"])
        assert finite.any(), "需要至少一个两端均有限的行用于比较"
        assert not np.allclose(oc["target"][finite], oo["target"][finite]), (
            "open/open 与 open/close 同 h 下数值应不同"
        )

    def test_open_open_matches_formula(self):
        """open/open 的 target 必须等于 出场 open / 入场 open - 1（同一批数组重算）。"""
        h = 5
        bars = _make_bars(n_days=100)
        ctx = _make_ctx(bars)
        samples = _make_samples(signal_days=list(range(20200120, 20200130)))
        defn = FutureReturnDefinition()
        frame = defn.compute(
            samples, ctx,
            {"horizons": [h], "drop_blocked_entries": True, "price": {"entry": "open", "exit": "open"}},
        )[f"target_future_{h}d"]

        # 独立重算：入场 = sqrt 之后的第一个非停牌日 open；出场 = 入场 + h 的 open
        arrays = ctx.get_arrays("sh600000")
        idxd = arrays["idxd"].astype("int64")
        open_np = arrays["open"].astype("float64")
        for row in frame.itertuples(index=False):
            e = int(np.searchsorted(idxd, np.int64(row.signal_date), side="right"))
            if e + h >= len(idxd):
                continue
            expected = open_np[e + h] / open_np[e] - 1
            assert np.float64(row.target) == np.float64(expected)

    def test_price_enters_public_params_and_hash(self):
        defn = FutureReturnDefinition()
        base = {"horizons": [5], "drop_blocked_entries": True}
        oc = _get_public_params({**base, "price": {"entry": "open", "exit": "close"}})
        oo = _get_public_params({**base, "price": {"entry": "open", "exit": "open"}})
        assert oc["price"]["exit"] == "close"
        assert oo["price"]["exit"] == "open"
        h_oc = _compute_label_params_hash("target_future_5d", defn, oc, "s", "d", "")
        h_oo = _compute_label_params_hash("target_future_5d", defn, oo, "s", "d", "")
        assert h_oc != h_oo

    def test_invalid_price_field_raises(self):
        import pytest

        with pytest.raises(ValueError, match="price"):
            _compute(h=5, price={"entry": "open", "exit": "high"})
