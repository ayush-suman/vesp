import json
from itertools import islice
from typing import Any

from jsonschema import Draft202012Validator


# Keep the errors readable, in the exception and when they are sent back to the model
MAX_ERRORS = 10
MAX_ERROR_LENGTH = 300


class SchemaValidationError(ValueError):
    """
    Raised when a response still doesn't match its JSON schema after every attempt.

    errors: What was wrong with the last response, one entry per problem.
    text: The text of that response.
    """

    def __init__(self, errors: list[str], text: str):
        self.errors = errors
        self.text = text
        super().__init__("Response does not match the JSON schema:\n" + "\n".join(errors))


def schema_errors(text: str, schema: dict[str, Any]) -> list[str]:
    """
    Check the text of a response against a JSON schema.

    :return: What is wrong with it, one entry per problem. Empty when the text is valid.
    """
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        return [f"The response is not valid JSON: {e}"]

    errors = []
    for error in islice(Draft202012Validator(schema).iter_errors(data), MAX_ERRORS + 1):
        # json_path locates the problem in the response, e.g. "$.items[2].price"
        errors.append(f"{error.json_path}: {_shorten(error.message)}")
    if len(errors) > MAX_ERRORS:
        errors[MAX_ERRORS:] = ["(more errors not shown)"]
    return errors


def _shorten(message: str) -> str:
    # jsonschema quotes the offending value in full. The end of the message says
    # what is wrong with it, so a long message loses its middle.
    if len(message) <= MAX_ERROR_LENGTH:
        return message
    half = MAX_ERROR_LENGTH // 2
    return f"{message[:half]} ... {message[-half:]}"