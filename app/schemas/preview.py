from pydantic import AnyHttpUrl, BaseModel


class PreviewRequest(BaseModel):
    url: AnyHttpUrl


class PreviewResponse(BaseModel):
    url: AnyHttpUrl
    title: str | None = None
    description: str | None = None
    favicon: AnyHttpUrl | None = None
