from pydantic import AnyHttpUrl, BaseModel


class PreviewRequest(BaseModel):
    url: AnyHttpUrl


class PreviewResponse(BaseModel):
    url: AnyHttpUrl
    title: str | None
    description: str | None
    favicon: AnyHttpUrl | None
