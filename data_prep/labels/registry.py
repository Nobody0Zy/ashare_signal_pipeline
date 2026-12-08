"""标签注册表与名称解析（§4.5 / §6.1）。"""

from __future__ import annotations

import re
from typing import Dict, Optional, Tuple, Type

from .base import LabelDefinition

_REGISTRY: Dict[str, LabelDefinition] = {}


def register_label(cls: Type[LabelDefinition]) -> Type[LabelDefinition]:
    """类装饰器：将标签定义注册到全局注册表（以 name_pattern 为键）。"""
    instance = cls()
    _REGISTRY[instance.name_pattern] = instance
    return cls


def _match_definition(name: str) -> Tuple[LabelDefinition, "re.Match[str]"]:
    """按 name_pattern 匹配唯一定义；未命中 / 多命中均抛 ValueError。"""
    matches = []
    for pattern, defn in _REGISTRY.items():
        m = re.fullmatch(pattern, name)
        if m:
            matches.append((defn, m))

    if not matches:
        available = sorted(_REGISTRY.keys())
        raise ValueError(
            f"标签名 {name!r} 未命中任何注册 pattern；"
            f"可用 pattern: {available}"
        )
    if len(matches) > 1:
        conflicts = [defn.name_pattern for defn, _ in matches]
        raise ValueError(
            f"标签名 {name!r} 命中多个注册 pattern（注册冲突）: {conflicts}"
        )
    return matches[0]


def find_definition(name: str) -> LabelDefinition:
    """按 name_pattern 定位标签定义，不做 horizon 解析。

    供调用方在 resolve_label 之前取 defn.params_key，从而按当前实验配置取该定义的 params。
    """
    defn, _match = _match_definition(name)
    return defn


def resolve_label(
    name: str, params: Optional[dict] = None
) -> Tuple[LabelDefinition, dict, Optional[int]]:
    """解析标签名 → (definition, name_params, horizon)。

    name_params: 从名称正则中提取的分组（无命名组时用 {"1": ..., "2": ...}）。
    horizon:     definition.horizon_of(name, effective_params) 的结果，
                 其中 effective_params = params（传入时）或 definition.default_params。
                 旧调用（不传 params）行为不变。

    异常：
      - 未命中任何 pattern → ValueError，列出全部可用 pattern
      - 命中多个 pattern  → ValueError（注册冲突）
      - horizon_of 本身抛错（如 h ∉ horizons）→ 异常直接传播
    """
    defn, match = _match_definition(name)
    if match.groupdict():
        name_params: dict = match.groupdict()
    else:
        name_params = {str(i): g for i, g in enumerate(match.groups(), 1)}

    effective = params if params is not None else defn.default_params
    horizon = defn.horizon_of(name, effective)
    return defn, name_params, horizon
