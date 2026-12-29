"""Resolve explicitly authored measurements without converting units or inferring totals."""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from mealie.db.models.recipe.ingredient import IngredientUnitModel
from mealie.schema.recipe.recipe_ingredient import (
    INGREDIENT_QTY_PRECISION,
    IngredientConfidence,
    ParsedIngredient,
    RecipeIngredient,
    RecipeIngredientAmount,
    RecipeIngredientEquivalent,
)

if TYPE_CHECKING:
    from ingredient_parser.dataclasses import CompositeIngredientAmount, IngredientAmount, LabelledToken
    from ingredient_parser.dataclasses import ParsedIngredient as NLPIngredient

    from mealie.schema.openai.recipe_ingredient import OpenAIIngredient, OpenAIIngredientAmount

    from ._base import DataMatcher


@dataclass
class Measurements:
    additional: list[RecipeIngredientAmount] = field(default_factory=list)
    equivalents: list[RecipeIngredientEquivalent] = field(default_factory=list)
    confidences: list[float] = field(default_factory=list)


def review_measurement(source: str) -> ParsedIngredient:
    return ParsedIngredient(
        input=source,
        has_unresolved_amounts=True,
        ingredient=RecipeIngredient(original_text=source, note=source),
        confidence=IngredientConfidence(average=0, quantity=0),
    )


def resolve_amount(matcher: DataMatcher, quantity: float, *names: str) -> RecipeIngredientAmount | None:
    # A fuzzy match here would silently turn an unknown unit into a different, scalable amount.
    if math.isfinite(quantity) and quantity > 0:
        for name in names:
            if name and (unit := matcher.units_by_alias.get(IngredientUnitModel.normalize(name))):
                return RecipeIngredientAmount(quantity=quantity, unit=unit)
    return None


def inspect_ingredient(ingredient_string: str, matcher: DataMatcher) -> tuple[NLPIngredient, list[LabelledToken]]:
    from ingredient_parser import inspect_parser

    database_units = {}
    for ingredient_unit in matcher.units_by_id.values():
        if ingredient_unit.name:
            plural_name = ingredient_unit.plural_name or ingredient_unit.name
            database_units[plural_name] = ingredient_unit.name

        if ingredient_unit.abbreviation:
            plural_abbr = ingredient_unit.plural_abbreviation or ingredient_unit.abbreviation
            database_units[plural_abbr] = ingredient_unit.abbreviation

    # Keep the tokens that starting_index refers to, including parentheses and "+".
    result = inspect_parser(ingredient_string, custom_units=database_units)
    return result.PostProcessor.parsed, result.PostProcessor.tokens


def amount_notes(
    amount: IngredientAmount | CompositeIngredientAmount, *, skip_primary: bool = False
) -> list[IngredientAmount]:
    """Retain the operator in the note if the group contains an unknown unit."""
    from ingredient_parser.dataclasses import CompositeIngredientAmount

    if not isinstance(amount, CompositeIngredientAmount):
        return [amount]
    if skip_primary:
        return [replace(part, text=f"+ {part.text}") for part in amount.amounts[1:]]
    return [replace(amount.amounts[0], text=amount.text, confidence=amount.confidence)]


# Some versions of the parser recognize "can" and "bag" as volume or mass
# units. Others label the container as part of the food name (e.g. cartons).
_PACKAGE_NAMES = {
    "bag",
    "bar",
    "bottle",
    "box",
    "boxes",
    "can",
    "carton",
    "jar",
    "pack",
    "package",
    "packet",
    "stick",
    "tin",
}


def _possible_package(primary: IngredientAmount, tokens: list[LabelledToken], matcher: DataMatcher) -> bool:
    after_count = primary.starting_index + 1
    if after_count < len(tokens):
        word = tokens[after_count].text.casefold()
        if word in _PACKAGE_NAMES or word.removesuffix("s") in _PACKAGE_NAMES or word == "(":
            return True

    # Unknown count units may also describe a package. Allow custom units
    # when the group has explicitly defined a standard conversion.
    if isinstance(primary.unit, str) and primary.unit:
        saved = matcher.units_by_alias.get(IngredientUnitModel.normalize(primary.unit))
        return not saved or not saved.standard_unit
    return False


def nlp_measurements(
    ingredient: NLPIngredient, tokens: list[LabelledToken], matcher: DataMatcher
) -> Measurements | None:
    """Consume a complete expression or leave all the extra amounts for the parser's text fallback."""
    from ingredient_parser.dataclasses import CompositeIngredientAmount

    if not ingredient.amount:
        return None

    first = ingredient.amount[0]
    if len(ingredient.amount) == 1 and not isinstance(first, CompositeIngredientAmount):
        return None

    primary = first.amounts[0] if isinstance(first, CompositeIngredientAmount) else first
    if (
        isinstance(primary.quantity, str)
        or round(float(primary.quantity), INGREDIENT_QTY_PRECISION) <= 0
        or primary.SINGULAR
        or primary.MULTIPLIER
    ):
        return None

    result = Measurements()
    parenthesized: list[RecipeIngredientAmount] = []
    for index, group in enumerate(ingredient.amount):
        if isinstance(group, CompositeIngredientAmount):
            if group.subtractive:
                return None
            amounts = group.amounts
        else:
            amounts = [group]

        end = group.starting_index
        resolved: list[RecipeIngredientAmount] = []
        for amount in amounts:
            if amount is primary:
                continue
            if (
                amount.SINGULAR
                or amount.MULTIPLIER
                or amount.RANGE
                or amount.APPROXIMATE
                or isinstance(amount.quantity, str)
                or not amount.unit
            ):
                return None
            # The library canonicalizes "g" to "gram". Also try the author's abbreviation.
            start_unit = end = amount.starting_index + 1
            while end < len(tokens) and tokens[end].label == "UNIT":
                end += 1
            unit = " ".join(token.text for token in tokens[start_unit:end])
            extra = resolve_amount(matcher, float(amount.quantity), str(amount.unit).replace("_", " "), unit)
            if extra is None:
                return None
            resolved.append(extra)
            result.confidences.append(amount.confidence)

        if not index:
            result.additional.extend(resolved)
            continue

        # Separate amounts may be package sizes or belong to another named ingredient.
        # Inspect the connector before pairing the remaining names with their amounts.
        start = group.starting_index
        if not 0 < start < len(tokens):
            return None
        connector = tokens[start - 1].text.lower()
        if parenthesized:
            if connector not in {"+", "plus"}:
                return None
            parenthesized.extend(resolved)
        elif connector in {"+", "plus"} and not result.equivalents and len(ingredient.name) <= 1:
            result.additional.extend(resolved)
        elif connector in {"(", "/", "or"}:
            if connector != "(" and len(ingredient.name) > 1:
                return None
            if _possible_package(primary, tokens, matcher):
                return None
            if connector != "(":
                result.equivalents.append(RecipeIngredientEquivalent(amounts=resolved))
            else:
                parenthesized = resolved
        else:
            return None

        # The NLP library can split "(1 cup + 2 tbsp)" into two separate amounts.
        if parenthesized and end < len(tokens) and tokens[end].text == ")":
            result.equivalents.append(RecipeIngredientEquivalent(amounts=parenthesized))
            parenthesized = []

    return None if parenthesized else result


def ai_measurements(ingredient: OpenAIIngredient, source: str, matcher: DataMatcher) -> Measurements | None:
    """Only accept measurements when the source independently confirms the same groups."""
    if not ingredient.additional_amounts and not ingredient.equivalents:
        return Measurements()
    if (
        not ingredient.quantity
        or not math.isfinite(ingredient.quantity)
        or round(ingredient.quantity, INGREDIENT_QTY_PRECISION) <= 0
    ):
        return None

    parsed, tokens = inspect_ingredient(source, matcher)
    authored = nlp_measurements(parsed, tokens, matcher)
    if not authored:
        return None

    from ingredient_parser.dataclasses import CompositeIngredientAmount

    first = parsed.amount[0]
    primary = first.amounts[0] if isinstance(first, CompositeIngredientAmount) else first
    if not math.isclose(float(primary.quantity), ingredient.quantity, abs_tol=0.0005):
        return None
    unit = str(primary.unit or "").replace("_", " ")
    proposed_unit = (ingredient.unit or "").strip()
    if unit.casefold() != proposed_unit.casefold():
        actual = resolve_amount(matcher, ingredient.quantity, unit)
        proposed = resolve_amount(matcher, ingredient.quantity, proposed_unit)
        if not actual or not proposed or actual.unit.id != proposed.unit.id:
            return None

    def matches(proposed: list[OpenAIIngredientAmount], actual: list[RecipeIngredientAmount]) -> bool:
        if len(proposed) != len(actual):
            return False
        for amount, expected in zip(proposed, actual, strict=True):
            resolved = resolve_amount(matcher, amount.quantity, amount.unit.strip())
            if (
                not resolved
                or resolved.unit.id != expected.unit.id
                or not math.isclose(resolved.quantity, expected.quantity, abs_tol=0.0005)
            ):
                return False
        return True

    if not matches(ingredient.additional_amounts, authored.additional):
        return None
    if len(ingredient.equivalents) != len(authored.equivalents):
        return None
    for group, expected in zip(ingredient.equivalents, authored.equivalents, strict=True):
        if not matches(group.amounts, expected.amounts):
            return None
    return authored
