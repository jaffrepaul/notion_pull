"""Common utility functions for the Notion PII Pipeline."""

from typing import Any, Callable, Dict, List, TypeVar, Union

T = TypeVar('T')


def transform_dict_strings(
    data: Dict[str, Any],
    transformer: Callable[[str], str],
    prefix: str = ""
) -> Dict[str, Any]:
    """Recursively transform all string values in a dictionary.

    This generic utility handles the common pattern of recursively traversing
    a nested dictionary structure and applying a transformation to all string
    values. Used for sanitization, PII detection, and global replacements.

    Args:
        data: Dictionary to transform
        transformer: Function to apply to each string value
        prefix: Optional prefix for tracking location (used for nested dicts)

    Returns:
        New dictionary with transformed string values

    Example:
        >>> data = {"name": "John", "nested": {"email": "john@example.com"}}
        >>> transform_dict_strings(data, str.upper)
        {"name": "JOHN", "nested": {"email": "JOHN@EXAMPLE.COM"}}
    """
    result = {}

    for key, value in data.items():
        location = f"{prefix}.{key}" if prefix else key

        if isinstance(value, str):
            result[key] = transformer(value)

        elif isinstance(value, dict):
            result[key] = transform_dict_strings(value, transformer, prefix=location)

        elif isinstance(value, list):
            result[key] = _transform_list_strings(value, transformer, location)

        else:
            # Keep non-string values as-is
            result[key] = value

    return result


def _transform_list_strings(
    items: List[Any],
    transformer: Callable[[str], str],
    prefix: str
) -> List[Any]:
    """Transform string values in a list recursively.

    Args:
        items: List to process
        transformer: Function to apply to strings
        prefix: Location prefix for nested items

    Returns:
        New list with transformed string values
    """
    result = []
    for i, item in enumerate(items):
        item_location = f"{prefix}[{i}]"

        if isinstance(item, str):
            result.append(transformer(item))
        elif isinstance(item, dict):
            result.append(transform_dict_strings(item, transformer, prefix=item_location))
        elif isinstance(item, list):
            result.append(_transform_list_strings(item, transformer, item_location))
        else:
            result.append(item)

    return result


def collect_dict_strings(
    data: Dict[str, Any],
    prefix: str = ""
) -> List[tuple]:
    """Collect all string values from a dictionary with their locations.

    Args:
        data: Dictionary to traverse
        prefix: Optional prefix for location tracking

    Returns:
        List of (location, string_value) tuples
    """
    results = []

    for key, value in data.items():
        location = f"{prefix}.{key}" if prefix else key

        if isinstance(value, str):
            results.append((location, value))

        elif isinstance(value, dict):
            results.extend(collect_dict_strings(value, prefix=location))

        elif isinstance(value, list):
            for i, item in enumerate(value):
                item_location = f"{location}[{i}]"
                if isinstance(item, str):
                    results.append((item_location, item))
                elif isinstance(item, dict):
                    results.extend(collect_dict_strings(item, prefix=item_location))

    return results
