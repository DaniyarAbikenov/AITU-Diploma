"""Shared by every topic."""
from typing import Literal

from pydantic import BaseModel, ConfigDict

Status = Literal["ok", "warn", "risk"]


Currency = Literal["KZT", "USD", "EUR", "RUB"]  # account currencies (rates from nationalbank.kz)


class InModel(BaseModel):
    """Anything a client sends: no endless strings, no NaN or Infinity."""
    model_config = ConfigDict(str_max_length=1000, allow_inf_nan=False)


class Ok(BaseModel):
    ok: bool = True
