import nh3


def clean_html(value: str) -> str:
    if value is None or value == "":
        return value
    if not value.strip():
        raise ValueError("Section text cannot be empty")

    return nh3.clean(value)
