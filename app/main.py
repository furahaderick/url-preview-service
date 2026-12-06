from fastapi import FastAPI, status
from fastapi.responses import JSONResponse

from app.routes.previews import router as previews_router

app = FastAPI()


@app.get("/health", tags=["Health Check"])
async def get_app_status() -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={"status": "healthy"},
    )


app.include_router(previews_router)
