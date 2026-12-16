from tube.build_app import build_app
from tube.clients.lm_studio import Settings as LmStudioSettings
from tube.clients.windmill import Settings as WindmillSettings
from tube.db import Settings as DbSettings
from tube.settings import Settings

# pydantic fills the fields from the environment and the secret files
app = build_app(Settings(), DbSettings(), LmStudioSettings(), WindmillSettings())
