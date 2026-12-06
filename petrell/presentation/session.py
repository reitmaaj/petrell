"""Connect presentation frames to the existing game interface, not its rules."""
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from .config import ConfigError, load_config, read_bounded
from .frame import make_frame, safe_text, SymbolicPresenter
from .http import HTTPModel
from .presenter import LLMPresenter


class PresentationSession:
    def __init__(self, presenter, config):
        self.presenter = presenter
        self.config = config
        self.previous = {}
        self.decisions = {}
        self.symbolic = SymbolicPresenter()
        self._traced_network = None

    def attach(self, game):
        self.previous.clear()
        self.decisions.clear()
        names = game.players + (('world',) if self.config.spectator else ())
        if self.config.mode == 'trace':
            game.network.configure_trace(names)
            self._traced_network = game.network

    def detach(self):
        if self._traced_network is not None:
            self._traced_network.configure_trace(())
            self._traced_network = None

    @staticmethod
    def emit(rendering, write, *, indent=''):
        if rendering.fallback:
            write('LLM presentation unavailable; exact symbolic output follows.')
        if rendering.narrative:
            if rendering.source == 'llm':
                write('Narration:\n' + '\n'.join('| ' + line for line in rendering.narrative.splitlines()))
            else:
                write(rendering.narrative)
        if rendering.options and rendering.source == 'llm':
            write('Available actions:')
        for o in rendering.options:
            write(f'{indent}{o.id}. {o.text}')

    def exact(self, frame, write):
        write('Exact symbolic representation:')
        self.emit(self.symbolic.render(frame), write)

    def display(self, frame, write, *, indent=''):
        result = self.presenter.render(frame)
        self.emit(result, write, indent=indent)
        if self.config.show_symbolic and result.source != 'symbolic':
            self.exact(frame, write)

    def menu(self, game, player, state, options, write, *, indent=''):
        if self.config.mode == 'round':
            frame = make_frame(player, game.network.epoch, 'menu', options=options)
        else:
            # The selector receives a private staged state, not the committed
            # brain. Recompute the view against precisely that state.
            view = game.network.derived_at(player, state)
            old, old_view = self.decisions.get(player, self.previous.get(player, (None, ())))
            frame = make_frame(player, game.network.epoch, 'decision', state, view, options,
                               previous=old, previous_derived=old_view)
            self.decisions[player] = (Counter(state), view)
        self.display(frame, write, indent=indent)
        return frame

    def committed(self, game, write):
        net = game.network
        names = game.players + (('world',) if self.config.spectator else ())
        if self.config.mode == 'trace':
            for event in net.drain_trace():
                if event.component not in names:
                    continue
                before, after = dict(event.before), dict(event.after)
                frame = make_frame(event.component, event.epoch, 'trace', after,
                                   net.derived_at(event.component, after), previous=before,
                                   previous_derived=net.derived_at(event.component, before),
                                   applied=event.transitions)
                write(f'\n[Committed wave: {safe_text(event.component, single_line=True)}, barrier {event.epoch}]')
                self.display(frame, write)
        # Only read committed network snapshots, never Game's partly resolved
        # world view. Player summaries contain no other component's state.
        for name in names:
            state, view = net.state(name), net.derived(name)
            old, old_view = self.previous.get(name, (None, ()))
            frame = make_frame(name, net.epoch, 'round', state, view,
                               previous=old, previous_derived=old_view)
            write(f'\n[Committed state: {safe_text(name, single_line=True)}, barrier {net.epoch}]')
            self.display(frame, write)
            self.previous[name] = (state, view)
        self.decisions.clear()


def add_arguments(parser):
    parser.add_argument('--presentation', choices=('symbolic', 'llm'), help='presentation backend (default symbolic)')
    parser.add_argument('--presentation-mode', choices=('round', 'decision', 'trace'))
    parser.add_argument('--conf', type=Path, help='configuration JSON (default conf.json if present)')
    parser.add_argument('--style', dest='presentation_style', help='override the narrative style')
    parser.add_argument('--context', type=Path, help='scenario presentation context text')
    parser.add_argument('--llm-base-url')
    parser.add_argument('--llm-model')
    parser.add_argument('--llm-timeout', type=float)
    parser.add_argument('--spectator', action='store_true', default=None,
                        help='explicitly send authoritative world states to the LLM')
    parser.add_argument('--show-symbolic', action='store_true', default=None,
                        help='also display exact symbolic state and options')


@contextmanager
def configured_session(args, parser, scenario_dir):
    try:
        cfg = load_config(args.conf, llm_overrides={'base_url': args.llm_base_url, 'model': args.llm_model,
                                                   'timeout': args.llm_timeout},
                          presentation_overrides={'backend': args.presentation, 'mode': args.presentation_mode,
                                                  'spectator': args.spectator, 'show_symbolic': args.show_symbolic,
                                                  'style': getattr(args, 'presentation_style', None)})
        if cfg.presentation.backend == 'symbolic':
            model = None
        else:
            path = args.context or Path(scenario_dir) / 'presentation.txt'
            context = read_bounded(path, 32768) if args.context is not None or path.exists() else ''
            model = HTTPModel(cfg.llm)
    except (ConfigError, OSError, UnicodeError) as exc:
        # Never print raw provider responses or file contents in diagnostics.
        parser.error(str(exc) if isinstance(exc, ConfigError) else 'cannot read presentation context')
    if model is None:
        yield None
        return
    presenter = LLMPresenter(model, cfg, context)
    try:
        yield PresentationSession(presenter, cfg.presentation)
    finally:
        presenter.close()
