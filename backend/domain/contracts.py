from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator

Code = Annotated[str, Field(min_length=3, max_length=36, pattern=r"^[A-Z0-9]+(?:-[A-Z0-9]+)*$")]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=240)]
Minutes = Annotated[int, Field(ge=0, le=1439)]
ObservedTemperature = Annotated[int, Field(ge=20, le=250)]
AmbientTemperature = Annotated[int, Field(ge=-5, le=45)]
TargetTemperature = Annotated[int, Field(ge=100, le=260)]
Trays = Annotated[int, Field(ge=1, le=10)]
HandoffState = Literal["queued", "ready", "blocked", "signed"]


class Window(BaseModel):
    start_min: Minutes
    end_min: int = Field(ge=1, le=1440)

    @model_validator(mode="after")
    def validate_bounds(self):
        if self.end_min <= self.start_min:
            raise ValueError("The end minute must follow the start minute")
        return self


class OvenIn(BaseModel):
    code: Code
    label: Note
    cleanup_floor_min: int = Field(ge=5, le=45)
    insulated: bool = True


class ShiftIn(Window):
    shift_code: Code
    work_day: date
    steward: Note


class BookingIn(Window):
    shift_id: int = Field(gt=0)
    reference: Code
    target_c: TargetTemperature
    load_trays: Trays
    cleanup_min: int = Field(ge=5, le=45)
    recipe: Note


class ReadingIn(BaseModel):
    observed_min: Minutes
    residual_c: ObservedTemperature
    ambient_c: AmbientTemperature

    @model_validator(mode="after")
    def validate_temperatures(self):
        if self.residual_c < self.ambient_c:
            raise ValueError("Residual temperature is below the ambient temperature")
        return self


class CycleIn(BaseModel):
    run_code: Code
    observed_day: date
    ambient_c: AmbientTemperature
    residual_c: ObservedTemperature
    target_c: TargetTemperature
    load_trays: Trays
    waiting_min: int = Field(ge=0, le=180)
    preheat_min: int = Field(ge=1, le=90)

    @model_validator(mode="after")
    def validate_temperatures(self):
        if self.residual_c < self.ambient_c:
            raise ValueError("Residual temperature is below the ambient temperature")
        return self


class CyclePatch(BaseModel):
    """校准券更正：所有字段均可选，只提交需要抄改的内容。"""

    run_code: Code | None = None
    observed_day: date | None = None
    ambient_c: AmbientTemperature | None = None
    residual_c: ObservedTemperature | None = None
    target_c: TargetTemperature | None = None
    load_trays: Trays | None = None
    waiting_min: int | None = Field(default=None, ge=0, le=180)
    preheat_min: int | None = Field(default=None, ge=1, le=90)

    @model_validator(mode="after")
    def validate_temperatures(self):
        if self.residual_c is not None and self.ambient_c is not None and self.residual_c < self.ambient_c:
            raise ValueError("Residual temperature is below the ambient temperature")
        return self


class HandoffIn(BaseModel):
    source_bake: int = Field(gt=0)
    destination_bake: int = Field(gt=0)
    reading_id: int = Field(gt=0)


class SignIn(BaseModel):
    note: Note
