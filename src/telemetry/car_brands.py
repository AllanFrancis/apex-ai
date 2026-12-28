from __future__ import annotations

_BRAND_KEYWORDS: list[tuple[tuple[str, ...], str]] = [
    (("ferrari", "499p", "296", "488"), "Ferrari.png"),
    (("mclaren", "720s", "artura", "mp4"), "Mclaren.png"),
    (("lamborghini", "huracan", "huracán", "temerario"), "Lamborghini.png"),
    (("porsche", "911", "718", "cayman", "963", "919", "rsr", "mission r"), "Porsche.png"),
    (("bmw", "m4", "m8", "m2", "m hybrid", "z4"), "BMW.png"),
    (("mercedes", "amg", "w12", "w13"), "Mercedes.png"),
    (("audi", "r8", "rs3", "90 gto", "r18"), "Audi.png"),
    (("aston", "vantage", "valkyrie", "dbr9"), "Aston.png"),
    (("mazda", "mx-5", "mx5", "usf2000", "pm-18"), "Mazda.png"),
    (("dallara", "ir18", "ir-18", "ir-01", "ir01", "ir04", "p217", "f3", "il-15", "super formula", "super formula lights", "sf23", "sfl", "fia f4", "ir-04", "indy", "dw12"), "Dallara.png"),
    (("ford", "mustang", "gt40", "fiesta", "f-150", "f150", "falcon", "spec racer ford", "srf"), "Ford.png"),
    (("chevrolet", "chevy", "corvette", "camaro", "silverado", "monte carlo", "impala", "z06", "c8.r", "c6.r", "c7", "zl1"), "Chevrolet.png"),
    (("cadillac", "v-series", "cts-v"), "Cadillac.png"),
    (("acura", "nsx", "arx"), "Acura.png"),
    (("honda", "civic", "hpd", "arx-01"), "Honda.png"),
    (("toyota", "gr86", "camry", "tundra", "supra"), "Toyota.png"),
    (("hyundai", "elantra", "veloster"), "Hyundai.png"),
    (("alpine",), "Alpine.png"),
    (("bentley",), "Bentley.png"),
    (("buick",), "Buick.png"),
    (("caterham",), "Caterham.png"),
    (("holden", "commodore", "zb"), "Holden.png"),
    (("jaguar",), "Jaguar.png"),
    (("kia", "optima"), "Kia.png"),
    (("lexus",), "Lexus.png"),
    (("ligier", "js p320", "lmp3"), "Ligier.png"),
    (("lotus", "lotus 49", "lotus 79"), "Lotus.png"),
    (("maserati",), "Maserati.png"),
    (("nissan", "gtp zx-t", "altima"), "Nissan.png"),
    (("pontiac", "solstice"), "Pontiac.png"),
    (("radical", "sr8", "sr10"), "Radical.png"),
    (("ram",), "Ram.png"),
    (("renault", "clio", "fr2.0", "fr3.5"), "Renault.png"),
    (("skip barber", "skipbarber"), "SkipBarber.png"),
    (("subaru", "wrx"), "Subaru.png"),
    (("volkswagen", "vw", "jetta", "beetle"), "Volkswagen.png"),
]

_RALLY_KEYWORDS = (
    "rally", "rallycross", "grc", "wrc", " rx", "fiesta", "beetle", "wrx",
    "pro 2", "pro 4", "dirt", "cross car", "off-road", "offroad",
    "sprint car", "midget",
)
_FORMULA_KEYWORDS = (
    "formula", "f1", "f3", "f4", "w12", "w13", "fw31",
    "ir18", "ir-18", "ir-01", "ir01", "ir-04", "ir04",
    "indy", "sf23", "sfl", "il-15", "ff1600", "ray ",
    "skip barber", "skipbarber", "usf2000", "pm-18",
    "lotus 49", "lotus 79", "fr2.0", "fr3.5", "dw12", "dallara f3",
)
_PROTOTYPE_KEYWORDS = (
    "lmp", "gtp", "hypercar", "prototype", "499p", "963",
    "v-series.r", "m hybrid", "arx-06", "arx-01", "valkyrie",
    "ligier", "p217", "radical", "sr8", "sr10", "hpd",
    "r18", "919", "gtp zx", "spec racer ford", "srf",
)
_STOCK_KEYWORDS = (
    "nascar", "xfinity", "truck", "arca", "street stock",
    "late model", "silverado", "tundra", "camry", "monte carlo",
    "impala", "legends", "srx", "modified", "buick", "mini stock",
    "stock car",
)


def resolve_car_logo_filename(car_name: str, car_class_name: str = "") -> str | None:
    hay = f"{car_name} {car_class_name}".lower()
    for keywords, filename in _BRAND_KEYWORDS:
        for kw in keywords:
            if kw in hay:
                return filename
    return None


def detect_car_category(car_name: str, car_class_name: str = "") -> str:
    """Classifica o carro em 'rally' | 'formula' | 'prototype' | 'stock' | 'gt'."""
    hay = f"{car_name} {car_class_name}".lower()
    if any(kw in hay for kw in _RALLY_KEYWORDS):
        return "rally"
    if any(kw in hay for kw in _FORMULA_KEYWORDS):
        return "formula"
    if any(kw in hay for kw in _PROTOTYPE_KEYWORDS):
        return "prototype"
    if any(kw in hay for kw in _STOCK_KEYWORDS):
        return "stock"
    return "gt"
