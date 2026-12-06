"""Optional natural-language rendering of immutable game presentation frames."""
from .config import Config, ConfigError, LLMConfig, PresentationConfig, load_config
from .frame import Frame, Label, Rendering, SymbolicPresenter, make_frame
from .http import HTTPModel, ModelError
from .presenter import LLMPresenter
from .session import PresentationSession
