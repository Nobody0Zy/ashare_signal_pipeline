"""6 档 horizon 的配置加载与标签解析（V4/V5）同源用例。

覆盖：实验侧 horizons=[5,15,30,45,60,90] 时 target.label 依次解析不被拒；
config V4 与 label_builder.ensure 使用同一份当前 params 解析标签。
"""

from __future__ import annotations

import copy

import pytest

from data_prep.labels.registry import find_definition, resolve_label
from pipeline.config import PipelineParams

H6 = [5, 15, 30, 45, 60, 90]


def _samples_dict(**kwargs) -> dict:
    base: dict = {
        "input": {"mode": "samples"},
        "target": {
            "source": "label_file",
            "label": "target_future_90d",
            "horizon_days": 90,
            "on_missing_samples": "error",
            "on_missing_label": "error",
        },
        "window": {"lookback_days": 20},
        "time_split": {"buffer_trading_days": 90, "enforce_buffer": True},
        "data_prep": {
            "universe": {"min_history_days": 20},
            "labels": {"params": {"future_return": {"horizons": H6}}},
        },
    }
    base.update(kwargs)
    return base


class TestSixHorizonsConfigLoad:
    def test_all_six_labels_resolve_at_config_load(self):
        for h in H6:
            params = PipelineParams.from_dict(
                _samples_dict(target={
                    "source": "label_file",
                    "label": f"target_future_{h}d",
                    "horizon_days": h,
                    "on_missing_samples": "error",
                    "on_missing_label": "error",
                })
            )
            assert params.target.horizon_days == h

    def test_without_config_params_default_still_rejects_90d(self):
        with pytest.raises(ValueError, match="horizons"):
            PipelineParams.from_dict(
                _samples_dict(data_prep={"universe": {"min_history_days": 20}})
            )

    def test_v5_requires_buffer_covering_90d(self):
        with pytest.raises(ValueError, match="buffer"):
            PipelineParams.from_dict(
                _samples_dict(
                    time_split={"buffer_trading_days": 60, "enforce_buffer": True},
                    target={
                        "source": "label_file",
                        "label": "target_future_90d",
                        "horizon_days": 90,
                        "on_missing_samples": "error",
                        "on_missing_label": "error",
                    },
                )
            )


class TestResolveLabelParams:
    def test_find_definition_exposes_params_key_without_horizon_check(self):
        assert find_definition("target_future_90d").params_key == "future_return"

    def test_resolve_label_uses_supplied_params(self):
        defn, name_params, horizon = resolve_label(
            "target_future_90d", params={"horizons": H6}
        )
        assert horizon == 90
        assert name_params == {"1": "90"}
        assert defn.name_pattern == r"^target_future_(\d+)d$"

    def test_resolve_label_default_behaviour_unchanged(self):
        defn, _, horizon = resolve_label("target_future_5d")
        assert horizon == 5
        assert defn.default_params["horizons"] == [5, 10, 20, 40]
        with pytest.raises(ValueError, match="horizons"):
            resolve_label("target_future_90d")


class TestLabelBuilderSameSource:
    def test_ensure_accepts_six_horizon_config(self, synthetic_config_dict):
        from data_prep.build_samples import build
        from data_prep.label_builder import ensure

        cfg = copy.deepcopy(synthetic_config_dict)
        cfg["data_prep"]["labels"]["params"]["future_return"]["horizons"] = H6

        samples_id = build(cfg, dry_run=False)
        written = ensure(cfg, samples_id, "target_future_90d")

        names = {p.name for p in written}
        assert names == {f"target_future_{h}d.parquet" for h in H6}


class TestStep1SameSource:
    """step1 的 resolve_label 也取当前 params：6 档不应在标签解析处失败。"""

    def _params(self, tmp_path, with_params: bool):
        from pipeline.config import PipelineParams

        cfg = {
            "input": {"mode": "samples"},
            "target": {
                "source": "label_file",
                "label": "target_future_90d",
                "horizon_days": 90,
                "samples_id": "test_samp_00000000_12345678",
            },
            "window": {"lookback_days": 20},
            "time_split": {"buffer_trading_days": 90, "enforce_buffer": True},
            "data": {
                "holding_file": str(tmp_path / "dummy_holding.parquet"),
                "datebar_file": str(tmp_path / "dummy_datebar.pkl"),
                "prepared_dir": str(tmp_path),
                "labels_dir": str(tmp_path / "labels"),
            },
            "data_prep": {"universe": {"min_history_days": 20}},
        }
        if with_params:
            cfg["data_prep"]["labels"] = {"params": {"future_return": {"horizons": H6}}}
        return PipelineParams.from_dict(cfg)

    def test_step1_resolution_passes_then_fails_on_missing_manifest(self, tmp_path):
        from unittest import mock

        from pipeline.config import build_paths
        from pipeline.step1_clean import _clean_samples

        params = self._params(tmp_path, with_params=True)
        paths = build_paths(tmp_path, "test_step1_h6.json", params)
        paths.processed_dir.mkdir(parents=True, exist_ok=True)
        with mock.patch("data_prep.ids.derive_datebar_fingerprint", return_value="fp"), \
             mock.patch(
                 "pipeline.step1_clean._derive_samples_id_for_config",
                 return_value="test_samp_00000000_12345678",
             ):
            with pytest.raises(FileNotFoundError):
                _clean_samples(paths, params, "smoke")

    def test_step1_without_config_params_still_rejects(self, tmp_path):
        with pytest.raises(ValueError, match="horizons"):
            self._params(tmp_path, with_params=False)
