"""ARCH-002: circular module dependencies.

Detects cycles in the resolved internal import graph using an iterative
depth-first traversal (avoids recursion-depth problems). Produces one finding
per cycle with the complete dependency chain in the evidence.
"""

from __future__ import annotations

from ...domain.code_model import CodeModel, ImportEdge
from ...domain.findings import (
    Finding,
    Location,
    RuleOutcome,
    RuleStatus,
)
from ...domain.rules import ArchitectureRule

RULE_ID = "ARCH-002"


def evaluate_cycles(
    rule: ArchitectureRule,
    model: CodeModel,
    config=None,
) -> RuleOutcome:
    """Evaluate ARCH-002 against the resolved import graph."""
    edges = model.resolved_edges()
    cycles = _find_cycles(edges)

    findings: list[Finding] = []
    for cycle in cycles:
        chain = " -> ".join(cycle)
        findings.append(
            Finding(
                rule_id=rule.id,
                severity=rule.severity,
                location=Location(path=cycle[0], line=None),
                message=f"Circular dependency: {chain}.",
                evidence=chain,
                recommendation=(
                    "Refactor to break the dependency cycle, for example by "
                    "introducing an abstraction or inverting the dependency."
                ),
            )
        )

    findings.sort(key=lambda f: (f.location.path, f.message))
    if findings:
        return RuleOutcome(
            rule=rule,
            status=RuleStatus.VIOLATED,
            findings=tuple(findings),
        )
    return RuleOutcome(rule=rule, status=RuleStatus.PASSED)


def _build_adjacency(edges: tuple[ImportEdge, ...]):
    """Return (adjacency, nodes) for resolved edges that have a target."""
    adj: dict[str, set[str]] = {}
    nodes: set[str] = set()
    for edge in edges:
        if edge.resolved is None:
            nodes.add(edge.importer)
            continue
        adj.setdefault(edge.importer, set()).add(edge.resolved)
        nodes.add(edge.importer)
        nodes.add(edge.resolved)
    return adj, nodes


def _canon(cycle: list[str]) -> tuple[str, ...]:
    """Canonical rotation of a cycle (drops the repeated closing node)."""
    body = cycle[:-1]
    if not body:
        return tuple(cycle)
    min_i = min(range(len(body)), key=lambda i: body[i])
    return tuple(body[min_i:] + body[:min_i])


def _find_cycles(edges: tuple[ImportEdge, ...]) -> list[list[str]]:
    """Find all distinct cycles in the import graph, deterministically."""
    adj, nodes = _build_adjacency(edges)
    cycles: list[list[str]] = []
    seen_cycles: set[tuple[str, ...]] = set()
    discovered: set[str] = set()

    for start in sorted(nodes):
        if start in discovered or start not in adj:
            continue
        discovered.add(start)
        # Stack of (node, iterator over its sorted neighbors).
        stack = [(start, iter(sorted(adj[start])))]
        path = [start]
        on_path = {start}
        while stack:
            node, it = stack[-1]
            advanced = False
            for nxt in it:
                if nxt in on_path:
                    # Back-edge: a cycle from nxt back to nxt.
                    idx = path.index(nxt)
                    cycle = path[idx:] + [nxt]
                    canon = _canon(cycle)
                    if canon not in seen_cycles:
                        seen_cycles.add(canon)
                        cycles.append(cycle)
                elif nxt not in discovered:
                    discovered.add(nxt)
                    path.append(nxt)
                    on_path.add(nxt)
                    stack.append((nxt, iter(sorted(adj.get(nxt, ())))))
                    advanced = True
                    break
            if not advanced:
                stack.pop()
                finished = path.pop()
                on_path.discard(finished)

    cycles.sort(key=lambda c: _canon(c))
    return cycles
