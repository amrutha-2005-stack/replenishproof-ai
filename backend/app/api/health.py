from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    """Report whether the API can respond to requests."""
    return {"status": "ok"}
