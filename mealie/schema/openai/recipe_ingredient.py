from typing import Any

from pydantic import Field, field_validator

from ._base import OpenAIBase


class OpenAIIngredientAmount(OpenAIBase):
    quantity: float
    unit: str


class OpenAIIngredientEquivalent(OpenAIBase):
    amounts: list[OpenAIIngredientAmount]


class OpenAIIngredient(OpenAIBase):
    quantity: float | None = Field(
        0,
        description="The numerical quantity as a whole number or float. Convert fractions to decimals.",
    )
    quantity_max: float | None = Field(None, description="Upper bound of an explicit quantity range, otherwise null.")
    unit: str | None = Field(
        None,
        description="The unit of measurement, e.g., 'cups', 'lbs', 'teaspoons'.",
    )
    food: str | None = Field(
        None,
        description="The ingredient itself, e.g., 'onions' or 'chicken breast'.",
    )
    note: str | None = Field(
        None,
        description=(
            "Preparation details, e.g., 'chopped', 'drained', 'peeled and minced'. "
            "If there are any elements you're not sure about, put them here."
        ),
    )
    additional_amounts: list[OpenAIIngredientAmount] = Field(
        default_factory=list, description="Amounts explicitly added to the first quantity of this food."
    )
    equivalents: list[OpenAIIngredientEquivalent] = Field(
        default_factory=list, description="Other ways the source expresses the entire amount of the same food."
    )
    substitutes: list[str] = Field(
        default_factory=list,
        description=(
            "Alternative foods the source explicitly offers for this ingredient, "
            "e.g. '1 cup chicken stock (or broth)' -> ['broth']. "
            "Only include alternatives stated in the text. Never suggest your own."
        ),
    )
    optional: bool = Field(
        False,
        description=(
            "True only when the text explicitly states the ingredient is optional "
            "(e.g., '(optional)', ', optional', 'if desired'). False for phrases like 'to taste'."
        ),
    )

    @field_validator("quantity", mode="before")
    def coerce_none_float(cls, v: Any) -> Any:
        return v or 0


class OpenAIIngredients(OpenAIBase):
    ingredients: list[OpenAIIngredient] = Field(
        default_factory=list,
        description="List of parsed ingredients.",
    )
