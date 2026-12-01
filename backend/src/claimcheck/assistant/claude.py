"""The real model for the assistant."""

import os
from typing import Any, cast

import anthropic

from claimcheck.assistant.chat import Reply, Request
from claimcheck.authoring import ModelError
from claimcheck.authoring.claude import KEY, MODEL, has_key


def ask_claude(request: Request) -> Reply:
    """The key comes from the environment only."""
    if not has_key():
        raise ModelError(f"{KEY} is not set", "no_key")
    # Half of what is left, so that one retry still fits.
    client = anthropic.Anthropic(api_key=os.environ[KEY], timeout=max(1, request.seconds / 2), max_retries=1)
    try:
        message = client.messages.create(
            model=MODEL,
            max_tokens=8000,
            system=[{"type": "text", "text": request.system, "cache_control": {"type": "ephemeral"}}],
            tools=cast(Any, request.tools),
            tool_choice={"type": "auto"} if request.may_look_up else {"type": "none"},
            messages=cast(Any, request.messages),
            cache_control={"type": "ephemeral"},
            output_config={"effort": "medium"},
        )
    except anthropic.APITimeoutError as e:
        raise ModelError("the API did not answer in time", "timeout") from e
    except anthropic.APIStatusError as e:
        raise ModelError(f"the API answered {e.status_code}") from e
    except anthropic.AnthropicError as e:
        raise ModelError("the API could not be reached") from e
    usage = message.usage
    return Reply(
        content=[block.to_dict() for block in message.content],
        stop_reason=message.stop_reason,
        usage={
            "input": usage.input_tokens,
            "cache_write": usage.cache_creation_input_tokens or 0,
            "cache_read": usage.cache_read_input_tokens or 0,
            "output": usage.output_tokens,
        },
    )
