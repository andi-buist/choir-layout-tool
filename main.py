from nicegui import ui
import logging

from src.components.core.state import AppState
from src.components.core.app import ChoirApp

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

appstate = AppState()
app = ChoirApp(appstate)
app.build_ui()
ui.run(title="Choir Stage Planner")