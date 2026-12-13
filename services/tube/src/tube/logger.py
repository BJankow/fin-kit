import logging
from typing import Any


class Logger:
    """Project logger: configures root logging once, then delegates."""

    _is_configured = False

    def __init__(self, name: str) -> None:
        """Create a logger.

        :param name: name of the module that logs.
        """
        if not Logger._is_configured:
            logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
            logging.getLogger("httpx").setLevel(logging.WARNING)
            Logger._is_configured = True
        self._logger = logging.getLogger(name)

    def info(self, message: str, *args: Any) -> None:  # noqa: ANN401 - same arguments as logging
        """Log progress.

        :param message: message, with %s placeholders.
        :param args: values for the placeholders.
        """
        self._logger.info(message, *args)

    def warning(self, message: str, *args: Any) -> None:  # noqa: ANN401
        """Log a problem the service recovers from.

        :param message: message, with %s placeholders.
        :param args: values for the placeholders.
        """
        self._logger.warning(message, *args)

    def exception(self, message: str, *args: Any) -> None:  # noqa: ANN401
        """Log an error with its traceback.

        :param message: message, with %s placeholders.
        :param args: values for the placeholders.
        """
        self._logger.exception(message, *args)
