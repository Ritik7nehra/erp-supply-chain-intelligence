"""Run the data quality rules against a schema and collect findings."""
from __future__ import annotations

import pandas as pd

from .dq_rules import RULES, Rule


def record_key(values) -> str:
    return "|".join("" if v is None else str(v) for v in values)


def cycle_edges(edges: list[tuple[int, int, int]]) -> list[int]:
    """Ids of edges that sit on a cycle. ``edges`` is (edge id, parent, child).

    An edge is on a cycle exactly when both ends are in the same strongly
    connected component (Tarjan's algorithm, written iteratively).
    """
    graph: dict[int, list[int]] = {}
    for _, parent, child in edges:
        graph.setdefault(parent, []).append(child)
        graph.setdefault(child, [])

    index: dict[int, int] = {}
    low: dict[int, int] = {}
    component: dict[int, int] = {}
    stack: list[int] = []
    on_stack: set[int] = set()
    counter = 0

    for root in graph:
        if root in index:
            continue
        work = [(root, iter(graph[root]))]
        index[root] = low[root] = counter
        counter += 1
        stack.append(root)
        on_stack.add(root)
        while work:
            node, children = work[-1]
            advanced = False
            for child in children:
                if child not in index:
                    index[child] = low[child] = counter
                    counter += 1
                    stack.append(child)
                    on_stack.add(child)
                    work.append((child, iter(graph[child])))
                    advanced = True
                    break
                if child in on_stack:
                    low[node] = min(low[node], index[child])
            if advanced:
                continue
            work.pop()
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[node])
            if low[node] == index[node]:
                while True:
                    member = stack.pop()
                    on_stack.discard(member)
                    component[member] = node
                    if member == node:
                        break

    sizes: dict[int, int] = {}
    for comp in component.values():
        sizes[comp] = sizes.get(comp, 0) + 1
    return [eid for eid, parent, child in edges
            if component[parent] == component[child] and (sizes[component[parent]] > 1 or parent == child)]


def _run_rule(con, schema: str, rule: Rule) -> list[str]:
    if rule.id == "DQ-013":
        edges = con.execute(
            f"SELECT bom_line_id, parent_item_id, component_item_id FROM {schema}.bom "
            "WHERE parent_item_id IS NOT NULL AND component_item_id IS NOT NULL ORDER BY 1"
        ).fetchall()
        return [record_key([e]) for e in cycle_edges(edges)]
    rows = con.execute(rule.sql.format(s=schema)).fetchall()
    return [record_key(r) for r in rows]


def run(con, schema: str, rules: list[Rule] = RULES) -> pd.DataFrame:
    """Findings as one row per (rule, record)."""
    findings = []
    for rule in rules:
        for key in _run_rule(con, schema, rule):
            findings.append((rule.id, rule.table, key, rule.severity, rule.dimension))
    return pd.DataFrame(findings, columns=["rule_id", "table_name", "record_key", "severity", "dimension"])


def scorecard(con, schema: str, findings: pd.DataFrame) -> pd.DataFrame:
    """Pass rate per rule: the share of records in the table that satisfy it."""
    totals: dict[str, int] = {}
    rows = []
    for rule in RULES:
        if rule.table not in totals:
            totals[rule.table] = con.execute(f"SELECT count(*) FROM {schema}.{rule.table}").fetchall()[0][0]
        failed = int((findings.rule_id == rule.id).sum())
        total = totals[rule.table]
        rows.append((rule.id, rule.table, rule.name, rule.dimension, rule.severity, total, failed,
                     round(100 * (1 - failed / total), 3) if total else 100.0))
    return pd.DataFrame(rows, columns=["rule_id", "table_name", "rule", "dimension", "severity",
                                       "records", "failed", "pass_pct"])
