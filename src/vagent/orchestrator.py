"""Plan A: Hybrid Content-Driven Strategy Router, Tool Registry Dispatcher & Self-Healing Executor.

Combines:
1. **Hybrid Act-Level Routing**:
   - Online (``allow_llm=True`` / ``mode="llm"``): uses local CLI LLM structured output
     (``vagent.llm.client.structured``) to understand metaphors and implicit structure across acts.
   - Offline / Fallback: deterministic bilingual semantic signal scoring so offline pipelines never block.
   - Supports **multi-act mixed strategies** within one script (e.g. contextual opening -> growth curve ->
     team topology -> state transition closing).
2. **Declarative Tool Registry** (``vagent.tools.ToolRegistry``):
   - Resolves primary tool, verified ``manim_kit`` motifs, live health checks, and fallback chain.
3. **Bounded Surgical Self-Healing + Circuit Breaker** (``execute_with_recovery``):
   - Captures structured ``FailureContext`` (error kind + exact stderr tail + script path).
   - Runs bounded surgical code/layout repair (``<= max_repair_rounds``, default 2) before degrading.
   - Skips unavailable tools immediately; aborts immediately on fatal input/data-redline errors.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess
import time
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field

from .repair import FailureContext, RepairOutcome
from .tools.registry import ToolHealth, ToolRegistry, default_registry

TaskStrategy = Literal[
    "curve_and_data",
    "relationship_structure",
    "contextual_demonstration",
    "state_transition",
]

WorldTheme = Literal[
    "midnight_forest",
    "quantum_vault",
    "rainy_metropolis",
    "morning_metropolis",
    "warm_atelier",
    "editorial_studio",
    "macro_warroom",
    "zen_ink_pavilion",
    "bio_horizon",
    "cloud_observatory",
]

WORLD_THEMES: tuple[WorldTheme, ...] = (
    "midnight_forest",
    "quantum_vault",
    "rainy_metropolis",
    "morning_metropolis",
    "warm_atelier",
    "editorial_studio",
    "macro_warroom",
    "zen_ink_pavilion",
    "bio_horizon",
    "cloud_observatory",
)

_WORLD_THEME_META: dict[WorldTheme, dict[str, Any]] = {
    "midnight_forest": {
        "label_zh": "星夜松林（经典升级版）",
        "desc": "哲学、习惯、人生感悟、寓言故事",
        "keywords": (
            "哲学", "习惯", "人生", "感悟", "寓言", "小鸟", "猫头鹰", "森林", "自由", "自律",
            "朋友", "交往", "成熟", "犯错", "失败", "信念", "行动", "勇气", "孤独", "幸福",
            "排场", "虚荣", "生活", "精神", "灵魂", "热爱", "时间都会过去",
            "philosophy", "habit", "fable", "life", "freedom", "wisdom", "courage", "discipline",
        ),
    },
    "quantum_vault": {
        "label_zh": "深空量子晶格（科技/密码学）",
        "desc": "比特币、密码学、AI、前沿科技",
        "keywords": (
            "比特币", "bitcoin", "btc", "量子", "quantum", "后量子", "密码学", "cryptograph",
            "椭圆曲线", "数字签名", "签名", "signature", "区块链", "blockchain", "主网", "节点",
            "人工智能", "大模型", "llm", "agent", "harness", "算法", "芯片", "算力", "架构",
            "协议", "开源", "代码", "软件", "编程", "开发者", "技术升级", "网络安全", "cyber",
            "gpu", "webgl", "api", "ai", "developer", "protocol", "encryption", "upgrade",
        ),
    },
    "rainy_metropolis": {
        "label_zh": "雨夜都会天台（宏观/金融/商业）",
        "desc": "宏观经济、金融周期、商业博弈",
        "keywords": (
            "宏观", "经济", "金融", "周期", "国债", "美债", "利率", "通胀", "美联储", "央行",
            "股市", "资产", "投资", "定投", "房贷", "贷款", "消费贷", "月供", "利息", "市场",
            "商业", "博弈", "选举", "财政", "预算", "收益率", "资本", "估值", "财富", "复利",
            "货币", "汇率", "银行", "债务", "危机", "华尔街", "买单", "创业", "公司", "交易",
            "macro", "economy", "finance", "market", "yield", "debt", "treasury", "inflation",
            "interest rate", "investment", "capital", "business", "election", "mortgage",
        ),
    },
    "morning_metropolis": {
        "label_zh": "晴晨都会天台（现代都市/科技商业/实景天际线）",
        "desc": "清透晨光都市天台、实拍玻璃幕墙与深圳湾天际线、明快现代科技商业",
        "keywords": (
            "深圳湾", "春笋", "清晨都市", "阳光都市", "晴晨", "城市天际线", "现代都市",
            "早安", "晨光", "摩天大楼", "玻璃幕墙", "CBD", "城市更新", "智慧城市",
            "morning city", "morning metropolis", "shenzhen bay", "sunrise skyline", "smart city",
        ),
    },
    "warm_atelier": {
        "label_zh": "暖琥珀书房长廊（教育/心理/思维）",
        "desc": "教育、读书、心理、思维方法",
        "keywords": (
            "教育", "读书", "阅读", "学习", "学校", "老师", "课程", "思维", "认知", "心理",
            "情绪", "专注", "记忆", "写作", "表达", "方法论", "刻意练习", "复盘", "知识",
            "判断力", "决策", "偏见", "框架", "模型", "理解", "优秀作品", "书房", "思考",
            "education", "learning", "reading", "book", "mindset", "psychology", "thinking",
            "cognitive", "study", "decision", "framework", "mental model", "attention",
        ),
    },
    "editorial_studio": {
        "label_zh": "极简黑白红演播厅（深度评论/传记/复盘）",
        "desc": "商业深度评论、人物传记、行业复盘、热点事件拆解",
        "keywords": (
            "人物传记", "传记", "创始人", "行业复盘", "深度评论", "商业评论", "热点事件", "事件拆解",
            "品牌沉浮", "发家史", "兴衰史", "深度访谈", "案例拆解", "媒体观察", "财报拆解", "独角兽",
            "苹果", "乔布斯", "巴菲特", "马斯克", "黄仁勋", "贝索斯", "传奇人物", "商业史",
            "editorial", "biography", "founder", "case study", "postmortem", "keynote", "vox",
            "profile", "story behind", "breakdown", "industry review", "interview",
        ),
    },
    "macro_warroom": {
        "label_zh": "地缘宏观沙盘（地缘/美元/供应链）",
        "desc": "地缘政治、美元周期、利率与资产配置、供应链博弈",
        "keywords": (
            "地缘政治", "地缘", "美元周期", "美元霸权", "石油美元", "资产配置", "供应链", "产业链",
            "关税", "贸易战", "制裁", "脱钩", "去美元化", "大国博弈", "航运", "能源通道", "主权基金",
            "全球化", "逆全球化", "黄金储备", "大宗商品", "外储", "地缘冲突", "战略资源", "沙盘",
            "geopolitics", "geopolitical", "dollar cycle", "supply chain", "tariff", "sanctions",
            "asset allocation", "sovereign", "commodity", "warroom", "de-dollarization", "trade war",
        ),
    },
    "zen_ink_pavilion": {
        "label_zh": "东方水墨禅境（国学/历史/东方哲学）",
        "desc": "国学、历史人物、处世智慧、东方哲学、禅意随笔",
        "keywords": (
            "国学", "东方哲学", "禅意", "禅宗", "水墨", "留白", "处世智慧", "历史人物", "古人",
            "王阳明", "庄子", "老子", "孔子", "苏轼", "曾国藩", "论语", "道德经", "知行合一",
            "心学", "儒家", "道家", "修心", "静气", "顺势而为", "无为", "山水", "诗词", "典故",
            "zen", "tao", "taoism", "daoism", "confucius", "chinese philosophy", "ancient china",
            "ink", "pavilion", "serenity", "eastern wisdom", "calligraphy",
        ),
    },
    "cloud_observatory": {
        "label_zh": "云海天文台（星空/探索/远见）",
        "desc": "天文、宇宙探索、深空观测与长期愿景",
        "keywords": ("云海天文台", "天文台", "星盘", "星空", "银河", "星系", "望远镜", "行星", "宇宙",
                     "光年", "天文学", "星轨", "深空探索", "astronomy", "observatory", "galaxy",
                     "telescope", "planet", "stargazing", "solar system", "deep space"),
    },
    "bio_horizon": {
        "label_zh": "洁净科研实验室（生命科学/脑科学/具身智能）",
        "desc": "健康长寿、脑科学、医学前沿、具身智能/机器人工程",
        "keywords": (
            "健康", "长寿", "抗衰", "衰老", "脑科学", "神经科学", "大脑", "多巴胺", "睡眠", "医学",
            "临床", "基因", "细胞", "免疫", "代谢", "生物科技", "医药", "靶向", "脑机接口", "寿命",
            "具身智能", "人形机器人", "机器人工程", "仿生", "传感器", "实验室", "科研前沿", "生物学",
            "longevity", "neuroscience", "brain", "medicine", "medical", "biotech", "genome", "dna",
            "aging", "healthspan", "sleep", "dopamine", "clinical", "embodied ai", "humanoid", "robotics",
        ),
    },
}

_WORLD_THEME_ALIASES: dict[str, WorldTheme] = {
    "midnight_forest": "midnight_forest",
    "forest": "midnight_forest",
    "default": "midnight_forest",
    "quantum_vault": "quantum_vault",
    "quantum": "quantum_vault",
    "tech": "quantum_vault",
    "crypto": "quantum_vault",
    "rainy_metropolis": "rainy_metropolis",
    "metropolis": "rainy_metropolis",
    "city": "rainy_metropolis",
    "finance": "rainy_metropolis",
    "morning_metropolis": "morning_metropolis",
    "morning_city": "morning_metropolis",
    "dawn_city": "morning_metropolis",
    "dawn_metropolis": "morning_metropolis",
    "shenzhen_morning": "morning_metropolis",
    "clear_city": "morning_metropolis",
    "morning": "morning_metropolis",
    "清晨都市": "morning_metropolis",
    "warm_atelier": "warm_atelier",
    "atelier": "warm_atelier",
    "study": "warm_atelier",
    "warm": "warm_atelier",
    "editorial_studio": "editorial_studio",
    "editorial": "editorial_studio",
    "studio": "editorial_studio",
    "keynote": "editorial_studio",
    "vox": "editorial_studio",
    "macro_warroom": "macro_warroom",
    "warroom": "macro_warroom",
    "geopolitics": "macro_warroom",
    "geopolitical": "macro_warroom",
    "zen_ink_pavilion": "zen_ink_pavilion",
    "zen": "zen_ink_pavilion",
    "ink": "zen_ink_pavilion",
    "pavilion": "zen_ink_pavilion",
    "guoxue": "zen_ink_pavilion",
    "cloud_observatory": "cloud_observatory",
    "observatory": "cloud_observatory",
    "云海天文台": "cloud_observatory",
    "天文台": "cloud_observatory",
    "bio_horizon": "bio_horizon",
    "bio": "bio_horizon",
    "lab": "bio_horizon",
    "medical": "bio_horizon",
    "robotics": "bio_horizon",
}


def normalize_world_theme(raw: Any) -> WorldTheme | None:
    key = str(raw or "").strip().lower().replace("-", "_").replace(" ", "_")
    return _WORLD_THEME_ALIASES.get(key)


def select_world_theme(
    text: str,
    *,
    override: str | None = None,
) -> tuple[WorldTheme, str, str]:
    """Select one of the topic-adaptive 3D world themes and return ``(theme, label_zh, reason)``."""
    if override and str(override).strip().lower() not in {"", "auto", "none"}:
        norm = normalize_world_theme(override)
        if norm is not None:
            meta = _WORLD_THEME_META[norm]
            return norm, str(meta["label_zh"]), f"手工指定世界皮肤：{norm}（{meta['desc']}）"

    low = str(text or "").lower()
    scores: dict[WorldTheme, float] = {k: 0.0 for k in WORLD_THEMES}
    hits: dict[WorldTheme, list[str]] = {k: [] for k in WORLD_THEMES}

    for theme, meta in _WORLD_THEME_META.items():
        for kw in meta["keywords"]:
            kw_low = kw.lower()
            if kw_low.isascii() and len(kw_low) <= 3:
                count = len(re.findall(rf"\b{re.escape(kw_low)}\b", low))
            else:
                count = low.count(kw_low)
            if count > 0:
                # Cap per-keyword weight so one repeated word doesn't drown out multi-signal topicality
                scores[theme] += min(3.0, 1.0 + 0.5 * (count - 1)) * (1.25 if theme != "midnight_forest" else 1.0)
                if kw not in hits[theme]:
                    hits[theme].append(kw)

    # Prefer specialized theme when it clearly wins; fallback cleanly to midnight_forest
    best_theme: WorldTheme = "midnight_forest"
    best_score = scores["midnight_forest"]
    for cand in (
        "quantum_vault",
        "rainy_metropolis",
        "morning_metropolis",
        "warm_atelier",
        "editorial_studio",
        "macro_warroom",
        "zen_ink_pavilion",
        "bio_horizon",
        "cloud_observatory",
    ):
        if scores[cand] > best_score and scores[cand] >= 1.5:
            best_theme = cand
            best_score = scores[cand]

    meta = _WORLD_THEME_META[best_theme]
    matched = hits[best_theme][:5]
    if matched:
        reason = f"主题命中 {', '.join(matched)} -> {meta['desc']}"
    else:
        reason = f"通用人文/叙事题材 -> 默认采用 {meta['desc']}"
    return best_theme, str(meta["label_zh"]), reason

FailureKind = Literal[
    "transient_audio",
    "tool_render_error",
    "tool_unavailable",
    "layout_overflow",
    "fatal_input",
]

RecoveryAction = Literal[
    "retry_same_tool",
    "retry_with_seed",
    "surgical_repair",
    "degrade_to_fallback",
    "abort",
]

RoutingSource = Literal["llm_structured", "rule_heuristic", "rule_fallback"]


class FailureRule(BaseModel):
    error_kind: FailureKind
    max_retries: int = Field(ge=0, le=5)
    action: RecoveryAction
    fallback_tool: str | None = None
    note: str


class ToolSpec(BaseModel):
    name: str
    kind: Literal["manim_bespoke", "manim_auto", "cairo_stage", "remotion_stage", "hyperframes_stage", "broll", "tts"]
    motif: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)


class ActDecision(BaseModel):
    act_index: int
    excerpt: str
    strategy: TaskStrategy
    strategy_label_zh: str
    primary_tool: str
    motif: str | None = None
    matched_signals: list[str] = Field(default_factory=list)
    rationale: str = ""


class TaskDecision(BaseModel):
    strategy: TaskStrategy
    strategy_label_zh: str
    confidence: float = Field(ge=0.0, le=1.0)
    routing_source: RoutingSource = "rule_heuristic"
    matched_signals: list[str] = Field(default_factory=list)
    scores: dict[str, float] = Field(default_factory=dict)
    rationale: str
    primary_tool: ToolSpec
    fallback_tools: list[ToolSpec] = Field(default_factory=list)
    recommended_motifs: list[str] = Field(default_factory=list)
    robot_acting_style: str
    world_theme: WorldTheme = "midnight_forest"
    world_theme_label_zh: str = "星夜松林（经典升级版）"
    world_theme_reason: str = ""
    acts: list[ActDecision] = Field(default_factory=list)
    tool_health: dict[str, ToolHealth] = Field(default_factory=dict)
    failure_policy: list[FailureRule] = Field(default_factory=list)


class AttemptRecord(BaseModel):
    tool: str
    attempt: int
    status: Literal["succeeded", "failed", "skipped"]
    error_kind: FailureKind | None = None
    error_message: str | None = None
    stderr_tail: str | None = None
    recovery_action: RecoveryAction | None = None
    repair_summary: str | None = None
    elapsed_ms: int = 0


class ExecutionReport(BaseModel):
    strategy: TaskStrategy
    final_status: Literal["succeeded", "degraded", "aborted"]
    selected_tool: str | None = None
    degraded: bool = False
    repair_rounds_used: int = 0
    attempts: list[AttemptRecord] = Field(default_factory=list)
    artifact: Any = None
    summary: str = ""


class FatalTaskError(RuntimeError):
    """Non-recoverable input/contract error that must abort without silent fallback."""


class LayoutOverflowError(RuntimeError):
    """Visual layout overflow that triggers bounded repair or fallback."""


class ToolUnavailableError(RuntimeError):
    """Tool binary or dependency missing; skip retries and degrade immediately."""


class ToolRenderError(RuntimeError):
    """Render/compilation failure carrying structured stderr context for surgical repair."""

    def __init__(self, message: str, *, stderr_tail: str = "", script_path: Path | None = None):
        super().__init__(message)
        self.stderr_tail = stderr_tail
        self.script_path = script_path


# Strict Codex-compatible LLM schemas (no free-form dict fields)
class _LLMActChoice(BaseModel):
    act_index: int = Field(ge=1)
    strategy: TaskStrategy
    rationale: str = Field(min_length=4, max_length=240)


class _LLMRouteOutput(BaseModel):
    primary_strategy: TaskStrategy
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str = Field(min_length=8, max_length=400)
    acts: list[_LLMActChoice] = Field(min_length=1, max_length=12)


# ---------------------------------------------------------------------------
# Strategy signal definitions (offline heuristic + metadata catalog)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class _StrategyProfile:
    key: TaskStrategy
    label_zh: str
    primary_patterns: tuple[tuple[str, float, str], ...]
    secondary_patterns: tuple[tuple[str, float, str], ...]
    robot_acting_style: str
    rationale_template: str


_PROFILES: tuple[_StrategyProfile, ...] = (
    _StrategyProfile(
        key="curve_and_data",
        label_zh="曲线与数据动画",
        primary_patterns=(
            (r"复利|指数增长|雪球|拐点|曲线|幂律|compound(?:ing)?|exponential|curve", 3.2, "复利/曲线"),
            (r"概率|胜率|赔率|收益率|回报率|投入产出|roi|probability|odds|yield|return", 2.6, "概率/收益数据"),
            (r"定投|复利效应|资产增长|长期收益|折线|统计|均值|方差|distribution|metric", 2.4, "数据增长"),
            (r"\d+(?:\.\d+)?%|\d+\s*[倍xX]|百分之[零一二三四五六七八九十百千万]+", 2.0, "量化数值"),
        ),
        secondary_patterns=(
            (r"线性|斜率|基数|成本|代价|长期积累|增长|下跌|波动|比例|data|growth|chart", 1.1, "量化趋势"),
        ),
        robot_acting_style="稳健行走配合仰望/指向姿态，让数据曲线与拐点成为视觉焦点",
        rationale_template="文案包含量化增长、概率或复利规律（命中：{signals}），采用曲线与数据动画能直观展示非线性变化与数量对比。",
    ),
    _StrategyProfile(
        key="relationship_structure",
        label_zh="关系结构图",
        primary_patterns=(
            (r"团队协作|团队|协作|分工|配合|合伙人|伙伴|协同|teamwork|collaborat|partner", 3.2, "团队/协作"),
            (r"组织|角色|职责|上下游|架构关系|生态|网络|人脉|志同道合|交往|互补|topology|org|role", 2.6, "角色/组织关系"),
            (r"沟通机制|信任|共同目标|彼此|利益相关|关系网|alignment|stakeholder|synergy", 2.2, "协作纽带"),
        ),
        secondary_patterns=(
            (r"合作|一起|共同|连接|枢纽|节点|维度|边界|结构|relation|network|structure", 1.1, "结构关联"),
        ),
        robot_acting_style="平稳漫步搭配交流/伸手姿态（多角色互动时可启用 ACTORS），突出节点与连接结构",
        rationale_template="文案核心在人物/角色分工与系统协同关系（命中：{signals}），采用关系结构图能清晰呈现节点职责与耦合方式。",
    ),
    _StrategyProfile(
        key="contextual_demonstration",
        label_zh="情境演示",
        primary_patterns=(
            (r"认知错误|认知偏差|认知误区|误区|确认偏误|偏误|第一反应|盲区|误判|偏见|错觉|confirmation bias|cognitive bias|fallacy|misconception", 3.2, "认知偏差/误判"),
            (r"批评|语气|态度|情绪|失控|反驳|冲突|争吵|自我否定|主观感受|深信不疑|criticism|emotion|reaction", 2.6, "情绪与沟通情境"),
            (r"当别人|当我们|面对.*时候|问自己.*问题|反面证据|场景|情境|案例|scenario|when someone|in practice", 2.2, "具体决策情境"),
        ),
        secondary_patterns=(
            (r"忽略|过滤|误解|自以为|反思|承认错误|心理|行为|习惯|不只是.*而是|并不是.*而是|mindset|habit|judgment", 1.1, "心理与行为反馈"),
        ),
        robot_acting_style="丰富情绪姿态序列（reflect/heart/cross_arms/breathe/reach）配合情境滤镜与反问清单",
        rationale_template="文案聚焦认知误区、情绪反应或具体决策场景（命中：{signals}），采用情境演示配合角色姿态最容易建立共情与对比。",
    ),
    _StrategyProfile(
        key="state_transition",
        label_zh="状态变化动画",
        primary_patterns=(
            (r"技术迭代|迭代|演进|重构|升级|迁移|版本|流水线|状态机|iteration|refactor|migration|evolution|pipeline", 3.2, "技术迭代/演进"),
            (r"零拷贝|并发|架构升级|性能提升|编译|自动化|测试通过|pytest|memoryview|v1|v2|v3|benchmark", 2.7, "工程架构变更"),
            (r"从.*到.*|变成|转化为|切换为|阶段|步骤|闭环|状态变化|before.*after|state transition|stage", 2.2, "前后状态迁移"),
        ),
        secondary_patterns=(
            (r"系统|模块|接口|代码|模型|优化|修复|改进|更新|循环|system|module|upgrade|loop", 1.1, "系统演化"),
        ),
        robot_acting_style="节奏明快的步进与工作/指向姿态（work/point/look_up），同步呈现阶段跃迁",
        rationale_template="文案强调技术演进、流程升级或对象前后状态迁移（命中：{signals}），采用状态变化动画能把抽象升级过程可视化。",
    ),
)

_PROFILE_BY_KEY: dict[TaskStrategy, _StrategyProfile] = {p.key: p for p in _PROFILES}


def _split_paragraphs(text: str) -> list[str]:
    blocks = [b.strip() for b in re.split(r"\n\s*\n+", text.strip()) if b.strip()]
    if len(blocks) <= 1:
        lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
        if len(lines) > 1:
            blocks = lines
    return blocks or [text.strip()]


def _score_text(cleaned: str) -> tuple[TaskStrategy, float, list[str], dict[str, float]]:
    scores: dict[str, float] = {}
    hits: dict[str, list[str]] = {}
    for profile in _PROFILES:
        score = 0.0
        matched: list[str] = []
        for pattern, weight, tag in profile.primary_patterns:
            found = re.findall(pattern, cleaned, flags=re.IGNORECASE)
            if found:
                score += weight * (1.0 + 0.25 * min(len(found) - 1, 3))
                if tag not in matched:
                    matched.append(tag)
        for pattern, weight, tag in profile.secondary_patterns:
            found = re.findall(pattern, cleaned, flags=re.IGNORECASE)
            if found:
                score += weight * (1.0 + 0.15 * min(len(found) - 1, 3))
                if tag not in matched:
                    matched.append(tag)
        scores[profile.key] = round(score, 3)
        hits[profile.key] = matched

    best_key: TaskStrategy = max(scores, key=lambda k: scores[k])  # type: ignore[assignment]
    top_score = scores[best_key]
    if top_score <= 0.0:
        return "contextual_demonstration", 0.55, ["通用叙述（默认情境演示）"], scores
    total = sum(scores.values())
    runner_up = sorted(scores.values(), reverse=True)[1] if len(scores) > 1 else 0.0
    margin = (top_score - runner_up) / max(top_score, 1e-6)
    confidence = round(min(0.98, max(0.55, 0.55 + 0.25 * (top_score / max(total, 1e-6)) + 0.20 * margin)), 2)
    return best_key, confidence, hits[best_key], scores


def _default_failure_policy(primary_tool: str, fallback_tools: list[ToolSpec]) -> list[FailureRule]:
    first_fb = fallback_tools[0].name if fallback_tools else "cairo_native_stage"
    second_fb = fallback_tools[1].name if len(fallback_tools) > 1 else "cairo_native_stage"
    return [
        FailureRule(
            error_kind="transient_audio",
            max_retries=3,
            action="retry_with_seed",
            fallback_tool="kokoro_local_tts",
            note="CosyVoice 偶发吞字/超时时按 seed+1..+3 自动重试；仍失败时降级本地确定性 Kokoro",
        ),
        FailureRule(
            error_kind="layout_overflow",
            max_retries=2,
            action="surgical_repair",
            fallback_tool=first_fb,
            note="文字超宽或元素出安全区时触发有界定点修复（≤2 轮），仍溢出则熔断降级安全模板",
        ),
        FailureRule(
            error_kind="tool_render_error",
            max_retries=2,
            action="surgical_repair",
            fallback_tool=first_fb,
            note=f"{primary_tool} 编译或渲染报错时抓取 stderr 做定点修复（≤2 轮），熔断后降级 {first_fb} -> {second_fb}",
        ),
        FailureRule(
            error_kind="tool_unavailable",
            max_retries=0,
            action="degrade_to_fallback",
            fallback_tool=first_fb,
            note=f"缺少主工具运行环境时跳过重试，直接熔断降级到 {first_fb}",
        ),
        FailureRule(
            error_kind="fatal_input",
            max_retries=0,
            action="abort",
            fallback_tool=None,
            note="原稿为空、逐字校验失败或触发数据红线时立即中止并报错，绝不静默篡改内容",
        ),
    ]


def _llm_route(paragraphs: list[str], config: dict) -> _LLMRouteOutput:
    from .llm.client import structured

    system = (
        "You are Vagent's visual strategy router. Classify the overall script AND each numbered paragraph/act "
        "into one of exactly four strategies based on deep meaning and metaphors (not just surface keywords):\n"
        "- curve_and_data: compounding, exponential/linear growth, probability, odds, ROI, quantitative metrics\n"
        "- relationship_structure: teamwork, role division, org/system topology, alignment, interpersonal structure\n"
        "- contextual_demonstration: cognitive bias, emotional reactions, criticism, real-life decision traps\n"
        "- state_transition: technical iteration, refactoring, pipelines, v1->v2->v3 evolution, state changes\n"
        "Return strict JSON matching the schema with concise Chinese rationales."
    )
    numbered = "\n".join(f"[{i}] {p}" for i, p in enumerate(paragraphs, 1))
    user = f"请为以下 {len(paragraphs)} 段文稿选择整体主策略和逐段策略：\n\n{numbered}"

    def _validate(out: _LLMRouteOutput) -> list[str]:
        if len(out.acts) != len(paragraphs):
            return [f"acts 数量必须等于段落数 {len(paragraphs)}，当前是 {len(out.acts)}"]
        return []

    return structured(_LLMRouteOutput, system, user, config, validate=_validate)


def _pick_act_motif(strategy: TaskStrategy, text: str, available: list[str]) -> str | None:
    """Refine the recommended ``manim_kit`` motif for one act by visual-metaphor intent first, then strategy."""
    if not available:
        return None
    s = str(text or "")

    # Plan A + C: Hard-Matched Concrete Visual Primitives FIRST (strict 1-to-1 physical/domain isomorphism;
    # never slap arbitrary labels onto generic abstract shapes)
    metaphor_rules: tuple[tuple[str, str], ...] = (
        (r"推高.*收益率|收益率.*飙升|风险补偿|风险溢价|市场风险|冲击.*拉升|yield.*spike|pushing up yields|risk premium|bond yields", "build_shock_yield_curve"),
        (r"冰山|水面之下|表面.*深层|不会.*自动消失|选举会改变谁.*不会让问题|深层问题|iceberg|beneath the surface|won't.*disappear", "build_iceberg_reveal"),
        (r"去伪存真|筛选|过滤.*噪音|粒子.*筛|事实、数据和实践来检验|实践检验|sieve|filter out|separate.*signal", "build_particle_sieve"),
        (r"专注|分心|失焦|噪音|干扰|聚焦|信噪比|只看重点|focus|distract|signal.*noise|blur out", "build_spotlight_defocus"),
        (r"灾难化|过度焦虑|放大风险|创伤|疤痕|多年以后|长远来看|放大担忧|catastroph|scar|zoom out|blown out of proportion", "build_scale_distortion"),
        (r"绕弯|直达|一目了然|省去|直击本质|直接看到|绕远路|detour|straight to|shortcut|direct hit", "build_direct_vs_detour"),
        (r"四千周|有限时间|珍惜时间|剩余时间|时间流逝|寿命|倒计时|有限资源|配额|four thousand weeks|finite time|budget|weeks left", "build_dot_matrix_budget"),
        (r"选择决定|备选方案|人生是选择|分叉|不同路径|取舍|机会成本|不同的人生|alternatives|rule out|fork|paths|choices shape", "build_choice_bifurcation"),
        (r"视角|立场|角度|没有绝对事实|换个角度|逻辑严密.*不一定|perspective|angle|different view", "build_perspective_morph"),
        (r"平衡|权衡|天平|杠杆|边界|责任交给|提效.*责任|效率.*判断|balance|trade-?off|fulcrum|leverage|judgment", "build_balance_fulcrum"),
    )
    for pattern, motif in metaphor_rules:
        if motif in available and re.search(pattern, s, re.I):
            return motif

    correction_re = r"不只是.*而是|并不是.*而是|本质.*不是|误以为.*其实|错觉.*真相|表层误解|纠正|改写|misconception"
    reflow_re = r"做到这.*点|以下.*点|行动清单|清单|三条原则|三个关键|核心原则|key takeaways|action checklist"
    if strategy == "curve_and_data":
        if re.search(correction_re, s, re.I) and "build_cursor_correction" in available:
            return "build_cursor_correction"
        if re.search(r"雪球|滚雪球|越滚越大|snowball", s, re.I) and "build_rolling_snowball" in available:
            return "build_rolling_snowball"
        if re.search(r"单利.*复利|复利.*单利|\bvs\b|双曲线|两条曲线|对比.*增长", s, re.I) and "build_dual_curve_data" in available:
            return "build_dual_curve_data"
        if re.search(r"不是一次性|产生新.*收益|利生利|什么是", s, re.I) and not re.search(r"拐点|曲线", s) and "build_layer_sprout" in available:
            return "build_layer_sprout"
        if "build_growth_curve" in available:
            return "build_growth_curve"
    elif strategy == "contextual_demonstration":
        if re.search(correction_re, s, re.I) and "build_cursor_correction" in available:
            return "build_cursor_correction"
        if re.search(r"学会休息|慢下来|续航|恢复精力|热情.*持久|recharge|rest", s, re.I) and "build_recharge_breather" in available:
            return "build_recharge_breather"
        if re.search(reflow_re, s, re.I) and "build_spatial_reflow_checklist" in available:
            return "build_spatial_reflow_checklist"
    elif strategy == "state_transition":
        if re.search(r"缩短.*距离|替代不了.*质量|效率.*质量|加速.*打磨|shorten.*distance", s, re.I) and "build_distance_compress_meters" in available:
            return "build_distance_compress_meters"
        if re.search(r"再投资|正反馈|闭环|循环运转|飞轮|本金.*收益.*新本金", s, re.I) and not re.search(r"v1|v2|v3|重构|流水线", s, re.I) and "build_causal_loop" in available:
            return "build_causal_loop"
        if re.search(reflow_re, s, re.I) and "build_spatial_reflow_checklist" in available:
            return "build_spatial_reflow_checklist"
        if "build_state_transition" in available:
            return "build_state_transition"
    elif strategy == "relationship_structure":
        if re.search(r"知识.*连接|技能.*成长|经验.*连接|知识网络|能力跃迁|刻意练习", s, re.I) and "build_knowledge_network" in available:
            return "build_knowledge_network"
        if re.search(r"不仅适用于.*也适用于|双重|分支|延伸|拆解|同样适用于|branch|tree|hierarchy", s, re.I) and "build_branching_tree" in available:
            return "build_branching_tree"
        if re.search(reflow_re, s, re.I) and "build_spatial_reflow_checklist" in available:
            return "build_spatial_reflow_checklist"
        if re.search(r"基石|foundation|tomorrow'?s growth|总结", s, re.I) and "build_foundation_plinth" in available:
            return "build_foundation_plinth"
        if "build_relationship_graph" in available:
            return "build_relationship_graph"
    return available[0]


def _tool_spec_from_descriptor(desc, lang: str, strategy: TaskStrategy, acting: str) -> ToolSpec:
    params: dict[str, Any] = {"lang": lang, "strategy": strategy}
    if desc.kind == "manim_bespoke":
        params.update({
            "canvas": "1000x600",
            "position": {"x": 40, "y": 385},
            "fps": 30,
            "motifs": list(desc.motifs),
        })
    elif desc.kind == "cairo_stage":
        params["robot_acting"] = acting
    return ToolSpec(
        name=desc.name,
        kind=desc.kind,
        motif=desc.motifs[0] if desc.motifs else None,
        params=params,
    )


def route_script(
    text: str,
    lang: str = "zh",
    *,
    mode: Literal["auto", "rule", "llm"] = "rule",
    allow_llm: bool = False,
    config: dict | None = None,
    registry: ToolRegistry | None = None,
    world_theme_override: str | None = None,
) -> TaskDecision:
    """Analyze script text (with optional hybrid LLM act-level routing) and return a full TaskDecision."""
    cleaned = str(text or "").strip()
    if not cleaned:
        raise FatalTaskError("输入文案为空，无法决定视觉策略与工具链")

    reg = registry or default_registry()
    paragraphs = _split_paragraphs(cleaned)
    rule_strategy, rule_conf, rule_signals, rule_scores = _score_text(cleaned)

    use_llm = (mode == "llm") or (mode == "auto" and allow_llm)
    routing_source: RoutingSource = "rule_heuristic"
    best_key: TaskStrategy = rule_strategy
    confidence: float = rule_conf
    matched_signals: list[str] = rule_signals
    rationale: str | None = None
    act_decisions: list[ActDecision] = []

    if use_llm and config is not None:
        from .llm.client import LLMError

        try:
            llm_out = _llm_route(paragraphs, config)
            best_key = llm_out.primary_strategy
            confidence = round(float(llm_out.confidence), 2)
            rationale = llm_out.rationale
            matched_signals = ["LLM 语义意图解析"] + [s for s in rule_signals if not s.startswith("通用叙述")]
            routing_source = "llm_structured"
            for item, para in zip(llm_out.acts, paragraphs):
                ap = _PROFILE_BY_KEY[item.strategy]
                adesc = reg.primary_for_strategy(item.strategy)
                act_decisions.append(ActDecision(
                    act_index=item.act_index,
                    excerpt=para[:48],
                    strategy=item.strategy,
                    strategy_label_zh=ap.label_zh,
                    primary_tool=adesc.name,
                    motif=_pick_act_motif(item.strategy, para, list(adesc.motifs)),
                    matched_signals=["LLM 逐段路由"],
                    rationale=item.rationale,
                ))
        except LLMError:
            routing_source = "rule_fallback"

    if not act_decisions:
        for idx, para in enumerate(paragraphs, 1):
            a_key, _, a_signals, a_scores = _score_text(para)
            if max(a_scores.values(), default=0.0) <= 0.0:
                a_key = best_key
                a_signals = ["沿用整篇主策略"]
            ap = _PROFILE_BY_KEY[a_key]
            adesc = reg.primary_for_strategy(a_key)
            act_decisions.append(ActDecision(
                act_index=idx,
                excerpt=para[:48],
                strategy=a_key,
                strategy_label_zh=ap.label_zh,
                primary_tool=adesc.name,
                motif=_pick_act_motif(a_key, para, list(adesc.motifs)),
                matched_signals=a_signals,
                rationale=ap.rationale_template.format(signals="、".join(a_signals)),
            ))

    profile = _PROFILE_BY_KEY[best_key]
    chain = reg.resolve_chain(best_key)
    primary_desc = chain[0]
    fallback_descs = chain[1:]
    primary_tool = _tool_spec_from_descriptor(primary_desc, lang, best_key, profile.robot_acting_style)
    fallback_tools = [_tool_spec_from_descriptor(d, lang, best_key, profile.robot_acting_style) for d in fallback_descs]
    final_rationale = rationale or profile.rationale_template.format(signals="、".join(matched_signals))
    w_theme, w_label, w_reason = select_world_theme(cleaned, override=world_theme_override)

    return TaskDecision(
        strategy=best_key,
        strategy_label_zh=profile.label_zh,
        confidence=confidence,
        routing_source=routing_source,
        matched_signals=matched_signals,
        scores=rule_scores,
        rationale=final_rationale,
        primary_tool=primary_tool,
        fallback_tools=fallback_tools,
        recommended_motifs=list(primary_desc.motifs),
        robot_acting_style=profile.robot_acting_style,
        world_theme=w_theme,
        world_theme_label_zh=w_label,
        world_theme_reason=w_reason,
        acts=act_decisions,
        tool_health=reg.health_snapshot(),
        failure_policy=_default_failure_policy(primary_tool.name, fallback_tools),
    )


def plan_episode(
    folder: Path,
    lang: str = "zh",
    *,
    mode: Literal["auto", "rule", "llm"] = "rule",
    allow_llm: bool = False,
    config: dict | None = None,
    registry: ToolRegistry | None = None,
    world_theme_override: str | None = None,
) -> dict[str, Any]:
    """Generate and persist an episode-level + act/shot routing plan for a Vagent episode folder."""
    folder = Path(folder)
    board_path = folder / "storyboard.json"
    script_path = folder / ("script_en.txt" if lang == "en" and (folder / "script_en.txt").is_file() else "script_zh.txt")

    shots_decisions: list[dict[str, Any]] = []
    if board_path.is_file():
        board = json.loads(board_path.read_text(encoding="utf-8"))
        # Group shots by act when present so act-level routing aligns with narrative acts
        act_groups: list[str] = []
        cur_act: str | None = None
        cur_lines: list[str] = []
        for s in board.get("shots", []):
            act_name = str(s.get("act") or "")
            nar = str(s.get("narration_en" if lang == "en" else "narration") or s.get("narration") or "").strip()
            if act_name and act_name != cur_act and cur_lines:
                act_groups.append(" ".join(cur_lines))
                cur_lines = []
            cur_act = act_name or cur_act
            if nar:
                cur_lines.append(nar)
        if cur_lines:
            act_groups.append(" ".join(cur_lines))
        full_text = "\n\n".join(act_groups)
        episode_decision = route_script(
            full_text,
            lang=lang,
            mode=mode,
            allow_llm=allow_llm,
            config=config,
            registry=registry,
            world_theme_override=world_theme_override,
        )
        for idx, shot in enumerate(board.get("shots", []), 1):
            sid = int(shot.get("id", idx))
            nar = str(shot.get("narration_en" if lang == "en" else "narration") or shot.get("narration") or "")
            vis = str(shot.get("visual") or "")
            combined = f"{nar}\n{vis}".strip()
            shot_dec = route_script(combined or full_text, lang=lang, mode="rule", registry=registry)
            shots_decisions.append({
                "shot_id": sid,
                "strategy": shot_dec.strategy,
                "strategy_label_zh": shot_dec.strategy_label_zh,
                "confidence": shot_dec.confidence,
                "primary_tool": shot_dec.primary_tool.name,
                "motif": shot_dec.primary_tool.motif,
                "matched_signals": shot_dec.matched_signals,
            })
    elif script_path.is_file():
        episode_decision = route_script(
            script_path.read_text(encoding="utf-8"),
            lang=lang,
            mode=mode,
            allow_llm=allow_llm,
            config=config,
            registry=registry,
            world_theme_override=world_theme_override,
        )
    else:
        raise FatalTaskError(f"目录 {folder} 中既没有 storyboard.json 也没有 {script_path.name}")

    payload = {
        "schema_version": "vagent-orchestrator-v2",
        "lang": lang,
        "episode": episode_decision.model_dump(),
        "shots": shots_decisions,
    }
    out_path = folder / "robot2" / "review" / f"orchestration_plan_{lang}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def classify_error(exc: Exception) -> FailureKind:
    if isinstance(exc, FatalTaskError):
        return "fatal_input"
    if isinstance(exc, LayoutOverflowError):
        return "layout_overflow"
    if isinstance(exc, ToolUnavailableError) or isinstance(exc, FileNotFoundError):
        return "tool_unavailable"
    if isinstance(exc, TimeoutError):
        return "transient_audio"
    return "tool_render_error"


def _extract_stderr(exc: Exception) -> str:
    if isinstance(exc, ToolRenderError):
        return exc.stderr_tail
    if isinstance(exc, subprocess.CalledProcessError):
        return str(exc.stderr or exc.output or "")[-1800:]
    return ""


def execute_with_recovery(
    decision: TaskDecision,
    handlers: dict[str, Callable[[ToolSpec, int], Any]],
    *,
    repair_fn: Callable[[FailureContext], RepairOutcome] | None = None,
    script_path: Path | None = None,
    max_repair_rounds: int = 2,
    max_primary_retries: int | None = None,
) -> ExecutionReport:
    """Execute primary_tool -> bounded surgical repair / retry -> fallback_tools with circuit breaker.

    - ``FatalTaskError`` aborts immediately (never silently degrades).
    - ``ToolUnavailableError`` skips retries/repairs and degrades immediately.
    - When ``repair_fn`` is supplied and primary fails with a repairable error (``tool_render_error``
      or ``layout_overflow``), invokes ``repair_fn(FailureContext)`` up to ``max_repair_rounds`` times.
      If repair applies a patch, re-runs primary; if repair cannot help or circuit breaker trips,
      degrades cleanly to the next tool in ``fallback_tools``.
    """
    chain: list[ToolSpec] = [decision.primary_tool, *decision.fallback_tools]
    rules_by_kind = {r.error_kind: r for r in decision.failure_policy}
    attempts: list[AttemptRecord] = []
    repair_rounds_used = 0

    for tool_idx, tool in enumerate(chain):
        fn = handlers.get(tool.name)
        if fn is None:
            attempts.append(AttemptRecord(
                tool=tool.name,
                attempt=0,
                status="skipped",
                error_kind="tool_unavailable",
                error_message=f"handler not registered for tool {tool.name!r}",
                recovery_action="degrade_to_fallback",
            ))
            continue

        is_primary = tool_idx == 0
        # Blind retries without surgical repair are capped at 1; surgical repair uses max_repair_rounds (default 2).
        retries_allowed = (
            max_repair_rounds if repair_fn is not None
            else (1 if max_primary_retries is None else max_primary_retries)
        ) if is_primary else 0

        attempt = 0
        while True:
            attempt += 1
            t0 = time.monotonic()
            try:
                artifact = fn(tool, attempt)
                elapsed_ms = int((time.monotonic() - t0) * 1000)
                attempts.append(AttemptRecord(
                    tool=tool.name,
                    attempt=attempt,
                    status="succeeded",
                    elapsed_ms=elapsed_ms,
                ))
                degraded = not is_primary
                status: Literal["succeeded", "degraded"] = "degraded" if degraded else "succeeded"
                if not degraded and repair_rounds_used > 0:
                    summary = f"主工具 {tool.name} 经 {repair_rounds_used} 轮定点自修复后执行成功"
                elif not degraded:
                    summary = f"主工具 {tool.name} 执行成功（第 {attempt} 次）"
                else:
                    summary = f"主工具 {decision.primary_tool.name} 失败后已熔断降级至 {tool.name} 并执行成功"
                return ExecutionReport(
                    strategy=decision.strategy,
                    final_status=status,
                    selected_tool=tool.name,
                    degraded=degraded,
                    repair_rounds_used=repair_rounds_used,
                    attempts=attempts,
                    artifact=artifact,
                    summary=summary,
                )
            except Exception as exc:  # noqa: BLE001 - intentional recovery boundary
                elapsed_ms = int((time.monotonic() - t0) * 1000)
                err_kind = classify_error(exc)
                stderr_tail = _extract_stderr(exc)
                err_script = getattr(exc, "script_path", None) or script_path
                rule = rules_by_kind.get(err_kind)

                if err_kind == "fatal_input" or (rule and rule.action == "abort"):
                    attempts.append(AttemptRecord(
                        tool=tool.name,
                        attempt=attempt,
                        status="failed",
                        error_kind=err_kind,
                        error_message=f"{type(exc).__name__}: {exc}",
                        stderr_tail=stderr_tail or None,
                        recovery_action="abort",
                        elapsed_ms=elapsed_ms,
                    ))
                    return ExecutionReport(
                        strategy=decision.strategy,
                        final_status="aborted",
                        selected_tool=None,
                        degraded=False,
                        repair_rounds_used=repair_rounds_used,
                        attempts=attempts,
                        artifact=None,
                        summary=f"触发致命错误（{err_kind}），已中止执行：{exc}",
                    )

                if err_kind == "tool_unavailable":
                    attempts.append(AttemptRecord(
                        tool=tool.name,
                        attempt=attempt,
                        status="failed",
                        error_kind=err_kind,
                        error_message=f"{type(exc).__name__}: {exc}",
                        recovery_action="degrade_to_fallback",
                        elapsed_ms=elapsed_ms,
                    ))
                    break

                # Bounded surgical repair path for primary tool code/layout failures
                if (is_primary and repair_fn is not None
                        and err_kind in {"tool_render_error", "layout_overflow"}
                        and repair_rounds_used < max_repair_rounds):
                    ctx = FailureContext(
                        tool_name=tool.name,
                        error_kind=err_kind,
                        error_message=f"{type(exc).__name__}: {exc}",
                        stderr_tail=stderr_tail,
                        script_path=err_script,
                        attempt=attempt,
                    )
                    outcome = repair_fn(ctx)
                    if outcome.applied:
                        repair_rounds_used += 1
                        attempts.append(AttemptRecord(
                            tool=tool.name,
                            attempt=attempt,
                            status="failed",
                            error_kind=err_kind,
                            error_message=f"{type(exc).__name__}: {exc}",
                            stderr_tail=stderr_tail or None,
                            recovery_action="surgical_repair",
                            repair_summary=f"[{outcome.method}] {outcome.summary}",
                            elapsed_ms=elapsed_ms,
                        ))
                        continue
                    attempts.append(AttemptRecord(
                        tool=tool.name,
                        attempt=attempt,
                        status="failed",
                        error_kind=err_kind,
                        error_message=f"{type(exc).__name__}: {exc}",
                        stderr_tail=stderr_tail or None,
                        recovery_action="degrade_to_fallback",
                        repair_summary=f"repair skipped/unmatched: {outcome.summary}",
                        elapsed_ms=elapsed_ms,
                    ))
                    break

                can_retry = repair_fn is None and attempt <= retries_allowed
                action: RecoveryAction = "retry_same_tool" if can_retry else "degrade_to_fallback"
                attempts.append(AttemptRecord(
                    tool=tool.name,
                    attempt=attempt,
                    status="failed",
                    error_kind=err_kind,
                    error_message=f"{type(exc).__name__}: {exc}",
                    stderr_tail=stderr_tail or None,
                    recovery_action=action,
                    elapsed_ms=elapsed_ms,
                ))
                if not can_retry:
                    break

    return ExecutionReport(
        strategy=decision.strategy,
        final_status="aborted",
        selected_tool=None,
        degraded=True,
        repair_rounds_used=repair_rounds_used,
        attempts=attempts,
        artifact=None,
        summary="主工具与所有降级工具均执行失败，已中止任务",
    )
