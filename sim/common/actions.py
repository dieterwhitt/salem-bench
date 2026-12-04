# dieter whittngham
# 12/03/2026
from functools import cache
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, create_model


class Response(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


Seat = Annotated[int, Field(ge=1, le=15)]


class Target(Response):
    """Select a player number, or leave target null to pass."""

    target: Seat | None = None


class Pair(Target):
    """Select a first and second player, or leave both null to pass."""

    second: Seat | None = None


class Bid(Response):
    """Choose a speaking order, or PASS to skip the speaking turn."""

    bid: Literal["EARLY", "MIDDLE", "LATE", "PASS"] = "PASS"


class Speech(Response):
    """Speak to the channel, whisper to a player, or pass."""

    kind: Literal["message", "whisper", "pass"] = "pass"
    text: str = ""
    recipient: Seat | None = None


@cache
def speech_schema(message_char_limit: int) -> type[Speech]:
    """Build the model's speech tool with this game's character limit."""
    return create_model("Speech", __base__=Speech, __doc__=Speech.__doc__,
                        text=(str, Field(default="", max_length=message_char_limit)))


class Verdict(Response):
    """Judge the defendant."""

    vote: Literal["guilty", "innocent", "abstain"] = "abstain"
