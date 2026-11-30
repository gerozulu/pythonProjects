"""Personal budget inputs and estimates, separate from recorded transactions."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Money = Annotated[
    Decimal,
    Field(gt=0, le=Decimal("999999999999.99"), max_digits=14, decimal_places=2),
]
Frequency = Literal["mensual", "quincenal", "semanal"]
PERIOD_DAYS = {"mensual": 30, "quincenal": 15, "semanal": 7}


def today_in_colombia():
    return datetime.now(timezone(timedelta(hours=-5))).date()


def money(value: Decimal) -> str:
    return format(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), ".2f")


class DescribedCategory(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    categoria: str = Field(min_length=1, max_length=80)
    detalle: str = Field(default="", max_length=500)
    monto: Money

    @model_validator(mode="after")
    def describe_other(self):
        if self.categoria.casefold() == "otro" and not self.detalle:
            raise ValueError("Describe el concepto en el campo de información extra para Otro")
        return self


class BudgetExpense(DescribedCategory):
    """Every amount is a monthly estimate, not a recorded payment."""


class ProfileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ingreso_monto: Annotated[Decimal, Field(ge=0, le=Decimal("999999999999.99"), max_digits=14, decimal_places=2)]
    ingreso_frecuencia: Frequency
    gastos_principales: list[BudgetExpense] = Field(default_factory=list, max_length=30)


class MovementInput(DescribedCategory):
    fecha: date
    tipo: Literal["ingreso", "gasto"]
    descripcion: str = Field(min_length=1, max_length=300)


def budget_reference(profile: dict, days: int) -> dict:
    expected_income = (
        Decimal(profile["ingreso_monto"])
        * days
        / PERIOD_DAYS[profile["ingreso_frecuencia"]]
    )
    monthly_expenses = sum(
        (Decimal(item["monto"]) for item in profile["gastos_principales"]),
        Decimal("0"),
    )
    expected_income = Decimal(money(expected_income))
    expected_expenses = Decimal(money(monthly_expenses * days / 30))
    return {
        "ingresos_periodo": money(expected_income),
        "gastos_principales_periodo": money(expected_expenses),
        "balance_planificado": money(expected_income - expected_expenses),
        "gastos_principales_mensuales": money(monthly_expenses),
    }
