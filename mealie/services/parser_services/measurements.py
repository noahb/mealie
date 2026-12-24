"""Resolve explicitly authored measurements without converting units or inferring totals."""

from __future__ import annotations

import math
import re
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

from .parser_utils import convert_vulgar_fractions_to_regular_fractions, extract_quantity_from_string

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


_PACKAGES = {"can", "cans", "package", "packages", "jar", "jars", "bag", "bags", "tin", "tins", "box", "boxes"}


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
        if connector in {"+", "plus"} and not result.equivalents and len(ingredient.name) <= 1:
            result.additional.extend(resolved)
        elif connector in {"(", "/", "or"}:
            if connector != "(" and len(ingredient.name) > 1:
                return None
            if str(primary.unit).lower() in _PACKAGES:
                return None
            if connector == "(" and (end >= len(tokens) or tokens[end].text != ")"):
                return None
            result.equivalents.append(RecipeIngredientEquivalent(amounts=resolved))
        else:
            return None

    return result


def ai_measurements(ingredient: OpenAIIngredient, source: str, matcher: DataMatcher) -> Measurements | None:
    """Reject invented conversions and incomplete groups. The caller keeps the original line for review."""
    result = Measurements()
    if not ingredient.additional_amounts and not ingredient.equivalents:
        return result
    if (
        not ingredient.quantity
        or not math.isfinite(ingredient.quantity)
        or round(ingredient.quantity, INGREDIENT_QTY_PRECISION) <= 0
        or (ingredient.unit or "").lower() in _PACKAGES
    ):
        return None

    text = convert_vulgar_fractions_to_regular_fractions(source)
    # The first number belongs to the primary quantity. It cannot also prove an extra amount.
    numbers = re.finditer(r"(?:\d+\s+)?\d+/\d+|\d+(?:[.,]\d+)?", text)
    next(numbers, None)

    def resolve(amount: OpenAIIngredientAmount) -> RecipeIngredientAmount | None:
        unit = amount.unit.strip()
        resolved = resolve_amount(matcher, amount.quantity, unit)
        if not resolved:
            return None

        # Match each amount once, in source order. Skip range endpoints and subtractions.
        for match in numbers:
            if re.search(r"(?:[-–]|\bminus|\bto)\s*$", text[: match.start()], re.IGNORECASE):
                continue
            if not re.match(rf"\s*{re.escape(unit)}(?!\w)", text[match.end() :], re.IGNORECASE):
                continue
            quantity, _ = extract_quantity_from_string(match[0].replace(",", "."))
            if math.isclose(quantity, amount.quantity, abs_tol=0.0005):
                return resolved
        return None

    for amount in ingredient.additional_amounts:
        if not (extra := resolve(amount)):
            return None
        result.additional.append(extra)

    for group in ingredient.equivalents:
        amounts = []
        for amount in group.amounts:
            if not (extra := resolve(amount)):
                return None
            amounts.append(extra)
        if not amounts:
            return None
        result.equivalents.append(RecipeIngredientEquivalent(amounts=amounts))
    return result
