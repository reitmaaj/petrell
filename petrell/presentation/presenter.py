"""Strict menu translation, bounded batching, in-memory cache and fallback."""
from collections import OrderedDict
from dataclasses import replace
from hashlib import sha256
from .frame import Label, Rendering, SymbolicPresenter, safe_text
from .http import ModelError


SECTIONS = ('state', 'derived', 'added', 'removed', 'derived_added', 'derived_removed', 'applied', 'options')


def validate_rendering(value, ids, *, narrative_required):
    def invalid():
        raise ModelError('invalid presentation schema', retryable=True)

    if type(value) is not dict or set(value) != {'narrative', 'options'}:
        invalid()
    narrative = value['narrative']
    if type(narrative) is not str or len(narrative) > 16000:
        invalid()
    narrative = safe_text(narrative)
    if narrative_required and not narrative:
        invalid()
    entries = value['options']
    if type(entries) is not list or len(entries) != len(ids):
        invalid()
    expected = set(ids)
    found = {}
    for entry in entries:
        if type(entry) is not dict or set(entry) != {'id', 'text'}:
            invalid()
        number, label = entry['id'], entry['text']
        if type(number) is not int or number not in expected or number in found or type(label) is not str or len(label) > 2000:
            invalid()
        label = safe_text(label, single_line=True)
        if not label:
            invalid()
        found[number] = label
    return Rendering(narrative, tuple(Label(i, found[i]) for i in ids), 'llm')


def _record_groups(payload):
    """Keep categorical event facts together across request boundaries."""
    categorical = payload.get('kind') in ('categorical_decision', 'categorical_event')
    groups = []
    for key in SECTIONS:
        event_group = None
        for value in payload[key]:
            if categorical and key == 'derived' and type(value) is str:
                if value.startswith('event('):
                    event_group = [(key, value)]
                    groups.append(event_group)
                    continue
                if event_group is not None and value.startswith(
                        ('argument(', 'outcome(', 'attempted(')):
                    event_group.append((key, value))
                    continue
            event_group = None
            groups.append([(key, value)])
    return groups


def split_requests(model, payload, byte_limit, max_chunks, max_options=48):
    """Split by records, keeping each categorical event group intact."""
    body = model.encode(payload)
    if len(body) <= byte_limit and len(payload['options']) <= max_options:
        return [(payload, body)]
    common = {k: v for k, v in payload.items() if k not in SECTIONS}
    common['partial'] = True
    pending = [_record_groups(payload)]
    result = []
    while pending:
        records = pending.pop()
        chunk = dict(common, **{k: [] for k in SECTIONS})
        for group in records:
            for key, value in group:
                chunk[key].append(value)
        body = model.encode(chunk)
        if len(body) <= byte_limit and len(chunk['options']) <= max_options:
            result.append((chunk, body))
        elif len(records) > 1:
            middle = len(records)//2
            pending.extend((records[middle:], records[:middle]))
        else:
            raise ModelError('presentation record exceeds request limit')
        if len(result) + len(pending) > max_chunks:
            raise ModelError('presentation exceeds chunk limit')
    return result


class LLMPresenter:
    def __init__(self, model, config, context=''):
        self.model, self.config, self.context = model, config, context
        self.cache = OrderedDict()
        self.symbolic = SymbolicPresenter()

    def _render_chunk(self, payload, body):
        # The complete request body contains the model, system prompt, local
        # perspective, context, language, style, facts and options, not credentials.
        key = sha256(self.config.llm.base_url.encode('utf-8') + b'\0' + body).digest()
        size = self.config.presentation.cache_entries if self.config.presentation.cache else 0
        if size and key in self.cache:
            self.cache.move_to_end(key)
            return self.cache[key]
        ids = tuple(o['id'] for o in payload['options'])
        required = any(payload[s] for s in SECTIONS if s != 'options') or not ids
        for attempt in range(self.config.llm.retries + 1):
            try:
                result = validate_rendering(self.model.request(body), ids, narrative_required=required)
                break
            except ModelError as exc:
                if not exc.retryable or attempt == self.config.llm.retries:
                    raise
        if size:
            self.cache[key] = result
            while len(self.cache) > size:
                self.cache.popitem(last=False)
        return result

    def render(self, frame):
        payload = frame.payload()
        payload.update(context=self.context, language=self.config.presentation.language,
                       style=self.config.presentation.style, partial=False)
        try:
            requests = split_requests(self.model, payload, self.config.llm.max_request_bytes,
                                      self.config.llm.max_chunks, self.config.llm.max_options_per_request)
            results = [self._render_chunk(data, body) for data, body in requests]
            labels = {o.id: o for result in results for o in result.options}
            # Keep original ID order even when the model reorders the labels.
            return Rendering('\n\n'.join(r.narrative for r in results if r.narrative),
                             tuple(labels[o.id] for o in frame.options), 'llm')
        except ModelError:
            # Never expose a partial menu or an API body/error containing secrets.
            return replace(self.symbolic.render(frame), fallback=True)

    def close(self):
        self.model.close()
