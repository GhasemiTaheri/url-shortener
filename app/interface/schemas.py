"""API request and response schemas."""

from pydantic import AnyHttpUrl, BaseModel, ConfigDict


class ShortenRequest(BaseModel):
    long_url: AnyHttpUrl


class ShortenResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    short_code: str
    short_url: str


class StatsResponse(BaseModel):
    short_code: str
    visit_count: int
