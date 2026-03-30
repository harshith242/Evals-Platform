from dataclasses import dataclass, field


@dataclass
class ToolCall:
    id: str
    name: str
    args: dict = field(default_factory=dict)


@dataclass
class ModelMessage:
    role: str
    content: str


@dataclass
class ModelOutput:
    message: dict
    tool_calls: list[ToolCall] = field(default_factory=list)
    usage: dict = field(default_factory=dict)
    latency_ms: int = 0


@dataclass
class GradeResult:
    score: float
    passed: bool
    metadata: dict = field(default_factory=dict)
