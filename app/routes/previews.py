from fastapi import APIRouter

from app.schemas.preview import PreviewRequest, PreviewResponse

router = APIRouter(prefix="/internal/v1/previews", tags=["Preview Routes"])


@router.post("", response_model=PreviewResponse)
async def get_previews(request: PreviewRequest):
    # Fetch the preview data from the URL
    return PreviewResponse(
        url=request.url,
        title="Mock title",
        description="Mock description",
        favicon=None,
    )
