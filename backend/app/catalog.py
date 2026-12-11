from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import or_, select
from sqlalchemy.orm import selectinload

from .database import database
from .inventory import CATEGORIES, expire_reservations, product_data
from .models import Product
from .schemas import Category

router = APIRouter(prefix="/products")
def cache_catalog(response: Response, seconds: int, *, shared: bool = True):
    response.headers["Cache-Control"] = f"private, max-age={seconds}"
    if shared:
        response.headers["CDN-Cache-Control"] = f"public, max-age={seconds}"


def list_products(db, q="", category=None, active=True):
    query = select(Product).options(selectinload(Product.sizes)).order_by(Product.id.desc())
    if active:
        query = query.where(Product.is_active.is_(True))
    if category:
        query = query.where(Product.category == category)
    if q.strip():
        term = q.strip()
        query = query.where(or_(Product.name.icontains(term, autoescape=True),
                                Product.description.icontains(term, autoescape=True)))
    return [product_data(product) for product in db.scalars(query)]


@router.get("")
def products(response: Response, q: str = Query(default="", max_length=100),
             category: Category | None = None, fresh: bool = False, db=Depends(database)):
    expire_reservations(db)
    if not fresh:
        cache_catalog(response, 30, shared=not q.strip())
    return list_products(db, q, category)


@router.get("/categories")
def categories(response: Response):
    cache_catalog(response, 3600)
    return CATEGORIES


@router.get("/{product_id}")
def details(product_id: int, response: Response, fresh: bool = False, db=Depends(database)):
    expire_reservations(db)
    product = db.get(Product, product_id)
    if not product or not product.is_active:
        raise HTTPException(404, "Product not found.")
    if not fresh:
        cache_catalog(response, 30)
    return product_data(product)

