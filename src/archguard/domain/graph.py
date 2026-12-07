"""Pure dependency-graph helpers.

Cycle detection is a pure function over import edges, so it lives in the
domain: both the ARCH-002 evaluator and the explain use case need it, and
neither should duplicate the algorithm or import an adapter for it.
"""

from __future__ import annotations

from .code_model import ImportEdge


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


def find_cycles(edges: tuple[ImportEdge, ...]) -> list[list[str]]:
    """Find all distinct cycles in the import graph, deterministically.

    Uses an iterative depth-first traversal to avoid recursion-depth problems
    on large graphs. Cycles are returned as ``[a, b, ..., a]`` chains, sorted
    by their canonical rotation.
    """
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
