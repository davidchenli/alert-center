import json
import re
from typing import Any
from urllib.parse import urlparse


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