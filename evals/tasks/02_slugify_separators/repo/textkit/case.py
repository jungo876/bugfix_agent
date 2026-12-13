def snake_to_title(name: str) -> str:
    return " ".join(part.capitalize() for part in name.split("_") if part)
