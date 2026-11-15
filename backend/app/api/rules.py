"""Reguły użytkownika przy zapisanej trasie (CRUD)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.api.deps import get_route_repository, get_rule_repository
from app.api.routes import load
from app.errors import ApiError
from app.models.route_rule import RouteRule
from app.repositories.route_repository import RouteRepository
from app.repositories.rule_repository import MAX_RULES_PER_ROUTE, RuleRepository
from app.schemas.api import RuleIn, RuleOut

router = APIRouter(prefix="/routes/{route_id}/rules", tags=["rules"])
Routes = Annotated[RouteRepository, Depends(get_route_repository)]
Rules = Annotated[RuleRepository, Depends(get_rule_repository)]


def to_out(rule: RouteRule) -> RuleOut:
    assert rule.id is not None
    return RuleOut(
        id=rule.id,
        route_id=rule.route_id,
        kind=rule.kind,
        line=rule.line,
        minutes=rule.minutes,
        from_time=rule.from_time,
        to_time=rule.to_time,
        days=[int(d) for d in rule.days.split(",") if d],
        note=rule.note,
    )


def apply(rule: RouteRule, data: RuleIn) -> None:
    rule.kind, rule.line, rule.minutes = data.kind, data.line.upper(), data.minutes
    rule.from_time, rule.to_time = data.from_time, data.to_time
    rule.days = ",".join(str(day) for day in data.days)
    rule.note = data.note.strip()


def load_rule(rules: RuleRepository, route_id: int, rule_id: int) -> RouteRule:
    rule = rules.get(route_id, rule_id)
    if rule is None:
        raise ApiError(404, "rule_not_found", "Nie ma takiej reguły")
    return rule


@router.get("", response_model=list[RuleOut])
def list_rules(route_id: int, routes: Routes, rules: Rules) -> list[RuleOut]:
    load(routes, route_id)
    return [to_out(rule) for rule in rules.list(route_id)]


@router.post("", response_model=RuleOut, status_code=201)
def create_rule(route_id: int, data: RuleIn, routes: Routes, rules: Rules) -> RuleOut:
    load(routes, route_id)
    if rules.count(route_id) >= MAX_RULES_PER_ROUTE:
        raise ApiError(409, "rule_limit", f"Do jednej trasy można dodać najwyżej {MAX_RULES_PER_ROUTE} reguł")
    rule = RouteRule(client_id="", route_id=route_id, kind="", line="")
    apply(rule, data)
    return to_out(rules.add(rule))


@router.put("/{rule_id}", response_model=RuleOut)
def update_rule(route_id: int, rule_id: int, data: RuleIn, routes: Routes, rules: Rules) -> RuleOut:
    load(routes, route_id)
    rule = load_rule(rules, route_id, rule_id)
    apply(rule, data)
    return to_out(rules.save(rule))


@router.delete("/{rule_id}", status_code=204)
def delete_rule(route_id: int, rule_id: int, routes: Routes, rules: Rules) -> Response:
    load(routes, route_id)
    rules.delete(load_rule(rules, route_id, rule_id))
    return Response(status_code=204)
