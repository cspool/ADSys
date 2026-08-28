from __future__ import annotations

from dataclasses import dataclass
from itertools import product


@dataclass(frozen=True)
class LoopLevel:
    initial: int
    step: int
    final: int

    def values(self) -> tuple[int, ...]:
        if self.step == 0:
            raise ValueError("TWU step cannot be zero")
        if self.step > 0 and self.initial > self.final:
            return ()
        if self.step < 0 and self.initial < self.final:
            return ()
        stop = self.final + (1 if self.step > 0 else -1)
        return tuple(range(self.initial, stop, self.step))


@dataclass(frozen=True)
class TensorWalker:
    levels: tuple[LoopLevel, ...]
    base: int = 0

    def addresses(self) -> list[int]:
        if not self.levels:
            return [self.base]
        return [
            self.base + sum(offsets)
            for offsets in product(*(level.values() for level in self.levels))
        ]

    def double_buffered_addresses(self, iterations: int, buffer_offset: int) -> list[int]:
        if iterations < 0:
            raise ValueError("iterations cannot be negative")
        base_addresses = self.addresses()
        result: list[int] = []
        for iteration in range(iterations):
            offset = buffer_offset if iteration % 2 else 0
            result.extend(address + offset for address in base_addresses)
        return result


def hbsm_bank(address: int, banks: int = 32, interleave_bytes: int = 32) -> int:
    if address < 0:
        raise ValueError("address cannot be negative")
    if banks <= 0 or interleave_bytes <= 0:
        raise ValueError("banks and interleave must be positive")
    return (address // interleave_bytes) % banks


def bank_efficiency(
    tile_count: int,
    stride_bytes: int,
    banks: int = 32,
    interleave_bytes: int = 32,
) -> float:
    """Return occupied-bank ratio for one regular mini-tensor stream.

    A floor prevents a single-bank stream from becoming unrealistically free; the
    event model still serializes same-bank traffic through HBSM requester ports.
    """

    if tile_count <= 0:
        return 1.0
    occupied = {
        hbsm_bank(index * stride_bytes, banks=banks, interleave_bytes=interleave_bytes)
        for index in range(min(tile_count, banks * 4))
    }
    return max(1 / banks, len(occupied) / banks)
