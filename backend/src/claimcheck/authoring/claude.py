"""The real model for the reader. Only this and `assistant/claude.py` use the network."""

import os

import anthropic

from claimcheck.authoring.reader import ModelError, Request

MODEL = "claude-sonnet-5-5"
KEY = "ANTHROPIC_API_KEY"


def has_key() -> bool:
    return bool(os.environ.get(KEY))


def ask_claude(request: Request) -> str:
    """The key comes from the environment only. Refused or cut-off answers are errors, never half used."""
    if not has_key():
        raise ModelError(f"{KEY} is not set", "no_key")
    # The timeout is for a silent connection: an answer still coming in is not cut off.
    client = anthropic.Anthropic(api_key=os.environ[KEY], timeout=120, max_retries=1)
    try:
        with client.messages.stream(
            model=MODEL,
            max_tokens=32000,
            system=request.instructions,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "document",
                            "title": request.document_title,
                            "source": {"type": "text", "media_type": "text/plain", "data": request.document_text},
                        },
                        {
                            "type": "text",
                            "text": f"The payer's rules so far:\n{request.current_rules}\n\n"
                            "Report how the document changes them.",
                        },
                    ],
                }
            ],
            output_config={
                "effort": "high",
                "format": {"type": "json_schema", "schema": anthropic.transform_schema(request.schema)},
            },
        ) as stream:
            message = stream.get_final_message()
    except anthropic.APIStatusError as e:
        raise ModelError(f"the API answered {e.status_code}: {e.message}") from e
    except Exception as e:  # A connection lost while the answer comes in is not always an anthropic error.
        if "Timeout" in type(e).__name__:
            raise ModelError("the API did not answer in time", "timeout") from e
        raise ModelError("the API could not be reached") from e
    if message.stop_reason != "end_turn":
        code = "refused" if message.stop_reason == "refusal" else "cut_off"
        raise ModelError(f"the model stopped early: {message.stop_reason}", code)
    return "".join(block.text for block in message.content if block.type == "text")
