from __future__ import annotations

import re
from dataclasses import dataclass, field
from fractions import Fraction
from itertools import zip_longest
from typing import TYPE_CHECKING

from pydantic import UUID4
from sqlalchemy.orm import Session

if TYPE_CHECKING:
    from ingredient_parser.dataclasses import IngredientAmount, LabelledToken
    from ingredient_parser.dataclasses import ParsedIngredient as IngredientParserParsedIngredient

from mealie.core.root_logger import get_logger
from mealie.lang.providers import Translator
from mealie.schema.recipe import RecipeIngredient
from mealie.schema.recipe.recipe_ingredient import (
    IngredientConfidence,
    IngredientFoodCreate,
    IngredientFoodOut,
    IngredientUnitCreate,
    IngredientUnitOut,
    ParsedIngredient,
    RecipeIngredientSubstitution,
    RegisteredParser,
)
from mealie.services.parser_services.measurements import (
    amount_notes,
    inspect_ingredient,
    nlp_measurements,
    review_measurement,
)

from . import brute
from ._base import ABCIngredientParser, needs_review, valid_range
from .parser_utils import extract_quantity_from_string, leading_quantity_range

logger = get_logger(__name__)


class BruteForceParser(ABCIngredientParser):
    """
    Brute force ingredient parser.
    """

    async def parse_one(self, ingredient_string: str) -> ParsedIngredient:
        bfi = brute.parse(ingredient_string, self)
        if bfi.amount_max is not None and not valid_range(bfi.amount, bfi.amount_max):
            return needs_review(ingredient_string)

        parsed_ingredient = ParsedIngredient(
            input=ingredient_string,
            ingredient=RecipeIngredient(
                original_text=ingredient_string,
                unit=IngredientUnitCreate(name=bfi.unit),
                food=IngredientFoodCreate(name=bfi.food),
                quantity=bfi.amount,
                quantity_max=bfi.amount_max if bfi.amount_max != bfi.amount else None,
                note=bfi.note,
            ),
        )

        matched_ingredient = self.find_ingredient_match(parsed_ingredient)

        qty_conf = 1
        note_conf = 1

        unit_obj = matched_ingredient.ingredient.unit
        food_obj = matched_ingredient.ingredient.food

        unit_conf = 1 if bfi.unit is None or isinstance(unit_obj, IngredientUnitOut) else 0
        food_conf = 1 if bfi.food is None or isinstance(food_obj, IngredientFoodOut) else 0

        avg_conf = (qty_conf + unit_conf + food_conf + note_conf) / 4

        matched_ingredient.confidence = IngredientConfidence(
            average=avg_conf,
            quantity=qty_conf,
            unit=unit_conf,
            food=food_conf,
            comment=note_conf,
        )

        return matched_ingredient

    async def parse(self, ingredients: list[str]) -> list[ParsedIngredient]:
        return [await self.parse_one(ingredient) for ingredient in ingredients]


@dataclass
class _IngredientPart:
    qty: float = 0
    qty_max: float | None = None
    unit: str = ""
    food: str = ""
    extra_amounts: list[IngredientAmount] = field(default_factory=list)
    qty_conf: float = 0
    unit_conf: float = 0
    food_conf: float = 0

    @property
    def component_confidences(self) -> list[float]:
        """Only include components the parser found on the primary ingredient."""
        confidences: list[float] = []

        if self.qty:
            confidences.append(self.qty_conf)
        if self.unit:
            confidences.append(self.unit_conf)
        if self.food:
            confidences.append(self.food_conf)
        return confidences

    @property
    def avg_conf(self) -> float:
        confs = [self.qty_conf, self.unit_conf, self.food_conf]
        return sum(confs) / len(confs)


class NLPParser(ABCIngredientParser):
    """
    Class for Ingredient Parser library
    """

    @classmethod
    def _extract_amount(cls, ingredient: IngredientParserParsedIngredient) -> IngredientAmount:
        from ingredient_parser.dataclasses import CompositeIngredientAmount, IngredientAmount

        if not (ingredient_amounts := ingredient.amount):
            return IngredientAmount(
                quantity=Fraction(0), quantity_max=Fraction(0), unit="", text="", confidence=0, starting_index=-1
            )

        ingredient_amount = ingredient_amounts[0]
        if isinstance(ingredient_amount, CompositeIngredientAmount):
            ingredient_amount = ingredient_amount.amounts[0]

        return ingredient_amount

    @classmethod
    def _extract_quantity(cls, ingredient_amount: IngredientAmount) -> tuple[float, float]:
        confidence = ingredient_amount.confidence

        if isinstance(ingredient_amount.quantity, str):
            qty = extract_quantity_from_string(ingredient_amount.quantity)[0]
        else:
            try:
                qty = float(ingredient_amount.quantity)
            except ValueError:
                qty = 0
                confidence = 0

        return qty, confidence

    @classmethod
    def _extract_unit(cls, ingredient_amount: IngredientAmount) -> tuple[str, float]:
        confidence = ingredient_amount.confidence
        unit = str(ingredient_amount.unit) if ingredient_amount.unit else ""
        return unit, confidence

    _OPTIONAL_ONLY_RE = re.compile(r"^\s*(?:\(\s*optional\s*\)|optional:?)\s*$", re.IGNORECASE)
    _OPTIONAL_PAREN_RE = re.compile(r"\s*\(\s*optional\s*\)\s*", re.IGNORECASE)
    _OPTIONAL_LEADING_RE = re.compile(r"^\s*optional\s*[:,;]\s*", re.IGNORECASE)
    _OPTIONAL_TRAILING_RE = re.compile(r"\s*[,;]\s*optional\s*$", re.IGNORECASE)
    _OPTIONAL_MIDDLE_RE = re.compile(r"\s*([,;])\s*optional\s*(?=[,;])", re.IGNORECASE)

    @classmethod
    def _strip_optional_comment(cls, comment: str) -> tuple[bool, str]:
        if cls._OPTIONAL_ONLY_RE.match(comment):
            return True, ""

        cleaned = comment
        matched = False

        if cls._OPTIONAL_PAREN_RE.search(cleaned):
            cleaned = cls._OPTIONAL_PAREN_RE.sub(" ", cleaned)
            matched = True
        if cls._OPTIONAL_LEADING_RE.search(cleaned):
            cleaned = cls._OPTIONAL_LEADING_RE.sub("", cleaned)
            matched = True
        if cls._OPTIONAL_TRAILING_RE.search(cleaned):
            cleaned = cls._OPTIONAL_TRAILING_RE.sub("", cleaned)
            matched = True
        if cls._OPTIONAL_MIDDLE_RE.search(cleaned):
            cleaned = cls._OPTIONAL_MIDDLE_RE.sub("", cleaned)
            matched = True

        if not matched:
            return False, comment

        cleaned = re.sub(r"\s*([,;])\s*(?:[,;]\s*)+", r"\1 ", cleaned)
        cleaned = re.sub(r"\s+([,;])", r"\1", cleaned)
        cleaned = re.sub(r"\s{2,}", " ", cleaned)
        cleaned = cleaned.strip(" ,;:")
        return True, cleaned

    @classmethod
    def _extract_note(
        cls, ingredient: IngredientParserParsedIngredient, extra_amounts: list[IngredientAmount] | None = None
    ) -> tuple[str, float, bool]:
        confidences: list[float] = []
        note_parts: list[str] = []
        optional = False

        if ingredient.size:
            note_parts.append(ingredient.size.text)
            confidences.append(ingredient.size.confidence)
        if ingredient.preparation:
            note_parts.append(ingredient.preparation.text)
            confidences.append(ingredient.preparation.confidence)
        if ingredient.comment:
            optional, comment_text = cls._strip_optional_comment(ingredient.comment.text)
            if comment_text:
                note_parts.append(comment_text)
                confidences.append(ingredient.comment.confidence)
        if ingredient.purpose:
            note_parts.append(ingredient.purpose.text)
            confidences.append(ingredient.purpose.confidence)

        # extra amounts go into the note too, so their confidence counts toward it;
        # without this, a note of only extra amounts ("(30 ml)") scores 0
        if extra_amounts:
            confidences.extend(amount.confidence for amount in extra_amounts)

        # average confidence among all note parts
        confidence = sum(confidences) / len(confidences) if confidences else 0

        note = ", ".join(note_parts)
        note = note.replace("(", "").replace(")", "")

        # insert extra amounts to the front of the notes with parenthesis
        if extra_amounts:
            amt_part = "(" + ", ".join([amount.text for amount in extra_amounts]) + ")"
            note = " ".join(filter(None, [amt_part, note]))

        return note, confidence, optional

    def _convert_extra_ingredients(
        self, extra_ingredients: list[RecipeIngredient]
    ) -> list[RecipeIngredientSubstitution]:
        """
        Turns the alternatives the parser found -- the second and later names in "stock or
        broth" -- into substitutions on the primary ingredient.

        A substitution holds a food and a note and nothing else, so an alternative carrying its
        own quantity or unit is kept as text instead: reducing it to a bare food reference would
        lose the "2 cups" in "1 cup stock or 2 cups broth". Converting between the two is out of
        scope. An alternative whose food matches nothing in the database falls back to text for
        the same reason the AI parser does -- the column holds a food id, and one that resolves
        to nothing is dropped on save.
        """

        substitutions: list[RecipeIngredientSubstitution] = []
        for extra in extra_ingredients:
            if extra.food and not extra.quantity and not extra.unit and not extra.note:
                if food_match := self.data_matcher.find_food_match(extra.food):
                    substitutions.append(RecipeIngredientSubstitution(substitute_food_id=food_match.id))
                    continue

            if extra.display:
                substitutions.append(RecipeIngredientSubstitution(note=extra.display))

        return substitutions

    def _convert_ingredient(
        self, ingredient: IngredientParserParsedIngredient, tokens: list[LabelledToken]
    ) -> ParsedIngredient:
        from ingredient_parser.dataclasses import CompositeIngredientAmount

        # The NLP library sorts the endpoints, even for ambiguous input such as 1-1/2.
        bounds = leading_quantity_range(ingredient.sentence)
        if bounds and not valid_range(bounds[0], bounds[1]):
            return needs_review(ingredient.sentence)

        ing_parts: list[_IngredientPart] = []

        parsed_amounts = nlp_measurements(ingredient, tokens, self.data_matcher)
        if not parsed_amounts and len(ingredient.name) > 1 and len(ingredient.amount) > 1:
            # In "2 cartons (500 ml) stock" the model can treat cartons and
            # stock as separate foods. Pairing them would invent a substitution.
            start = ingredient.amount[1].starting_index
            if 0 < start < len(tokens) and tokens[start - 1].text == "(":
                return review_measurement(ingredient.sentence)
        amounts = ingredient.amount[:1] if parsed_amounts else ingredient.amount
        for amount, ing_name in zip_longest(amounts, ingredient.name, fillvalue=None):
            if amount and not ing_name and ing_parts:
                # an amount with no name is another measurement of the primary ingredient
                # (e.g. the "(42g)" in "3 tablespoons (42g) water"), not an alternative ingredient
                ing_parts[0].extra_amounts.extend(amount_notes(amount))
                continue

            part = _IngredientPart()

            if amount:
                if isinstance(amount, CompositeIngredientAmount):
                    if amount.subtractive:
                        return review_measurement(ingredient.sentence)
                    if not parsed_amounts:
                        part.extra_amounts = amount_notes(amount, skip_primary=True)
                    amount = amount.amounts[0]

                part.qty, part.qty_conf = self._extract_quantity(amount)
                if amount.RANGE:
                    if isinstance(amount.quantity_max, str):
                        return needs_review(ingredient.sentence)
                    maximum = float(amount.quantity_max)
                    if not valid_range(part.qty, maximum):
                        return needs_review(ingredient.sentence)
                    if maximum != part.qty:
                        part.qty_max = maximum
                part.unit, part.unit_conf = self._extract_unit(amount)

            if ing_name:
                part.food = ing_name.text
                part.food_conf = ing_name.confidence

            ing_parts.append(part)

        note, note_conf, optional = self._extract_note(ingredient, ing_parts[0].extra_amounts if ing_parts else None)

        # Safeguard in case the parser outputs nothing
        if not ing_parts:
            ing_parts.append(_IngredientPart())

        # average confidence for components which were parsed
        # uses ing_parts[0] since this is the primary ingredient
        primary = ing_parts[0]
        if bounds and bounds[0] != bounds[1] and primary.qty_max is None:
            return needs_review(ingredient.sentence)
        confidences = primary.component_confidences
        if note:
            confidences.append(note_conf)
        if parsed_amounts:
            confidences.extend(parsed_amounts.confidences)
        if len(ing_parts) > 1:
            confidences.extend([part.avg_conf for part in ing_parts[1:]])

        recipe_ingredients: list[RecipeIngredient] = []
        for i, part in enumerate(ing_parts):
            if not i:
                ing_note = note
            elif part.extra_amounts:
                # A substitution only has a food and note. Preserve its quantities as text.
                ing_note = ", ".join(self.t("recipe.and-amount", amount=a.text) for a in part.extra_amounts)
            else:
                ing_note = None
            recipe_ingredients.append(
                RecipeIngredient(
                    quantity=part.qty,
                    quantity_max=part.qty_max,
                    unit=IngredientUnitCreate(name=part.unit) if part.unit else None,
                    additional_amounts=parsed_amounts.additional if not i and parsed_amounts else [],
                    equivalents=parsed_amounts.equivalents if not i and parsed_amounts else [],
                    food=IngredientFoodCreate(name=part.food) if part.food else None,
                    note=ing_note,
                    optional=optional if not i else False,
                )
            )

        primary_ingredient = recipe_ingredients[0]  # there will always be at least one recipe ingredient
        primary_ingredient.original_text = ingredient.sentence
        extra_ingredients = recipe_ingredients[1:] if len(recipe_ingredients) > 1 else []

        if extra_ingredients:
            primary_ingredient.substitutions = self._convert_extra_ingredients(extra_ingredients)

        parsed_ingredient = ParsedIngredient(
            input=ingredient.sentence,
            has_unresolved_amounts=bool(primary.extra_amounts),
            confidence=IngredientConfidence(
                average=(sum(confidences) / len(confidences)) if confidences else 0,
                quantity=primary.qty_conf,
                unit=primary.unit_conf,
                food=primary.food_conf,
                comment=note_conf,
            ),
            ingredient=primary_ingredient,
        )

        return self.find_ingredient_match(parsed_ingredient)

    async def parse_one(self, ingredient_string: str) -> ParsedIngredient:
        return self._convert_ingredient(*inspect_ingredient(ingredient_string, self.data_matcher))

    async def parse(self, ingredients: list[str]) -> list[ParsedIngredient]:
        return [await self.parse_one(ingredient) for ingredient in ingredients]


__registrar: dict[RegisteredParser, type[ABCIngredientParser]] = {
    RegisteredParser.nlp: NLPParser,
    RegisteredParser.brute: BruteForceParser,
}


def get_parser(
    parser: RegisteredParser, group_id: UUID4, session: Session, translator: Translator
) -> ABCIngredientParser:
    """
    get_parser returns an ingredient parser based on the string enum value
    passed in.
    """
    if parser == RegisteredParser.openai:
        from .openai import OpenAIParser

        return OpenAIParser(group_id, session, translator)
    return __registrar.get(parser, NLPParser)(group_id, session, translator)
