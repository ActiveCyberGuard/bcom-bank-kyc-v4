def _keep(value: str, head: int, tail: int) -> str:
    if len(value) <= head + tail:
        return "*" * len(value)
    return value[:head] + "*" * (len(value) - head - tail) + value[-tail:]


def mask_nid(v: str | None) -> str | None:
    return _keep(v, 0, 4) if v else v


def mask_phone(v: str | None) -> str | None:
    return _keep(v, 4, 3) if v else v


def mask_email(v: str | None) -> str | None:
    if not v or "@" not in v:
        return v
    local, domain = v.split("@", 1)
    return f"{local[:1]}***@{domain}"


def mask_address(v: str | None) -> str | None:
    return (v[:6] + "***") if v else v


def mask_dob(v: str | None) -> str | None:
    return f"{v[:4]}-**-**" if v else v


def mask_generic(v: str | None) -> str | None:
    return _keep(v, 2, 2) if v else v
