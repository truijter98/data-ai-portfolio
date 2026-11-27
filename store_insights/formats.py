from __future__ import annotations

FORMATS = {
    "A": {
        "sep": ",",
        "decimal": ".",
        "date_format": "%Y-%m-%d",
        "columns": {"date": "date", "ean": "ean", "qty": "qty", "amount": "amount", "stock": "stock"},
    },
    "B": {
        "sep": ";",
        "decimal": ",",
        "date_format": "%d-%m-%Y",
        "columns": {"datum": "date", "ean_code": "ean", "aantal": "qty", "bedrag": "amount", "voorraad": "stock"},
    },
}
