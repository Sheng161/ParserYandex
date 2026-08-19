from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Awaitable, Callable

from ..models import CompanyRecord, JobCreate


ControlHook = Callable[[], Awaitable[None]]


class ParserUnavailable(RuntimeError):
    """Raised when the local browser runtime is not installed or available."""


class ParserActionRequired(RuntimeError):
    """Raised when a captcha or another manual browser action is required."""


class BaseParser(ABC):
    source_name: str

    @abstractmethod
    async def collect(
        self,
        request: JobCreate,
        limit: int,
        control: ControlHook,
    ) -> AsyncIterator[CompanyRecord]:
        raise NotImplementedError

