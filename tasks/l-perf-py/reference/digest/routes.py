"""Raw request path -> route template, so /products/123?ref=mail and /products/77 count as one route."""
import re

ROUTES = [
    (r"^/$", "/"),
    (r"^/products/\d+$", "/products/:id"),
    (r"^/products/\d+/reviews$", "/products/:id/reviews"),
    (r"^/categories/[a-z0-9-]+$", "/categories/:slug"),
    (r"^/search$", "/search"),
    (r"^/cart$", "/cart"),
    (r"^/checkout(/(shipping|payment|review))?$", "/checkout"),
    (r"^/orders/[A-Z0-9]{8}$", "/orders/:ref"),
    (r"^/api/v2/items/\d+$", "/api/v2/items/:id"),
    (r"^/api/v2/cart/items(/\d+)?$", "/api/v2/cart/items"),
    (r"^/account(/[a-z]+)?$", "/account"),
    (r"^/static/.+\.(js|css|png|svg|woff2)$", "/static/*"),
]

_COMPILED = [(re.compile(p), name) for p, name in ROUTES]


def normalize(path: str) -> str:
    path = path.split("?", 1)[0].split("#", 1)[0]
    if len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    for pattern, name in _COMPILED:
        if pattern.match(path):
            return name
    return "(other)"
