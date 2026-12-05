"""Tests for STOP-STAY-FEEL-FINISH-SEND Hook & Arc diagnosis and one-click hook selection."""
from __future__ import annotations

import json
import re
from pathlib import Path

from vagent.episode.narrative_hook import diagnose_hook_and_arc
from vagent.episode.scaffold import scaffold_episode, select_episode_hook

BITCOIN_SCRIPT = """# 比特币正在加速抗量子升级

面对近期市场对密码学安全的担忧，比特币开发者已经开始加快行动。

12月3日，九名比特币资深开发者联合发表声明，将后量子数字签名列为他们当前最高优先级的工作。

他们计划在2027年1月底前，提出一系列技术升级方案。

主要包括三个方面：

第一，引入后量子数字签名，让比特币不再单独依赖现有的椭圆曲线密码学。

第二，让比特币网络具备验证新签名的能力。

第三，设计新的交易输出类型，为用户迁移资产提供技术基础。

当然，开发者也明确表示，目前他们并不知道任何具体攻击，也没有掌握非公开信息。

而且，明年1月底的目标是完成提案草案，并不是完成主网升级。

接下来真正值得关注的，不仅是新的密码学方案能否实现，还有数以百万计的比特币如何安全迁移，以及社区能否就升级方案达成共识。

**一个系统的长期安全，不仅取决于它今天有多安全，还取决于当外部威胁发生变化时，它能否及时完成自我升级。**
"""

STRONG_HOOK_SCRIPT = """# 贷款100万，为什么最后要还162万？

贷款100万，为什么30年下来要还162万？很多人只盯着月供，却从来没算过总利息。

月供决定你今天喘不喘得过气，累计利息决定你这30年一共为钱付了多少成本。

当然，这并不是说贷款越短越好，而是要看现金流和安全边际。

**月供反映的是当下的还款压力，累计利息反映的是整个周期的资金成本。**
"""


def test_diagnose_flat_opening_flags_upgrade_and_generates_grounded_variants():
    diag = diagnose_hook_and_arc(BITCOIN_SCRIPT)
    assert diag["needs_hook_upgrade"] is True
    assert diag["dimensions"]["STOP"]["score"] < 14
    assert diag["dimensions"]["FINISH"]["score"] >= 15
    assert diag["dimensions"]["SEND"]["score"] >= 15
    assert len(diag["variants"]) == 3

    source_digits = set(re.findall(r"\d+(?:\.\d+)?", BITCOIN_SCRIPT))
    for v in diag["variants"]:
        # Zero-fabrication guarantee: variants must not invent numbers absent from the source.
        variant_digits = set(re.findall(r"\d+(?:\.\d+)?", v["hook_opening"]))
        assert variant_digits.issubset(source_digits), (v["hook_opening"], variant_digits - source_digits)
        assert v["full_script"].startswith("# 比特币正在加速抗量子升级")
        assert "一个系统的长期安全" in v["full_script"]


def test_diagnose_strong_hook_passes_without_forced_variants():
    diag = diagnose_hook_and_arc(STRONG_HOOK_SCRIPT)
    assert diag["needs_hook_upgrade"] is False
    assert diag["dimensions"]["STOP"]["score"] >= 16
    assert diag["variants"] == []

    forced = diagnose_hook_and_arc(STRONG_HOOK_SCRIPT, force_variants=True)
    assert len(forced["variants"]) == 3


def test_scaffold_writes_hook_options_and_one_click_switch_roundtrip(tmp_path: Path):
    ep = tmp_path / "ep_btc"
    res = scaffold_episode(BITCOIN_SCRIPT, ep)
    assert res["check_ok"] is True
    assert res["hook"] is not None
    assert res["hook"]["selected_choice"] == "original"
    assert res["hook"]["needs_hook_upgrade"] is True
    assert (ep / "hook_options.md").is_file()
    assert (ep / "robot2" / "review" / "hook_diagnosis.json").is_file()
    assert (ep / "robot2" / "review" / "script_zh_original.txt").is_file()

    # Original verbatim opening is preserved by default
    sb0 = json.loads((ep / "storyboard.json").read_text(encoding="utf-8"))
    assert sb0["shots"][0]["narration"].startswith("面对近期市场对密码学安全的担忧")

    # One-click switch to viral hook variant 1
    sw1 = select_episode_hook(ep, "1")
    assert sw1["check_ok"] is True
    assert sw1["hook"]["selected_choice"] == "1"
    sb1 = json.loads((ep / "storyboard.json").read_text(encoding="utf-8"))
    assert not sb1["shots"][0]["narration"].startswith("面对近期市场对密码学安全的担忧")
    assert "但他们明确表示" in sb1["shots"][0]["narration"]
    assert "当前生效版本**：`1`" in (ep / "hook_options.md").read_text(encoding="utf-8")

    # One-click restore back to verbatim original
    sw0 = select_episode_hook(ep, "original")
    assert sw0["check_ok"] is True
    assert sw0["hook"]["selected_choice"] == "original"
    sb_restored = json.loads((ep / "storyboard.json").read_text(encoding="utf-8"))
    assert sb_restored["shots"][0]["narration"].startswith("面对近期市场对密码学安全的担忧")


def test_scaffold_direct_hook_choice_keeps_original_backup(tmp_path: Path):
    ep = tmp_path / "ep_direct_hook2"
    res = scaffold_episode(BITCOIN_SCRIPT, ep, hook_choice="2")
    assert res["check_ok"] is True
    assert res["hook"]["selected_choice"] == "2"
    sb = json.loads((ep / "storyboard.json").read_text(encoding="utf-8"))
    assert "？" in sb["shots"][0]["narration"]
    assert "面对近期市场对密码学安全的担忧" in (ep / "robot2" / "review" / "script_zh_original.txt").read_text(encoding="utf-8")
