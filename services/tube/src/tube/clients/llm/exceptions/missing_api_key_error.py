class MissingApiKeyError(Exception):
    """The chosen provider needs a key and there is none."""

    def __init__(self, name: str) -> None:
        """Say which file is missing.

        :param name: name of the key file and of the setting.
        """
        super().__init__(f"No {name}. Save the key in data/secrets/{name}, or choose another provider in model.toml.")
