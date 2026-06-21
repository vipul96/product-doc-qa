from fastapi import APIRouter

from app.models import ProductPublic
from app.services.vector_store import vector_store

router = APIRouter(prefix="/catalog", tags=["catalog"])


@router.get("/products", response_model=list[ProductPublic])
def list_public_products() -> list[ProductPublic]:
    products = []
    for item in vector_store.list_products():
        pid = item["product_id"]
        label = pid.replace("_", " ").replace("-", " ").title()
        products.append(ProductPublic(product_id=pid, label=label))
    return products
