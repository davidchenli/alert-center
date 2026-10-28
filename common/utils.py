import json
import re
from typing import Any
from urllib.parse import urlparse


def get_value_from_path(data: dict, path: str) -> Any:
    keys = path.split(".")
    current_level = data
    for key in keys:
        if isinstance(current_level, dict):
            current_level = current_level.get(key)
        else:
            return None
    return current_level


def extract_match(pattern: str, text: str, default: str | None = None) -> str | None:
    match = re.search(pattern, text)
    return match.group(1) if match else default


def string_contains_ignore_case(substring: str, container_string: str) -> bool:
    if not isinstance(substring, str) or not isinstance(container_string, str):
        return False
    return substring.lower() in container_string.lower()


def format_notification_message(parts: list[tuple[str, Any] | str], bold_keys: bool = False) -> str:
    message_lines = []
    for part in parts:
        match part:
            case (str(key), value):
                key_str = f"<b>{key}</b>" if bold_keys else key
                if str(key).startswith("▲"):
                    message_lines.append(f"{key_str}  {value}")
                elif key == "Message" or is_valid_url(value):
                    message_lines.append(f"{key_str}: {value}")
                else:
                    message_lines.append(f"{key_str}: 【{value}】")
            case str():
                message_lines.append(part)
            case _:
                message_lines.append(json.dumps(part, ensure_ascii=False))
    return "\n".join(message_lines)


def is_valid_url(url: Any) -> bool:
    if not isinstance(url, str):
        return False
    try:
        result = urlparse(url)
        return all([result.scheme, result.netloc])
    except ValueError:
        return False


def insert_parts_after_key(
        original_parts: list[tuple[str, Any] | str],
        parts_to_insert: list[tuple[str, Any] | str],
        insert_after_key: str
) -> list[tuple[str, Any] | str]:
    if not parts_to_insert:
        return list(original_parts)

    result_parts = []
    inserted = False
    for part in original_parts:
        result_parts.append(part)
        if isinstance(part, tuple) and part[0] == insert_after_key:
            result_parts.extend(parts_to_insert)
            inserted = True

    if not inserted:
        result_parts.extend(parts_to_insert)

    return result_parts
