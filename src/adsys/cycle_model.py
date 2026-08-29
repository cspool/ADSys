from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .rtl_bridge import RTLInstruction


@dataclass
class UnitState:
    instruction: RTLInstruction | None = None
    remaining: int = 0

    @property
    def busy(self) -> bool:
        return self.instruction is not None


@dataclass
class CycleTrace:
    cycle: int
    accepted: bool
    issue_mask: int
    done_mask: int
    queue_count: int
    counters: tuple[int, ...]
    unit_remaining: tuple[int, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "cycle": self.cycle,
            "accepted": self.accepted,
            "issue_mask": self.issue_mask,
            "done_mask": self.done_mask,
            "queue_count": self.queue_count,
            "counters": list(self.counters),
            "unit_remaining": list(self.unit_remaining),
        }


@dataclass
class CycleRunSummary:
    total_cycles: int
    skipped_cycles: int
    transition_trace: list[CycleTrace]
    counters: tuple[int, ...]
    unit_busy_cycles: tuple[int, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_cycles": self.total_cycles,
            "skipped_cycles": self.skipped_cycles,
            "transition_trace": [trace.to_dict() for trace in self.transition_trace],
            "counters": list(self.counters),
            "unit_busy_cycles": list(self.unit_busy_cycles),
        }


@dataclass
class CycleTPB:
    queue_depth: int = 16
    units: int = 6
    counter_count: int = 64
    counter_width: int = 16
    queue: list[RTLInstruction] = field(default_factory=list)
    unit_state: list[UnitState] = field(default_factory=lambda: [UnitState() for _ in range(6)])
    counters: list[int] = field(default_factory=lambda: [0] * 64)
    prior_done: list[RTLInstruction | None] = field(default_factory=lambda: [None] * 6)
    cycle: int = 0

    def __post_init__(self) -> None:
        if len(self.unit_state) != self.units:
            self.unit_state = [UnitState() for _ in range(self.units)]
        if len(self.counters) != self.counter_count:
            self.counters = [0] * self.counter_count
        if len(self.prior_done) != self.units:
            self.prior_done = [None] * self.units

    def _dependency_ready(self, instruction: RTLInstruction) -> bool:
        return not instruction.monitor_enable or (
            self.counters[instruction.monitor_index] >= instruction.expected
        )

    def issue_selection(self) -> dict[int, int]:
        selected: dict[int, int] = {}
        seen: set[int] = set()
        for index, instruction in enumerate(self.queue):
            unit = instruction.unit
            if unit >= self.units or unit in seen:
                continue
            seen.add(unit)
            if not self.unit_state[unit].busy and self._dependency_ready(instruction):
                selected[unit] = index
        return selected

    def input_ready(self) -> bool:
        issued = len(self.issue_selection())
        return len(self.queue) - issued < self.queue_depth

    def step(self, incoming: RTLInstruction | None = None) -> CycleTrace:
        selection = self.issue_selection()
        accepted = incoming is not None and self.input_ready()

        for completed in self.prior_done:
            if completed is not None and completed.update_enable:
                mask = (1 << self.counter_width) - 1
                index = completed.update_index
                self.counters[index] = (self.counters[index] + completed.update_amount) & mask

        done_now: list[RTLInstruction | None] = [None] * self.units
        for unit, state in enumerate(self.unit_state):
            if state.busy:
                if state.remaining <= 1:
                    done_now[unit] = state.instruction
                    self.unit_state[unit] = UnitState()
                else:
                    state.remaining -= 1

        issue_mask = 0
        selected_indices = set(selection.values())
        for unit, index in selection.items():
            instruction = self.queue[index]
            self.unit_state[unit] = UnitState(
                instruction=instruction,
                remaining=max(1, instruction.work_cycles),
            )
            issue_mask |= 1 << unit

        self.queue = [
            instruction
            for index, instruction in enumerate(self.queue)
            if index not in selected_indices
        ]
        if accepted and incoming is not None:
            self.queue.append(incoming)

        done_mask = sum(1 << unit for unit, instruction in enumerate(done_now) if instruction)
        trace = CycleTrace(
            cycle=self.cycle,
            accepted=accepted,
            issue_mask=issue_mask,
            done_mask=done_mask,
            queue_count=len(self.queue),
            counters=tuple(self.counters),
            unit_remaining=tuple(state.remaining for state in self.unit_state),
        )
        self.prior_done = done_now
        self.cycle += 1
        return trace

    @property
    def idle(self) -> bool:
        return (
            not self.queue
            and not any(state.busy for state in self.unit_state)
            and not any(self.prior_done)
        )


def simulate_program(
    program: list[RTLInstruction],
    queue_depth: int = 16,
    max_cycles: int = 1_000_000,
) -> list[CycleTrace]:
    model = CycleTPB(queue_depth=queue_depth)
    next_instruction = 0
    traces: list[CycleTrace] = []
    while (next_instruction < len(program) or not model.idle) and model.cycle < max_cycles:
        incoming = None
        if next_instruction < len(program) and model.input_ready():
            incoming = program[next_instruction]
            next_instruction += 1
        traces.append(model.step(incoming))
    if next_instruction != len(program) or not model.idle:
        raise TimeoutError(f"cycle model did not quiesce within {max_cycles} cycles")
    return traces


def simulate_program_fast(
    program: list[RTLInstruction],
    queue_depth: int = 16,
    feed_interval: int = 1,
    max_cycles: int = 1_000_000_000,
) -> CycleRunSummary:
    if feed_interval <= 0:
        raise ValueError("feed_interval must be positive")
    model = CycleTPB(queue_depth=queue_depth)
    next_instruction = 0
    transitions: list[CycleTrace] = []
    skipped = 0
    busy_cycles = [0] * model.units
    while (next_instruction < len(program) or not model.idle) and model.cycle < max_cycles:
        can_feed = (
            next_instruction < len(program)
            and model.cycle % feed_interval == 0
            and model.input_ready()
        )
        incoming = program[next_instruction] if can_feed else None
        if can_feed:
            next_instruction += 1

        selection = model.issue_selection()
        if (
            incoming is None
            and (next_instruction >= len(program) or not model.input_ready())
            and not selection
            and not any(model.prior_done)
            and any(state.busy for state in model.unit_state)
        ):
            minimum = min(state.remaining for state in model.unit_state if state.busy)
            jump = minimum - 1
            if jump > 0:
                for unit, state in enumerate(model.unit_state):
                    if state.busy:
                        state.remaining -= jump
                        busy_cycles[unit] += jump
                model.cycle += jump
                skipped += jump
                continue

        for unit, state in enumerate(model.unit_state):
            if state.busy:
                busy_cycles[unit] += 1
        row = model.step(incoming)
        if row.accepted or row.issue_mask or row.done_mask or any(model.prior_done):
            transitions.append(row)
    if next_instruction != len(program) or not model.idle:
        raise TimeoutError(f"cycle model did not quiesce within {max_cycles} cycles")
    return CycleRunSummary(
        total_cycles=model.cycle,
        skipped_cycles=skipped,
        transition_trace=transitions,
        counters=tuple(model.counters),
        unit_busy_cycles=tuple(busy_cycles),
    )
