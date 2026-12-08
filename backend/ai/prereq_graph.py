"""Prerequisite graph with NetworkX.

Edges come only from stored prerequisite_edges (entered by faculty/admin or imported);
nothing is inferred (CLAUDE.md rule 11). Edge X -> Y means "X is a prerequisite of Y".
Node keys: "course:<id>", "topic:<id>", "nptel_course:<id>".
"""
from __future__ import annotations

import networkx as nx

MAX_CYCLES_REPORTED = 20


def node(kind: str, node_id: int) -> str:
    return f"{kind}:{node_id}"


def build(edges) -> nx.DiGraph:
    g = nx.DiGraph()
    for e in edges:
        g.add_edge(node(e["src_type"], e["src_id"]), node(e["dst_type"], e["dst_id"]),
                   id=e["id"], verified=bool(e["verified"]))
    return g


def cycles(g: nx.DiGraph) -> list[list[str]]:
    out = []
    for c in nx.simple_cycles(g):
        out.append(c)
        if len(out) >= MAX_CYCLES_REPORTED:
            break
    return out


def nodes_in_cycles(g: nx.DiGraph) -> set[str]:
    return {n for comp in nx.strongly_connected_components(g) if len(comp) > 1 for n in comp}


def would_create_cycle(g: nx.DiGraph, src: str, dst: str) -> list[str] | None:
    """If adding src -> dst closes a cycle, return the existing path dst ... src."""
    if src == dst:
        return [src]
    if g.has_node(dst) and g.has_node(src) and nx.has_path(g, dst, src):
        return nx.shortest_path(g, dst, src)
    return None


def direct_prerequisites(g: nx.DiGraph, target: str) -> list[tuple[str, bool]]:
    """(prerequisite node, verified) for each direct prerequisite of target."""
    if not g.has_node(target):
        return []
    return [(p, g.edges[p, target]["verified"]) for p in g.predecessors(target)]
